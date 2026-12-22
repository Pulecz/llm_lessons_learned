# Rust: terminal ui

## `Terminal::clear` queries the terminal: never call it at startup

**Applies:** rust · **Recorded cases:** 2

Since ratatui 0.30 (ratatui-core 0.1), `Terminal::clear()` first saves the
cursor with `get_cursor_position()`: a query (`ESC[6n`) the terminal must
answer. crossterm 0.29 waits 2 s for the answer, then fails with "The cursor
position could not be read within a normal duration". A pty with no terminal
emulator reading it (`script` in an agent's shell or CI, a pty test harness)
never answers, so startup stalls and dies. The alternate screen is blank when
entered: do not clear at startup. Treat every startup query (ratatui's
`Viewport::Inline`, crossterm's `supports_keyboard_enhancement`, same 2 s
wait) as optional, with its error meaning "no", never fatal. `TestBackend`
answers the cursor query instantly, so unit tests never see it: smoke-test a
TUI in a real pty too.

```sh
(sleep 1; printf 'q') | script -qec "stty cols 80 rows 20; ./target/debug/app" /dev/null
echo "exit $?"   # then read the captured output: drawn screen, then the restore sequences
```

## A Drop that can run while unwinding must not touch the panic hook

**Applies:** rust · **Recorded cases:** 1

`std::panic::take_hook` and `set_hook` panic when called on a panicking
thread ("cannot modify the panic hook from a panicking thread"). A guard's
`Drop` runs during unwinding, and a panic inside a destructor during
unwinding aborts: "panic in a destructor during cleanup", SIGABRT (exit 134)
instead of the panic's normal 101, and the destructors further up the stack
never run. Terminal guards are the usual victim: they install a restoring
hook in `enter` and remove it in `drop`. Remove it only when
`!std::thread::panicking()`. Leaving the hook installed while the process
unwinds is harmless if restoring is idempotent. Test it with a forced panic
through the guard: a green run proves unwinding, the bad version aborts the
whole test binary.

```rust
use std::sync::atomic::{AtomicBool, Ordering};

/// Set while the terminal is in raw mode and on the alternate screen.
static ACTIVE: AtomicBool = AtomicBool::new(false);

/// Restores the terminal once; the panic hook and the drop both call it.
/// Returns whether this call did the work.
fn restore() -> bool {
    // Real code: leave the alternate screen, disable raw mode, show the cursor.
    ACTIVE.swap(false, Ordering::SeqCst)
}

pub struct TerminalGuard;

impl TerminalGuard {
    pub fn enter() -> TerminalGuard {
        ACTIVE.store(true, Ordering::SeqCst);
        // The hook runs before unwinding starts, so the panic message lands on a
        // restored screen.
        let previous = std::panic::take_hook();
        std::panic::set_hook(Box::new(move |info| {
            restore();
            previous(info);
        }));
        TerminalGuard
    }
}

impl Drop for TerminalGuard {
    fn drop(&mut self) {
        restore();
        // Only on a normal exit: `take_hook` panics on a panicking thread, and a
        // panic while unwinding aborts the process.
        if !std::thread::panicking() {
            drop(std::panic::take_hook());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_panic_through_the_guard_unwinds_instead_of_aborting() {
        let joined = std::thread::spawn(|| {
            let _guard = TerminalGuard::enter();
            panic!("forced");
        })
        .join();
        // With an unconditional take_hook in Drop the whole test binary aborts here.
        assert!(joined.is_err());
        assert!(!ACTIVE.load(Ordering::SeqCst), "restored");
    }
}
```

## Re-read the cell pixel size from the window size on every resize

**Applies:** rust · **Recorded cases:** 3

A sixel or kitty picture is sized in pixels for a tile measured in cells, so the
encoder needs the cell size in pixels. Query it once at startup (ratatui-image's
`Picker::from_query_stdio`, or your own `ESC[16t` probe); after that the terminal
cannot be asked again, because the reply arrives on stdin among the keys. A font
zoom changes the cell size and only sends a resize. On the resize wakeup your loop
actually gets (crossterm's `Event::Resize` when your reader blocks inside crossterm's
own poll; the SIGWINCH arm when you own the `poll(2)`, see the next lesson) read
`crossterm::terminal::window_size()` (the kernel's `TIOCGWINSZ`; foot fills the
pixel fields), divide pixels by cells, and when the result moved rebuild the picker
with `Picker::from_fontsize` (deprecated, the one constructor that takes a size;
carry `protocol_type()` over) and drop every encoded picture, so the next draw
re-encodes. Zero pixel fields mean "unknown": keep the startup size. Half-blocks
draw per cell and ignore it. Truncating division errs small, so a picture never
spills.

```rust
// BAD: the cell size from the startup query serves every later encode
let picker = Picker::from_query_stdio()?;          // once, at startup
// ...
Event::Resize(..) => { /* nothing: the picker keeps the old font size */ }
```

```rust
/// The cell size in pixels from the terminal's window size (crossterm's
/// `window_size()`, the kernel's TIOCGWINSZ): pixels divided by cells. `None`
/// when the terminal leaves the pixel fields at 0; keep the startup size then.
/// Truncating division errs small, so a picture sized with it never spills.
pub fn cell_size(width_px: u16, height_px: u16, columns: u16, rows: u16) -> Option<(u16, u16)> {
    if width_px == 0 || height_px == 0 || columns == 0 || rows == 0 {
        return None;
    }
    let cell = (width_px / columns, height_px / rows);
    (cell.0 > 0 && cell.1 > 0).then_some(cell)
}

#[cfg(test)]
mod tests {
    use super::cell_size;

    #[test]
    fn pixels_over_cells_or_none() {
        // foot at 10x21 px cells, 200 columns, 50 rows.
        assert_eq!(cell_size(2000, 1050, 200, 50), Some((10, 21)));
        // The same window after a zoom-out: 8x17.
        assert_eq!(cell_size(1600, 850, 200, 50), Some((8, 17)));
        // A terminal that reports no pixel size.
        assert_eq!(cell_size(0, 0, 200, 50), None);
        // Fewer pixels than cells: no usable size.
        assert_eq!(cell_size(100, 100, 200, 50), None);
    }
}
```

On the resize event, with a ratatui-image picker:

```text
// `picker` is a ratatui_image::picker::Picker, `encoded` the cached protocol
let Some((w, h)) = window_cell_size() else { return };      // zeros: keep the startup size
let old = picker.font_size();
if (old.width, old.height) != (w, h) {
    let protocol = picker.protocol_type();
    #[allow(deprecated)]                                    // the one constructor taking a size
    let mut fresh = Picker::from_fontsize((w, h).into());
    fresh.set_protocol_type(protocol);
    picker = fresh;
    encoded = None;                                         // the next draw re-encodes
}
```

## Drain crossterm on SIGWINCH when your own poll(2) owns stdin

**Applies:** rust · **Caught by:** a pty test with job control that resizes the pty while idle and sends a key right after · **Recorded cases:** 1

A TUI that owns the blocking wait itself (`poll(2)` on stdin, crossterm only ever
called with a zero timeout: the die-with-the-terminal pattern) must also call
crossterm when SIGWINCH fires, not only when stdin is readable. crossterm catches
SIGWINCH inside its event source through a self-pipe and hands the `Resize` out
from `poll` / `read`; a reader that asks only on readable stdin gets it with the
next key. Worse, `UnixInternalEventSource::try_read` walks the ready tokens of one
mio poll and returns on the first event: with the signal token ahead of the tty it
returns the `Resize` and never reads the key bytes it saw, and mio registers
edge-triggered, so those bytes are not reported again until more arrive. A level
`poll(2)` keeps saying "readable", crossterm keeps saying "nothing": the thread
spins. Have the loop's SIGWINCH arm (tokio `signal(SignalKind::window_change())`)
write a byte to a non-blocking pipe the reader polls next to stdin; on that wake
drain crossterm (stdin not hung up at that instant, the usual guard) while no key
is pending; and when stdin is readable but the drain handed out nothing, sleep a
few milliseconds instead of looping.

```rust
// BAD: crossterm consulted only when stdin has bytes; its SIGWINCH waits for a key
let n = unsafe { libc::poll(&mut pfd, 1, 50) };
if n > 0 && pfd.revents & libc::POLLIN != 0 {
    while crossterm::event::poll(Duration::ZERO)? {
        tx.send(crossterm::event::read()?)?;
    }
}
```

```rust
use std::os::fd::RawFd;

/// One wait of the input thread: stdin and the resize wake pipe (its write
/// end is written from the loop's SIGWINCH arm). `Some(true)` = drain
/// crossterm now (readable stdin, or a wake with stdin still live);
/// `Some(false)` = nothing to do; `None` = stdin hung up, quit the thread
/// (never let crossterm spin on EOF).
pub fn wait_for_input(wake_fd: RawFd, timeout_ms: i32) -> Option<bool> {
    let mut pfds = [
        libc::pollfd { fd: 0, events: libc::POLLIN, revents: 0 },
        libc::pollfd { fd: wake_fd, events: libc::POLLIN, revents: 0 },
    ];
    // SAFETY: `pfds` is a valid array of two pollfd structs for the duration of the call.
    let n = unsafe { libc::poll(pfds.as_mut_ptr(), 2, timeout_ms) };
    if n < 0 {
        return match std::io::Error::last_os_error().kind() {
            std::io::ErrorKind::Interrupted => Some(false),
            _ => None,
        };
    }
    if n == 0 {
        return Some(false);
    }
    if pfds[0].revents & (libc::POLLHUP | libc::POLLERR | libc::POLLNVAL) != 0 {
        return None;
    }
    let woken = pfds[1].revents & libc::POLLIN != 0;
    if woken {
        let mut sink = [0u8; 16];
        // SAFETY: `sink` is a valid, writable buffer of the stated length.
        while unsafe { libc::read(wake_fd, sink.as_mut_ptr().cast(), sink.len()) } > 0 {}
    }
    Some(woken || pfds[0].revents & libc::POLLIN != 0)
}

/// After the drain: stdin was readable at the level but crossterm handed out
/// nothing (its edge-triggered reader skipped the bytes behind a Resize).
/// Sleep instead of spinning; the next keypress is a new edge.
pub fn back_off_if_stranded(readable: bool, events_handed_out: usize) {
    if readable && events_handed_out == 0 {
        std::thread::sleep(std::time::Duration::from_millis(10));
    }
}
```

## crossterm's default reader never returns once the terminal is gone: build it with `use-dev-tty`, and ask `is_terminal` each tick

**Applies:** rust · **Caught by:** a pty test that closes the terminal while the program waits for a key, with no SIGHUP sent · **Recorded cases:** 1

On a terminal that hung up, `read` gives 0 bytes, at once and for ever. crossterm 0.29's
default reader (`event/source/unix/mio.rs`) leaves its inner loop only on `WouldBlock` or a
parsed event, so `event::poll(100 ms)` never comes back: a full core, and no check placed after
`poll` ever runs. SIGHUP usually hides this by ending the process; it does not come under a
`trap '' HUP`, a debugger, or a terminal that is not the controlling one. The other reader
(feature `use-dev-tty`, `tty.rs`) stops at 0 bytes and answers `false` when the time is up.
The loop then asks whether standard output still is a terminal: `isatty` fails on a dead one.
A loop that owns its wait with `poll(2)` sees `POLLHUP` itself and needs none of this.

The same reader blocks inside `poll` after bytes that parse to nothing (an unasked `ESC[0n`):
its next `read` waits for a key, and the screen stands still until one comes. So never leave a
late answer for it; read the terminal's answers yourself, with a limit, before the first
`event::poll`.

```toml
crossterm = { version = "0.29", features = ["use-dev-tty"] }
```

```rust
// BAD: never reached once the terminal is gone, with the default reader
while !quit {
    if !event::poll(TICK)? {
        if !io::stdout().is_terminal() { break; }
        continue;
    }
    handle(event::read()?);
}
```
