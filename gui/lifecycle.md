# Desktop user interfaces: lifecycle

## Budget the close: cancel what you own, then exit the process

**Applies:** general · **Recorded cases:** 1

A window close that runs the natural drop chain waits on every subsystem in turn: the GPU
device, the async runtime joining its blocking tasks, network sessions, listeners, the event
loop. Give the close a budget (the alpha's window went away in about 50 ms). Signal cancel to
the long-lived sources you own, then exit the process. That is safe only when nothing is
pending: every store write is flushed when it is made, and child processes already live in
their own session.

```rust
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

/// The long-lived sources the app owns (printer subscribers, camera bridges);
/// each one polls its flag and stops on its own.
pub struct Sources {
    pub cancel: Vec<Arc<AtomicBool>>,
}

impl Sources {
    /// Close in about 50 ms: tell every owned source to stop, then leave the
    /// process. Safe only because every store write is flushed when it is made
    /// and children run in their own session; the OS frees sockets and the GPU.
    pub fn hard_exit(&self) -> ! {
        for flag in &self.cancel {
            flag.store(true, Ordering::Release);
        }
        std::process::exit(0)
    }
}
```

## File work never runs on the window thread

**Applies:** general · **Caught by:** a timed test of the slowest case (a move across drives, an undo that lists the trash) with the window's frame times logged · **Recorded cases:** 3

A move, copy, trash, restore or write can take seconds (another drive, a network folder, a
trash listing); on the thread that draws the window it freezes every frame and every key until
it ends, and the user presses the key again. Run each file operation on a worker, show progress
on the status line, and have the worker wake the window when it finishes. The same holds for
per-item analysis that runs when an item is shown (a histogram, a tilt or sharpness measure):
each one accepted alone at a few to 90 ms adds up, and the frame that shows the item waits for
the sum. Budget the sum per item, measured with every analysis on, and run them on a worker
whose results are dropped when the item is left.
Start-up lookups count too: a font found through helper processes (fontconfig's `fc-match`, a
few ms each) runs on a worker started as soon as the config is read, and the window's creation
waits only for what is left of it.

## Check the window library's backend before shipping drag and drop on Wayland

**Applies:** desktop · **Caught by:** a drop onto the window in a Wayland session, not under Xwayland · **Recorded cases:** 1

winit 0.30's Wayland backend emits no file-drop events; only its X11 backend does. A drop that
works in an X11 test does nothing on sway. Read which backends emit the event before promising
the feature, and say in the docs where it works.

## Parse the command line before the window, the config or a connection

**Applies:** general · **Caught by:** none (the session saw the driver's log lines and the command not returning) · **Recorded cases:** 1

A GUI binary that reads no arguments treats `--version`, `--help` and a typo as a plain start: it
seeds its config, connects to its services and opens a window. Whatever asks a binary for its
version (a benchmark's manifest, a package check, a session finding out what a flag does) then
starts the whole app on someone's desktop. Parse the arguments first thing in `main`, even when
the app has no options: `--version` prints `<name> <version>` and exits 0, `--help` prints the
usage, anything unknown exits 2 with a message, and all three return before any side effect. Test
it with the binary itself, in a scratch home with no display and no service to reach, so a
regression fails the test instead of opening a window.

```rust
use std::process::ExitCode;

/// The arguments first: `--version`, `--help` and a refusal return before anything opens.
fn main() -> ExitCode {
    let mut args = std::env::args().skip(1);
    match args.next().as_deref() {
        None => {}
        Some("--version") => {
            println!("app {}", env!("CARGO_PKG_VERSION"));
            return ExitCode::SUCCESS;
        }
        Some("--help") => {
            println!("Usage: app");
            return ExitCode::SUCCESS;
        }
        Some(other) => {
            eprintln!("app: unexpected argument {other:?}; try --help");
            return ExitCode::from(2);
        }
    }
    // Only now the config, the window and the connections.
    ExitCode::SUCCESS
}
```
