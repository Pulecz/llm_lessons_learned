# Rust: os services

## A root daemon cannot read your FUSE file without allow_other

**Applies:** general · **Recorded cases:** 1

FUSE denies every uid except the mounting user by default — including root.
Any privileged helper you hand a path to (udisksd, udevd/blkid, a system
service doing open-on-your-behalf) will fail or hang on a file under a FUSE
mount without `allow_other`, usually with a generic error that never names
the cause. Before blaming file size or content, check who can read the path:
walk `/proc/self/mounts`, longest mount-prefix match, and if the fstype is
`fuse*` without `allow_other` in the options, say so in the error. Fix is at
the mount: `user_allow_other` in `/etc/fuse.conf` plus remount with
`-o allow_root`, which lets root in and nobody else (the mount table shows it
as `allow_other` too). `-o allow_other` lets in every account of the machine,
and no file mode holds them: on an sshfs mount another account read a file of
mode 0600. Where others must read, add `default_permissions`, and the kernel
checks the modes.

```rust
use std::path::Path;

/// `mounts` is /proc/self/mounts content, injected so tests need no real
/// FUSE mount. Real code must first octal-unescape the mountpoint field
/// (a space appears as `\040`) — elided here.
pub fn fuse_without_allow_other(file: &Path, mounts: &str) -> Option<String> {
    let mut best: Option<(usize, &str, &str)> = None; // (mp len, fstype, options)
    for line in mounts.lines() {
        let mut f = line.split_whitespace();
        let (Some(_dev), Some(mp), Some(fstype), Some(options)) =
            (f.next(), f.next(), f.next(), f.next())
        else {
            continue;
        };
        // Path::starts_with is component-wise, and the LONGEST matching
        // mount must win: an ext4 disk mounted inside an sshfs tree is fine.
        if file.starts_with(mp) && best.is_none_or(|(len, ..)| mp.len() > len) {
            best = Some((mp.len(), fstype, options));
        }
    }
    let (_, fstype, options) = best?;
    (fstype.starts_with("fuse") && !options.split(',').any(|o| o == "allow_other"))
        .then(|| {
            format!(
                "{} is on a {fstype} mount without allow_other: root-side \
                 services cannot read it. Fix: user_allow_other in \
                 /etc/fuse.conf, remount with -o allow_root (allow_other \
                 opens it to every account: only with default_permissions)",
                file.display()
            )
        })
}

#[test]
fn the_hint_lets_in_root_and_nobody_else() {
    let mounts = "/dev/sda1 / ext4 rw 0 0\nnas:/v /mnt/nas fuse.sshfs rw,user_id=1000 0 0\n";
    let file = Path::new("/mnt/nas/a.iso");
    let hint = fuse_without_allow_other(file, mounts).unwrap();
    assert!(hint.contains("remount with -o allow_root"), "{hint}");
    let fixed = mounts.replace("rw,user", "rw,allow_other,user"); // what `allow_root` shows as
    assert_eq!(fuse_without_allow_other(file, &fixed), None);
}
```

## On FUSE an errno can be the kernel's check of the reply: look at what is there before treating the call as undone

**Applies:** general · **Recorded cases:** 1

A FUSE create call (symlink, mkdir, mknod, create) returns what the kernel
made of the server's reply, and the server may already have done the work.
Before classifying such an error (stop the job, retry, roll back), look at the
name: on FUSE only (`statfs` magic `0x65735546`), and for each failure on its
own, never inferred from an earlier one, so a real device error still stops.

```rust
// BAD
symlink(&target, &dst).map_err(|e| tag(Op::Symlink, e))?; // EIO: "the target is failing"
```

```rust
use std::io::{self, ErrorKind};
use std::path::Path;

const EIO: i32 = 5; // Linux

/// After `symlink(target, at)` failed on a FUSE mount: is the link there
/// anyway? EIO: the name answers as the file it points to. ENOENT: lstat
/// cannot see it, the folder's listing can.
pub fn link_made_anyway(err: &io::Error, at: &Path) -> bool {
    let seen = std::fs::symlink_metadata(at);
    if err.raw_os_error() == Some(EIO) {
        return seen.is_ok_and(|m| !m.file_type().is_symlink());
    }
    if err.kind() == ErrorKind::NotFound {
        let gone = matches!(&seen, Err(e) if e.kind() == ErrorKind::NotFound);
        let listed = at
            .parent()
            .and_then(|p| std::fs::read_dir(p).ok())
            .is_some_and(|mut d| d.any(|e| e.is_ok_and(|e| Some(e.file_name().as_os_str()) == at.file_name())));
        return gone && listed;
    }
    false
}
```

## Enumeration is not readiness — retry the operation, not the listing

**Applies:** general · **Recorded cases:** 1

A discovery API listing an object does not mean the object accepts calls
yet. Services register the enumeration entry and the method dispatch on
separate paths; between them, a call fails as if the interface never
existed. Gating on "is it listed?" therefore cannot fix the race — the
listing already succeeds. Wrap the *operation* (acquire handle + call) in a
bounded retry: fixed interval, hard time cap, original error returned on
expiry. Same failure class outside D-Bus: REST create returns 201 but an
immediate GET 404s; a Kubernetes object visible in a watch before admission
finishes.

```rust
use std::future::Future;
use std::time::Duration;
use tokio::time::{sleep, Instant};

/// Retry the whole acquire+call operation until it succeeds or the cap
/// expires; return the last real error, never a made-up timeout message.
pub async fn with_settle_retry<T, E, F, Fut>(
    cap: Duration,
    interval: Duration,
    mut op: F,
) -> Result<T, E>
where
    F: FnMut() -> Fut,
    Fut: Future<Output = Result<T, E>>,
{
    let deadline = Instant::now() + cap;
    loop {
        match op().await {
            Ok(v) => return Ok(v),
            // Bounded: deadline is fixed before the loop, sleep advances time.
            Err(e) if Instant::now() >= deadline => return Err(e),
            Err(_) => sleep(interval).await,
        }
    }
}
```

Async on purpose: `std::thread::sleep` inside a tokio task blocks the worker
thread for the whole cap; use it only in fully synchronous code. The
`FnMut() -> Fut` bound, rather than `AsyncFnMut`, keeps the future `Send`, so
it works inside `tokio::spawn`; `AsyncFnMut` fails there with a
higher-ranked lifetime error (rustc 1.98).

## Check the stop flag before treating a blocking read's error as fatal: a shutdown signal returns EINTR

**Applies:** rust · **Recorded cases:** 1

A read loop `while !stop.load(..) { device.read(timeout)?; }` with SIGTERM delivered as a
flag (`signal_hook::flag::register`) sees the read fail the moment the signal lands mid-call:
the kernel returns EINTR, hidapi turns it into `HidApiError { message: "Interrupted system
call" }` and the `?` reports the shutdown you asked for as a fatal error (exit 1). The flag is
checked only between reads, so it never gets its turn. On a read error, check the stop flag
first (set: the loop ends cleanly), then `ErrorKind::Interrupted` (another signal cut the read
short: read again), and only then propagate. hidapi's error carries no errno and no kind, so
with it only the first arm applies: a read error with the flag clear is fatal, never a string
match on the message. Tests on a stub device never return EINTR and end the loop between
reads, so this slips every unit test.

```rust
// BAD
while !stop.load(Ordering::Relaxed) {
    let events = deck.read(timeout)?; // SIGTERM lands here: Err("Interrupted system call"), exit 1
    for event in events {
        handle(event)?;
    }
}
```

```rust
use std::io;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

/// A blocking device read; a signal landing mid-read fails it with `Interrupted`.
trait Reader {
    fn read(&mut self, timeout: Duration) -> io::Result<Vec<u8>>;
}

fn serve(reader: &mut dyn Reader, stop: &AtomicBool) -> io::Result<()> {
    while !stop.load(Ordering::Relaxed) {
        match reader.read(Duration::from_millis(100)) {
            Ok(report) => handle(&report),
            // The signal we registered: the flag is set, the error is the shutdown itself.
            Err(_) if stop.load(Ordering::Relaxed) => break,
            // Another signal cut the read short (SIGWINCH, a debugger): read again.
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e),
        }
    }
    Ok(())
}

fn handle(report: &[u8]) {
    println!("report of {} bytes", report.len());
}

/// Stands in for the device: the third read is cut by SIGTERM, which set the flag first.
struct Stub {
    reads: u32,
    stop: Arc<AtomicBool>,
}

impl Reader for Stub {
    fn read(&mut self, _timeout: Duration) -> io::Result<Vec<u8>> {
        self.reads += 1;
        if self.reads == 3 {
            self.stop.store(true, Ordering::Relaxed);
            return Err(io::Error::from(io::ErrorKind::Interrupted));
        }
        Ok(vec![0; 4])
    }
}

fn main() -> io::Result<()> {
    let stop = Arc::new(AtomicBool::new(false));
    let mut device = Stub { reads: 0, stop: Arc::clone(&stop) };
    serve(&mut device, &stop)?;
    println!("clean shutdown after {} reads", device.reads);
    Ok(())
}
```

## A stop flag checked between items cannot stop the blocking call in hand: give the call the flag

**Applies:** rust · **Recorded cases:** 1

A loop over work items (albums, files, requests) that reads `stop` before each item stops
only after the item in hand, and an item whose blocking call waits (an HTTP attempt with a
30 s timeout and retries, a sleep for a backoff) holds the stop that long. A synchronous
client such as `ureq` has no cancel: run the attempt on a thread of its own and wait for
its answer with `recv_timeout` in short slices, reading the flag between them; on a stop,
return at once and let the abandoned thread end on its own timeout, its answer unread.
Sleep any wait (a rate limiter's gap, a Retry-After) in the same slices. Callers with no
flag to watch keep the call on their own thread. Every outcome stays typed: stopped, and
a thread that died without an answer, are two different ends.

```rust
// BAD: the flag is read between requests; a stalled request holds it for its timeout
for url in urls {
    if stop.load(Ordering::SeqCst) { break; }
    let answer = agent.get(url).call()?; // blocks up to 30 s, deaf to `stop`
}
```

```rust
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, RecvTimeoutError};
use std::thread;
use std::time::Duration;

/// How a call run under a stop flag ended without its answer.
#[derive(Debug, PartialEq, Eq)]
pub enum Ended {
    /// The flag was set first; the call's thread ends on its own timeout.
    Stopped,
    /// The call's thread died (a panic) without an answer.
    Lost,
}

/// Runs `call`, a blocking call that never reads `stop`, on its own thread, and waits for
/// it in 50 ms slices, so a set flag returns at once.
pub fn until_stopped<T: Send + 'static>(
    stop: &AtomicBool,
    call: impl FnOnce() -> T + Send + 'static,
) -> Result<T, Ended> {
    let (answer, answered) = mpsc::channel();
    thread::spawn(move || {
        // Err: the caller stopped and nobody reads this answer; expected.
        drop(answer.send(call()));
    });
    loop {
        match answered.recv_timeout(Duration::from_millis(50)) {
            Ok(value) => return Ok(value),
            Err(RecvTimeoutError::Timeout) => {
                if stop.load(Ordering::SeqCst) {
                    return Err(Ended::Stopped);
                }
            }
            Err(RecvTimeoutError::Disconnected) => return Err(Ended::Lost),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;
    use std::time::Instant;

    #[test]
    fn a_stop_returns_while_the_call_still_blocks() {
        let stop = Arc::new(AtomicBool::new(false));
        // The call waits on a channel nobody sends to, as a stalled request waits.
        let (hold, never) = mpsc::channel::<()>();
        let setter = Arc::clone(&stop);
        let (started, began) = mpsc::channel();
        let waiter = thread::spawn(move || {
            started.send(()).expect("told");
            until_stopped(&setter, move || never.recv().is_ok())
        });
        began.recv().expect("the wait began");
        let set = Instant::now();
        stop.store(true, Ordering::SeqCst);
        assert_eq!(waiter.join().expect("joined"), Err(Ended::Stopped));
        assert!(set.elapsed() < Duration::from_secs(1));
        drop(hold);
    }

    #[test]
    fn an_answer_before_the_stop_is_returned() {
        let stop = AtomicBool::new(false);
        assert_eq!(until_stopped(&stop, || 42), Ok(42));
    }
}
```

## A blocking socket a library connects by address has no timeout: connect it yourself and set the bounds before the handshake

**Applies:** rust · **Recorded cases:** 1

A sync client that takes an address (an implicit-TLS FTP connect, many SMTP or database
clients) calls `TcpStream::connect` and keeps a stream with no read or write timeout: a
peer that accepts and then sends nothing holds the call as long as the kernel keeps the
socket. Connect the stream yourself with `connect_timeout`, set `set_read_timeout` and
`set_write_timeout`, then hand the library the ready stream (patch in an entry point that
takes one if it has none), and do the same in its builder for any second connection (a
data channel). `tokio::time::timeout` around `spawn_blocking` frees the caller but leaves
the thread blocked in `read`. Bound each call, not the transfer: a total deadline needs a
guess at the link's speed, and a silent peer is caught by the per-call bound.

```rust
// BAD: the library connects by address; nothing bounds a silent peer
let ftp = FtpStream::connect_secure_implicit("printer:990", tls, "printer.local")?;
```

```rust
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

/// A TCP connection with its bounds set before a byte of TLS goes over it.
pub fn connect_bounded(
    addr: SocketAddr,
    connect: Duration,
    io: Duration,
) -> std::io::Result<TcpStream> {
    let stream = TcpStream::connect_timeout(&addr, connect)?;
    stream.set_read_timeout(Some(io))?;
    stream.set_write_timeout(Some(io))?;
    Ok(stream)
}
```

## A piped CLI restores SIGPIPE's default: Rust ignores it and `println!` panics on a closed pipe

**Applies:** rust · **Caught by:** an integration test that reads a few bytes of a large output, then closes the pipe; clippy `disallowed-macros` on `println!` where SIGPIPE stays ignored · **Recorded cases:** 7

The Rust runtime sets SIGPIPE to "ignore" before `main` runs. A write to a pipe whose reader
has gone (`| head`, `grep -m1`, quitting `less`) then fails with EPIPE instead of killing the
process, and `print!`/`println!` panic on any write error: `failed printing to stdout: Broken
pipe (os error 32)`, a backtrace, exit 101. A CLI whose output is meant to be piped restores the
default disposition as the first statement of `main`, so it dies on signal 13 like any other
Unix filter (the shell reports 141 for that stage). Do it once at the process boundary, not by
handling `BrokenPipe` at each print site: the next `println!` someone adds cannot bring the panic
back. The panic needs the output to outgrow the pipe buffer (64 KiB on Linux); below that the
kernel takes the whole output before the reader closes, so demo data and small test fixtures
never show it. A test has to generate output past the buffer and assert that it did. Two
caveats. A CLI that also writes to sockets cannot take the default: std's `TcpStream::write`
passes `MSG_NOSIGNAL`, but `TcpStream::write_vectored` is a plain `writev`, so with `SIG_DFL` a
peer that closed kills the process (exit 141) where `write` would have returned EPIPE, and
rustls writes TLS records vectored (through tokio-rustls and mio as well), so every HTTPS client
is exposed; a C library (libgit2) is safe only if each of its sends passes the flag. Such a CLI
keeps SIGPIPE ignored and prints through one macro that dies of SIGPIPE on `BrokenPipe`
(below), with clippy's `disallowed-macros` banning `println!` and `print!` so the next print
cannot bring the panic back. And a library or a long-running server must not change a
process-wide disposition at all; there, write with `writeln!` to a locked stdout and treat
`ErrorKind::BrokenPipe` as a clean end.
From the caller's side the same death cuts work short: a command that prints first and
writes its result after (a lock file, a database) dies at its next line when `| head`
has gone, and the write never happens. Never cut the output of a command whose side
effect matters; send it to a file, or read it whole.

```rust
// BAD: inherits the runtime's SIGPIPE ignore; `prog | head -1` panics past 64 KiB
fn main() {
    for n in 0..100_000 {
        println!("item {n}");
    }
}
```

```rust
/// Undo the Rust runtime's SIGPIPE ignore: die quietly on signal 13 when the
/// reader goes away, like any Unix filter.
fn restore_default_sigpipe() {
    // SAFETY: signal(2) with a constant disposition, before any output and
    // before any thread exists; it only changes this process's SIGPIPE.
    unsafe {
        libc::signal(libc::SIGPIPE, libc::SIG_DFL);
    }
}

fn main() {
    restore_default_sigpipe();
    for n in 0..100_000 {
        println!("item {n}");
    }
}
```

`prog | head -1` with the BAD version: pipe status `101 0` and the panic on stderr. With the
GOOD one: `141 0`, nothing on stderr.

For a CLI that also writes to sockets, SIGPIPE stays ignored and stdout goes through one macro:

```rust
/// Ends the process the way a Unix filter ends when its reader has gone.
fn die_of_broken_pipe() -> ! {
    // SAFETY: restores the default disposition, then raises the signal; the
    // process ends inside raise, so nothing after it runs.
    unsafe {
        libc::signal(libc::SIGPIPE, libc::SIG_DFL);
        libc::raise(libc::SIGPIPE);
    }
    unreachable!("SIGPIPE with its default disposition ends the process")
}

/// One stdout write: a closed pipe ends the process by SIGPIPE, any other
/// error panics as `println!` would.
fn checked(result: std::io::Result<()>) {
    match result {
        Ok(()) => {}
        Err(e) if e.kind() == std::io::ErrorKind::BrokenPipe => die_of_broken_pipe(),
        Err(e) => panic!("failed printing to stdout: {e}"),
    }
}

/// `println!` for a CLI that keeps SIGPIPE ignored because it also talks to
/// the network; clippy.toml's `disallowed-macros` bans `println!`/`print!`.
macro_rules! outln {
    ($($arg:tt)*) => {{
        use std::io::Write as _;
        checked(writeln!(std::io::stdout().lock(), $($arg)*));
    }};
}

fn list(items: &[&str]) {
    for item in items {
        outln!("{item}");
    }
}
```

```toml
# clippy.toml next to the CLI's Cargo.toml
disallowed-macros = [
    { path = "std::println", reason = "panics on a closed pipe; use outln!" },
    { path = "std::print", reason = "panics on a closed pipe; use outln!" },
]
```

## A C library in a Rust binary runs in the C locale: set LC_CTYPE to C.UTF-8 first in main

**Applies:** rust · **Recorded cases:** 2

A C program calls `setlocale(LC_ALL, "")` near the top of `main`; Rust never calls setlocale,
so every C library linked into a Rust binary runs in the "C" locale (ASCII). A library that
converts text into "the current locale" then fails on every non-ASCII value, and may drop the
value instead of returning an error: libarchive converts a 7z's UTF-16 names, the names of a zip
with the UTF-8 flag and pax records this way, and when a conversion fails it clears every form
of the name, so `archive_entry_pathname` and `archive_entry_pathname_utf8` both return NULL
(the header only reports ARCHIVE_WARN). Set `LC_CTYPE` once, as the first statement of `main`,
before any thread exists (setlocale is not thread-safe), to a fixed UTF-8 locale: `"C.UTF-8"`,
never `""`, which reads LANG and brings the failure back for a LANG=C login. Change only
LC_CTYPE; collation, numbers and messages stay "C". Where the library is called only from
known code paths, a per-thread locale does the same without touching the process or needing
the first line of `main`. Test with a fixture that needs the
conversion (a 7z or a UTF-8-flagged zip, kept as bytes in the test) and switch the test's own
thread with `uselocale`: a setlocale in a test races the other test threads. Probe the library
in the C locale before coding a fallback; the obvious one may not exist.

```rust
fn main() {
    utf8_ctype();
    // ... start threads, the async runtime, the C libraries
}

/// C libraries that convert text into "the current locale" (libarchive's
/// member names, iconv with "") see UTF-8 instead of ASCII. A fixed name, not
/// "" (the environment): a LANG=C login must not bring the failure back.
fn utf8_ctype() {
    // SAFETY: first statement of main, no other thread exists yet (setlocale
    // is not thread-safe); the argument is a NUL-terminated literal.
    unsafe {
        libc::setlocale(libc::LC_CTYPE, c"C.UTF-8".as_ptr());
    }
}
```

## A ZipCrypto password check is one byte: read the member's data before calling the password right

**Applies:** general · **Caught by:** a pty test that failed once in about 40 runs · **Recorded cases:** 1

Old-style zip encryption (ZipCrypto) checks a password against a single byte of the
member's header, so about one wrong password in 256 passes the check. libarchive reports
`Incorrect passphrase` only from that byte; a wrong password that passes it decrypts to
garbage, and the failure comes later as `ZIP decompression failed` or `ZIP bad CRC`, in
whatever read hits it first. A prompt that tries the first block and calls the password
right unless it saw `Incorrect passphrase` lets those through to the copy. Verify by
reading a member's data to its end, where the CRC is checked, and treat any failure there
as "wrong password (or damaged data)": nothing tells the two apart. Pick the smallest
encrypted member the action needs and cap the read (a sink that refuses after N bytes):
garbage fed to an inflater fails within its first blocks, so only a large stored member
can still slip past, and its CRC fails the copy. Test with a fixed archive and a wrong
password found by a loop to pass its check byte, and assert first that it does pass it; a
fresh archive per run makes the test depend on luck.

```rust
// BAD: only the check byte's answer counts as a wrong password
match read_first_block(&mut member) {
    Err(e) if e.to_string().contains("Incorrect passphrase") => Verdict::Wrong,
    _ => Verdict::Right, // 1 wrong password in 256 lands here
}
```

```rust
use std::io::{self, Read, Write};

/// Refuses with BrokenPipe once `left` bytes went through: the probe stops there.
struct CapSink {
    left: u64,
}

impl Write for CapSink {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        if self.left == 0 {
            return Err(io::Error::from(io::ErrorKind::BrokenPipe));
        }
        let n = buf.len().min(usize::try_from(self.left).unwrap_or(usize::MAX));
        self.left -= u64::try_from(n).unwrap_or(u64::MAX);
        Ok(n)
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

/// The password holds only if the member's data reads to its end (where the
/// CRC is checked) or to the cap; any other error is "wrong (or damaged)".
pub fn password_holds(member: &mut impl Read, cap: u64) -> bool {
    match io::copy(member, &mut CapSink { left: cap }) {
        Ok(_) => true,
        Err(e) => e.kind() == io::ErrorKind::BrokenPipe,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A member whose data fails after a few good bytes, as garbage does.
    struct Garbage(u8);

    impl Read for Garbage {
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            if self.0 == 0 {
                return Err(io::Error::other("ZIP decompression failed (-3)"));
            }
            self.0 -= 1;
            buf[0] = 0;
            Ok(1)
        }
    }

    #[test]
    fn a_failure_past_the_check_byte_is_a_wrong_password() {
        assert!(!password_holds(&mut Garbage(3), 1 << 22));
        assert!(password_holds(&mut &b"plain member"[..], 1 << 22));
        assert!(password_holds(&mut Garbage(10), 4), "the cap ends the probe first");
    }
}
```

## The end of a C library's data is its return code, never an empty buffer; hold the bytes to the header's size

**Applies:** general · **Recorded cases:** 1

A C read API that answers through out-parameters (`archive_read_data_block(a, &buf, &len, &off)`) says "done"
with its documented return code (`ARCHIVE_EOF`). An `OK` answer with length 0, NULL buffer or not, means "nothing
yet, ask again": a decoder that has just started may give one before every block. Taking an empty answer for the
end stops early, and a writer that then pads to the promised size with `set_len` turns the bug into a file of
zeros that looks right. Loop on the return code only, bound the empty answers in a row (a stuck reader is an
error, not a spin), and hold what came to what was promised: blocks never go back, never pass the header's size,
and reach it at the end unless the format marks the entry sparse. Test every format you open with a fixture made
by that format's own tool, even one the library can only read.

```rust
// BAD: an empty answer taken for the end
ARCHIVE_OK if size == 0 => {
    if buf.is_null() {
        return Ok(None); // RAR5 says this before its first block
    }
    continue;
}
```

```rust
/// What one entry's data blocks must add up to; the reader calls it per answer.
#[derive(Debug, Default)]
pub struct DataCheck {
    at: u64,
    size: Option<u64>,
    exact: bool,
    empty: u32,
}

/// Empty answers in a row before the reader counts as stuck.
const EMPTY_MAX: u32 = 1 << 20;

impl DataCheck {
    /// `size` when the header gave one; `sparse` when it carries a sparse map.
    pub fn new(size: Option<u64>, sparse: bool) -> Self {
        DataCheck { at: 0, size, exact: !sparse, empty: 0 }
    }

    /// An OK answer with no data: ask again, unless the reader is going round.
    pub fn empty(&mut self) -> Result<(), String> {
        self.empty += 1;
        if self.empty >= EMPTY_MAX {
            return Err(format!("no data {} times in a row", self.empty));
        }
        Ok(())
    }

    /// A block of `len` bytes at `offset`.
    pub fn block(&mut self, offset: u64, len: usize) -> Result<(), String> {
        self.empty = 0;
        if offset < self.at {
            return Err(format!("data went back from byte {} to {offset}", self.at));
        }
        let end = offset.saturating_add(u64::try_from(len).unwrap_or(u64::MAX));
        if self.size.is_some_and(|size| end > size) {
            return Err("more data than the header's size".to_owned());
        }
        self.at = end;
        Ok(())
    }

    /// The return code said the entry is done.
    pub fn end(&self) -> Result<(), String> {
        match self.size {
            Some(size) if self.exact && self.at != size => Err(format!("ended at byte {} of {size}", self.at)),
            _ => Ok(()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_empty_answer_is_not_the_end_and_a_short_entry_fails() {
        let mut c = DataCheck::new(Some(10), false);
        c.empty().unwrap();
        c.block(0, 4).unwrap();
        assert!(c.end().is_err(), "4 of 10 bytes is not a whole entry");
        c.empty().unwrap();
        c.block(4, 6).unwrap();
        c.end().unwrap();
        assert!(c.block(0, 1).is_err(), "never back");
    }
}
```

## A linked C library loads its whole dependency tree before main: dlopen a feature's heavy library at first use

**Applies:** rust · **Recorded cases:** 1

`#[link(name = "x")]` (or a `-lx` from a build script or a -sys crate) writes the library into
the binary's DT_NEEDED list. Before `main` runs, the loader maps it and everything it needs,
relocates them and runs their constructors, on every start, whatever this run does. A media
library is the extreme: libmpv brings ffmpeg, which brings TLS, audio servers, SDL, Kerberos and
a hundred more. None of that shows in the program's own timers, which start at `main`, so the
cost gets blamed on the GUI toolkit. Measure it from outside: time the program's do-nothing
path (`--version`) against `true`, count `ldd` lines, and `dlopen` each NEEDED library in a
fresh process to rank them. If one optional feature's library dominates, stop linking it: open
it with `dlopen` where the feature starts, look up only the symbols you call, keep them in a
`OnceLock<Result<Table, String>>`, and give each a wrapper with the old name and signature so
the call sites stay. Use `RTLD_NOW` (a missing symbol fails at load, not mid-call) and
`RTLD_LOCAL`; open the versioned soname (`libx.so.2`, never `libx.so`), so a breaking release
fails with a message instead of a crash; the error names the package to install. The package
keeps the dependency: namcap will call it "may not be needed", because the linker no longer
names it. The first use of the feature pays the load once.

```rust
use std::ffi::{c_char, c_void, CStr};
use std::sync::OnceLock;

/// The functions this program calls, looked up once.
struct Zlib {
    zlib_version: unsafe extern "C" fn() -> *const c_char,
}

static ZLIB: OnceLock<Result<Zlib, String>> = OnceLock::new();

/// Called where the feature starts; every later call returns the first answer.
fn load() -> Result<&'static Zlib, String> {
    ZLIB.get_or_init(open).as_ref().map_err(Clone::clone)
}

fn open() -> Result<Zlib, String> {
    // SAFETY: a NUL-terminated name; the handle stays open for the life of the process
    let h = unsafe { libc::dlopen(c"libz.so.1".as_ptr(), libc::RTLD_NOW | libc::RTLD_LOCAL) };
    if h.is_null() {
        return Err(format!("cannot load libz.so.1 (the zlib package): {}", dlerror()));
    }
    Ok(Zlib { zlib_version: sym(h, c"zlibVersion")? })
}

/// One symbol as a function pointer of type `T`; the field's type states the C signature.
fn sym<T: Copy>(h: *mut c_void, name: &CStr) -> Result<T, String> {
    assert_eq!(size_of::<T>(), size_of::<*mut c_void>());
    // SAFETY: a live handle from dlopen and a NUL-terminated name
    let p = unsafe { libc::dlsym(h, name.as_ptr()) };
    if p.is_null() {
        return Err(format!("libz.so.1 has no {}: {}", name.to_string_lossy(), dlerror()));
    }
    // SAFETY: T is the function pointer type the C header gives this symbol
    Ok(unsafe { std::mem::transmute_copy::<*mut c_void, T>(&p) })
}

fn dlerror() -> String {
    // SAFETY: dlerror takes nothing; its text lives until the next dl call on this thread
    let e = unsafe { libc::dlerror() };
    if e.is_null() {
        return "no reason given".into();
    }
    // SAFETY: a non-null dlerror result is a NUL-terminated string
    unsafe { CStr::from_ptr(e) }.to_string_lossy().into_owned()
}

fn main() {
    // the path that needs no zlib never calls load(); the one that does pays once
    match load() {
        Ok(z) => {
            // SAFETY: zlibVersion takes nothing and returns a static NUL-terminated string
            let v = unsafe { CStr::from_ptr((z.zlib_version)()) };
            println!("zlib {}", v.to_string_lossy());
        }
        Err(e) => eprintln!("{e}"),
    }
}
```

## A C call's integer return is its only refusal: turn it into a `Result` at the boundary

**Applies:** rust · **Caught by:** a headless check that compared the app's lines with the C library's own output for the same file · **Recorded cases:** 1

A C library says "no" by returning a negative `c_int` and changing nothing. Rust's
`unused_must_use` fires for a dropped `Result`, never for a dropped integer, so a call written
as a statement (`unsafe { ffi::observe(h, id, name, format) };`) compiles clean and a refusal
vanishes. The feature then half works: whatever the library would have filled stays empty, and a
unit test that feeds the code's own fake values passes. Wrap each raw call so it returns
`Result<_, Error>` carrying the library's error text; the compiler then flags every caller that
ignores it, and the caller that cannot fail the program prints the refusal instead of dropping it.

```rust
use std::ffi::{CString, c_char, c_int};

#[derive(Debug, PartialEq)]
pub struct CError(pub c_int, pub &'static str);

/// Stand-in for the library's call and its error text.
unsafe fn raw_observe(_id: u64, _name: *const c_char, format: c_int) -> c_int {
    if format == 2 { -9 } else { 0 }
}
fn error_text(code: c_int) -> &'static str {
    if code == -9 { "unsupported format for accessing property" } else { "error" }
}

/// The only way the rest of the program reaches the call: a refusal is a `Result`,
/// so a caller that drops it gets `unused_must_use`.
pub fn observe(id: u64, name: &str, format: c_int) -> Result<(), CError> {
    let c = CString::new(name).map_err(|_| CError(-4, "name holds a NUL"))?;
    // SAFETY: a NUL-terminated name that lives through the call
    let rc = unsafe { raw_observe(id, c.as_ptr(), format) };
    if rc < 0 { Err(CError(rc, error_text(rc))) } else { Ok(()) }
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_refused_format_comes_back_as_an_error() {
        assert_eq!(
            super::observe(20, "video-format", 2),
            Err(super::CError(-9, "unsupported format for accessing property"))
        );
        assert_eq!(super::observe(20, "video-format", 1), Ok(()));
    }
}
```

## A rebuild drops file capabilities: build the setcap'd binary only on purpose

**Applies:** general · **Recorded cases:** 1

`setcap` stores capabilities in an extended attribute of that one file. Cargo
writes a new file at every relink, and the new file has none. In a workspace
with one capability-bearing binary: give that crate no path dependency on the
others, so a change elsewhere never relinks it; never `cargo build
--workspace` in the dev loop (`-p` the other crates, or a recipe that names
them); and make a test that needs the capabilities fall back to an installed
capped copy or fail, never skip. `cargo test` builds a package's binaries only
for that package's own integration tests (cargo-test(1)), so a capped crate
without a `tests/` directory survives `cargo test --workspace`; `cargo build
--workspace` relinks it. Packaging sets the capabilities in `package()`, so
an installed copy carries them.

## `/proc/PID/fdinfo` `pos` counts bytes only for regular files: check the target's type first

**Applies:** general · **Recorded cases:** 2

`pos` in fdinfo is the open file's position. For a regular file it is a byte
offset; for a directory it is the filesystem's readdir position cookie, which
can be a huge number. A tool
that derives "bytes moved" from `pos` deltas must check what the fd points at:
`std::fs::metadata("/proc/PID/fd/N")` follows the link, and only
`is_file()` targets count. Keep the path-based rules for fixture trees whose
links resolve nowhere, but never let a path rule stand in for the type check.
Even on a regular file `pos` moves only for `read`/`write`: `pread`, `pwrite`,
`preadv`, `mmap` and io_uring at an offset leave it still, so a `pos` delta is
a floor and a reader built on `pread` shows none at all. Count bytes in the
kernel (or from `/proc/PID/io`) and use `pos` only to name the file.

```rust
use std::fs;
use std::path::Path;

/// True when `/proc/<pid>/fd/<n>` resolves to a regular file, the only fd
/// type whose fdinfo `pos` is a byte offset. `None`: the link resolves
/// nowhere (a fixture tree, or the fd closed meanwhile).
pub fn fd_is_regular_file(proc_root: &Path, pid: u32, fd: u32) -> Option<bool> {
    let link = proc_root.join(pid.to_string()).join("fd").join(fd.to_string());
    fs::metadata(link).ok().map(|m| m.is_file())
}

#[test]
fn a_directory_fd_is_not_a_file() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("fdcheck-{:x}", RandomState::new().hash_one(0)));
    fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let fds = dir.join("1").join("fd");
    fs::create_dir_all(&fds).unwrap();
    std::os::unix::fs::symlink("/", fds.join("6")).unwrap();
    assert_eq!(fd_is_regular_file(&dir, 1, 6), Some(false));
    assert_eq!(fd_is_regular_file(&dir, 1, 7), None);
    fs::remove_dir_all(&dir).unwrap();
}
```

## Hooks on `vfs_read`/`vfs_write` miss in-kernel copies: diff against `/proc/PID/io` on every run

**Applies:** general · **Recorded cases:** 1

`copy_file_range`, `sendfile` and `splice` move file bytes inside the kernel
without calling `vfs_read` or `vfs_write`, so an eBPF tool that counts bytes in
`fexit/vfs_read`, `vfs_write`, `vfs_readv` and `vfs_writev` sees none of them.
Rust's own `std::io::copy` between two `File`s issues `copy_file_range`
(strace, 2026-10-25), and so do `cp` and update clients. The kernel's
per-process `rchar`/`wchar` in `/proc/PID/io` do count `copy_file_range` and
`sendfile` (not `splice`, which neither counts). An exact tier built on those
hooks diffs each process's `rchar`/`wchar` advance against its own bytes on
every run and prints the excess; a one-time calibration on ordinary processes
is not enough. Then hook the copy paths, and measure each path against
`/proc/self/io` before trusting it.

```rust
use std::fs;

/// `rchar` and `wchar` of one process: what its read and write paths moved,
/// files, pipes and sockets alike, `copy_file_range` and `sendfile` included.
pub fn rw_chars(pid: u32) -> Option<(u64, u64)> {
    let text = fs::read_to_string(format!("/proc/{pid}/io")).ok()?;
    let field = |name: &str| {
        text.lines()
            .find_map(|l| l.strip_prefix(name)?.strip_prefix(": ")?.parse::<u64>().ok())
    };
    Some((field("rchar")?, field("wchar")?))
}

#[test]
fn std_io_copy_moves_rchar_and_wchar() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("rwchars-{:x}", RandomState::new().hash_one(0)));
    fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    fs::write(dir.join("a"), vec![1u8; 1 << 20]).unwrap();
    let mut a = fs::File::open(dir.join("a")).unwrap();
    let mut b = fs::File::create(dir.join("b")).unwrap();
    let (r0, w0) = rw_chars(std::process::id()).unwrap();
    std::io::copy(&mut a, &mut b).unwrap();
    let (r1, w1) = rw_chars(std::process::id()).unwrap();
    assert!(r1 - r0 >= 1 << 20 && w1 - w0 >= 1 << 20);
    fs::remove_dir_all(&dir).unwrap();
}
```

## A list of a process's children leaves living ones out: count it once two reads agree

**Applies:** general · **Recorded cases:** 1

`/proc/PID/task/TID/children` is walked child by child, and the lock is let
go in between. When one ends in the middle, the kernel finds its place again
by counting, and the child after it is left out. `/proc/PID/task` itself
ends early in the same way when a thread ends. Read all lists of a process
again until two reads in a row are equal (with a limit on the tries), and
let nothing that is missing from one look reset a timer or end a watch.

Two more moments in which a live process looks like another one:

- Its name is the old one for a moment after `spawn` is back: the kernel
  frees the parent before it sets the name. A test that looks a program up
  by name waits until the program has answered something.
- Its output is another file while bash runs `echo x >&2`: a builtin has no
  process of its own, so the shell itself is redirected and put back. A
  test that reads "x" and then compares `/proc/PID/fd/1` races with that.

## A helper child shares your process group: the terminal's Ctrl-C kills it before you can stop it

**Applies:** rust · **Recorded cases:** 1

`Command::spawn` leaves the child in the parent's process group, and a
terminal's Ctrl-C sends SIGINT to the whole foreground group. A helper the
parent stops by its own protocol (close its stdin, then read its last output)
dies of the signal first: the last output is lost and the exit status reads
"signal 2". Spawn such helpers with `CommandExt::process_group(0)` so only the
parent gets the signal, and run the stop protocol from the parent's handler.
The helper still ends if the parent is killed, because its stdin reaches end
of file. A test signals the parent's group the way a terminal does (spawn the
parent with `process_group(0)`, then `kill -s INT -- -<pgid>`).

```rust
use std::os::unix::process::CommandExt;
use std::process::{Child, Command, Stdio};

/// A helper stopped by closing its stdin, in its own process group so that a
/// terminal's Ctrl-C reaches only the parent.
pub fn spawn_helper(program: &str) -> std::io::Result<Child> {
    Command::new(program)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .process_group(0)
        .spawn()
}

/// Field 5 of `/proc/<pid>/stat`: the process group id.
#[cfg(test)]
fn pgrp(pid: u32) -> u32 {
    let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).unwrap();
    let (_, after) = stat.rsplit_once(") ").unwrap();
    after.split(' ').nth(2).unwrap().parse().unwrap()
}

#[test]
fn the_helper_leads_its_own_group_and_stops_on_stdin_close() {
    use std::io::Write;
    let mut child = spawn_helper("cat").unwrap();
    assert_eq!(pgrp(child.id()), child.id());
    assert_ne!(pgrp(child.id()), pgrp(std::process::id()));
    child.stdin.take().unwrap().write_all(b"last\n").unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    assert_eq!(out.stdout, b"last\n");
}
```

## One Ctrl-C reaches you twice, as your child's death and as your own signal: count signals where you take them

**Applies:** rust · **Recorded cases:** 1

A child left in the foreground group (a prompt, `pacman`, `git`) and its
parent both get the terminal's SIGINT. The parent often learns of it first
from the child's exit status; its own copy is still in the channel or the
self-pipe. A clean-up that reads "a signal while I wait" as "the user
insists" then kills at once, on the first Ctrl-C. The opposite fault sits
beside it: a loop that drains the queue and keeps only the first signal
loses the second one, and a stuck child lives until the time limit. Count
every signal at the one place that takes it off the queue, hand the count to
the clean-up, and when the interrupt is known from a child's status alone
(count 0), take the next signal as the first.

```rust
/// How many further signals kill what still runs, once the run was
/// interrupted and has taken `taken` signals off its queue. With none taken
/// the interrupt is known from a child's status: the next may be the same one.
pub fn signals_to_kill(taken: usize) -> usize {
    2usize.saturating_sub(taken)
}

#[test]
fn one_ctrl_c_leaves_time_and_two_kill() {
    assert_eq!(signals_to_kill(0), 2); // its own copy is still queued
    assert_eq!(signals_to_kill(1), 1);
    assert_eq!(signals_to_kill(2), 0); // at once
    assert_eq!(signals_to_kill(3), 0);
}
```

## A FIFO a child must hold is close-on-exec: clear `FD_CLOEXEC` around that one spawn

**Applies:** rust · **Caught by:** a test that kills the parent · **Recorded cases:** 1

Rust's standard library opens every file with `O_CLOEXEC`, so no child inherits it. A shell does the
opposite: a descriptor opened with `exec {fd}<>fifo` stays open in every command it runs. A port from
shell to Rust drops each descriptor the children used to hold, with no error. It matters for a FIFO
whose path you hand on, as make's jobserver (`MAKEFLAGS=--jobserver-auth=fifo:PATH`): make opens it
read-only, and that open blocks until some process has the FIFO open for writing. While the parent
lives it is that writer. Once it is killed (SIGKILL, the OOM killer), a make that a surviving child
starts waits forever. Clear the flag on that descriptor around the one spawn that must hold it, set it
again right after, and spawn from one thread, or a child spawned meanwhile inherits it too. A test
kills the parent with SIGKILL while a child runs and checks that the child's next make ends.

```rust
use std::fs::File;
use std::io;
use std::os::fd::AsRawFd;
use std::process::{Child, Command};

/// Set or clear close-on-exec on `file`.
fn set_cloexec(file: &File, on: bool) -> io::Result<()> {
    let flags = if on { libc::FD_CLOEXEC } else { 0 };
    // SAFETY: F_SETFD on a descriptor `file` owns; no memory is passed
    if unsafe { libc::fcntl(file.as_raw_fd(), libc::F_SETFD, flags) } == -1 {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}

/// Spawn `cmd` holding `fifo` open, as a build handed the FIFO's path as
/// make's jobserver must. Only this child inherits it: spawn from one thread.
pub fn spawn_holding(cmd: &mut Command, fifo: &File) -> io::Result<Child> {
    set_cloexec(fifo, false)?;
    let child = cmd.spawn();
    // set again after a failed spawn too; if this fails, later children hold
    // the FIFO as well, which only keeps a writer alive longer
    if let Err(e) = set_cloexec(fifo, true) {
        eprintln!("the FIFO stays open in later children: {e}");
    }
    child
}

#[test]
fn only_the_child_spawned_holding_it_has_the_fifo() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("fifo-{:x}", RandomState::new().hash_one(0)));
    std::fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let path = dir.join("jobserver");
    let c_path = std::ffi::CString::new(path.as_os_str().as_encoded_bytes()).unwrap();
    // SAFETY: a NUL-terminated path
    assert_eq!(unsafe { libc::mkfifo(c_path.as_ptr(), 0o600) }, 0);
    // read and write: the open does not wait for another end
    let fifo = std::fs::OpenOptions::new().read(true).write(true).open(&path).unwrap();
    let probe = format!("test -p /proc/self/fd/{}", fifo.as_raw_fd());
    let held = spawn_holding(Command::new("sh").args(["-c", &probe]), &fifo)
        .unwrap()
        .wait()
        .unwrap();
    let later = Command::new("sh").args(["-c", &probe]).status().unwrap();
    std::fs::remove_dir_all(&dir).unwrap();
    assert!(held.success(), "the build does not hold the FIFO");
    assert!(!later.success(), "a later child inherited the FIFO");
}
```

## A child that outlives you goes in its own session: `setsid` in `pre_exec`, never with `process_group(0)`

**Applies:** rust · **Caught by:** review against the spike that measured the spawn, then a test that reads the child's session id · **Recorded cases:** 2

`process_group(0)` (the lesson above) keeps a terminal's Ctrl-C off a helper, but the child stays in the
terminal's session with that terminal as its controlling tty: if it touches the tty from its background
group it is stopped (SIGTTIN, SIGTTOU), and a stopped member of a group orphaned by the parent's exit gets
SIGHUP. A child meant to outlive the parent and its terminal (a client you hand work to, a daemon) goes in a
session of its own: `setsid()` in a `pre_exec` closure, which also makes it its group's leader. Pick one,
never both: `setsid` refuses a process that already leads a group, and std applies `process_group` before
it runs `pre_exec` closures, so with both set every spawn fails with EPERM ("Operation not permitted"). Check
`setsid`'s return value: ignored, the same mistake starts the child quietly in the old session. A test reads
field 6 of `/proc/<pid>/stat` (the session id) and expects the child's own pid.

```rust
// BAD: the child leads a group before pre_exec runs; setsid fails, unnoticed
command.process_group(0);
unsafe { command.pre_exec(|| { libc::setsid(); Ok(()) }); }
```

```rust
use std::os::unix::process::CommandExt;
use std::process::{Child, Command, Stdio};

/// Starts a program that must outlive this process and its terminal: no
/// stdio inherited, a session (and so a process group) of its own.
pub fn spawn_detached(program: &str, args: &[&str]) -> std::io::Result<Child> {
    let mut command = Command::new(program);
    command
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    // SAFETY: runs in the forked child before exec; setsid and reading errno
    // are async-signal-safe and allocate nothing. No process_group(0) here:
    // the child would lead a group already and setsid would fail with EPERM.
    unsafe {
        command.pre_exec(|| {
            if libc::setsid() == -1 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    command.spawn()
}

/// Field 6 of `/proc/<pid>/stat`: the session id.
#[cfg(test)]
fn session_id(pid: u32) -> u32 {
    let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).unwrap();
    let (_, after) = stat.rsplit_once(") ").unwrap();
    after.split(' ').nth(3).unwrap().parse().unwrap()
}

#[test]
fn the_detached_child_leads_its_own_session() {
    let mut child = spawn_detached("sleep", &["1"]).unwrap();
    assert_eq!(session_id(child.id()), child.id());
    child.wait().unwrap();
}
```

## A child's pipe closes before it is a zombie: after EOF, read `PF_EXITING`, never only `try_wait`

**Applies:** general · **Caught by:** a test whose fake child exits at once, run 30 times in a row · **Recorded cases:** 1

A dying process closes its files (`exit_files` in `do_exit`) before `exit_notify` makes it a zombie, so
EOF on a pipe it held can reach you while `waitpid(WNOHANG)` (`Child::try_wait`) still says it runs, and
`waitid` with `WNOWAIT` has the same window. Code that reads "EOF and still running" as "the child is
ready" takes a dead child for a live one, now and then. The kernel sets `PF_EXITING` (0x4) at the start of
`do_exit`, before the files go: field 9 of `/proc/<pid>/stat` holds the flags. Count the fields from after
the last `)` (the command name may hold spaces and parentheses), and take a zombie state or a stat you
cannot read as exiting. A grace sleep after EOF is a guess under load and a delay on every call.

```rust
/// True once the process has begun to exit (or is gone): `PF_EXITING` in
/// field 9 of `/proc/<pid>/stat`, a zombie or dead state, or no stat.
pub fn exiting(pid: u32) -> bool {
    match std::fs::read_to_string(format!("/proc/{pid}/stat")) {
        Ok(stat) => stat_exiting(&stat),
        Err(_) => true,
    }
}

fn stat_exiting(stat: &str) -> bool {
    const PF_EXITING: u64 = 0x4;
    let Some((_, rest)) = stat.rsplit_once(')') else { return true };
    let f: Vec<&str> = rest.split_whitespace().collect();
    match (f.first(), f.get(6).and_then(|s| s.parse::<u64>().ok())) {
        (Some(&("Z" | "X" | "x")), _) | (_, None) => true,
        (_, Some(flags)) => flags & PF_EXITING != 0,
    }
}

#[test]
fn the_flags_are_read_after_the_name() {
    let line = |state: &str, flags: u64| format!("42 (a (b) c) {state} 1 42 42 0 -1 {flags} 0 0");
    assert!(!stat_exiting(&line("S", 0x400100)));
    assert!(stat_exiting(&line("S", 0x400104)));
    assert!(stat_exiting(&line("Z", 0)));
    assert!(stat_exiting("42 (sh) S 1"));
    assert!(!exiting(std::process::id()));
}
```

## A parent's `/proc/PID/io` and `cutime` absorb its reaped children: diff each process against a transitive ledger

**Applies:** general · **Caught by:** a test with a three-level tree that exits in a cascade, checked against a bound the code does not compute (the box's threads for CPU, the devices for bytes) · **Recorded cases:** 1

When a parent reaps a child (`wait()`), Linux adds the child's lifetime I/O counters (`rchar`, `wchar`,
`read_bytes`, `write_bytes`, the syscall counts) to the parent's `/proc/PID/io`, and its CPU time to the
parent's `cutime`/`cstime` (fields 16 and 17 of `/proc/PID/stat`). A tool that diffs a process's counters
between two samples therefore sees every reaped child's bytes a second time, as a jump in the parent, and
summing `utime + stime + cutime + cstime` counts a child's CPU once per ancestor. Diff per process and
subtract what the jump owes: keep each process's last seen totals; when it leaves, its totals (plus what
its own reaped children still owed) are owed by the first ancestor still alive, since a parent gone in the
same window passes everything on to the grandparent. Own CPU is `utime + stime`; `cutime` is for checking
the ledger, never for adding. Old recordings can be re-derived if the raw counters were stored.

```rust
use std::collections::HashMap;

/// What each process's next counter jump holds for the children it reaped.
#[derive(Default)]
pub struct Reaped {
    owe: HashMap<u32, u64>,
}

impl Reaped {
    /// `pid` left with `last_total` as last seen; the first ancestor alive owes that plus what
    /// `pid` itself still owed (a parent gone in the same window passes it on).
    pub fn gone(&mut self, pid: u32, last_total: u64, parent: &HashMap<u32, u32>, alive: impl Fn(u32) -> bool) {
        let carried = self.owe.remove(&pid).unwrap_or(0);
        let mut p = parent.get(&pid).copied();
        for _ in 0..=parent.len() {
            match p {
                Some(a) if alive(a) => {
                    *self.owe.entry(a).or_default() += last_total + carried;
                    return;
                }
                Some(a) => p = parent.get(&a).copied(),
                None => return,
            }
        }
    }

    /// A live process's own delta: its counter jump less what it owed, the debt repaid.
    pub fn own(&mut self, pid: u32, jump: u64) -> u64 {
        let owed = self.owe.entry(pid).or_default();
        let paid = (*owed).min(jump);
        *owed -= paid;
        jump - paid
    }
}

#[test]
fn a_grandparent_is_not_charged_with_a_cascade() {
    let parent = HashMap::from([(3, 2), (2, 1)]);
    let mut r = Reaped::default();
    // 3 (100 bytes) is reaped by 2, and 2 (10 of its own) by 1, in one window
    r.gone(3, 100, &parent, |p| p != 3 && p != 2);
    r.gone(2, 10, &parent, |p| p == 1);
    assert_eq!(r.own(1, 110 + 5), 5);
}
```

## A killed writer tears a `BufWriter` log: write each record whole, and drop only an unfinished log's torn last line

**Applies:** rust · **Caught by:** a test that kills the writer mid-run (SIGKILL, or SIGHUP with no handler) and reads what it left · **Recorded cases:** 2

A `BufWriter` flushes when its buffer fills, not when a record ends, and holds the newest records
until a flush or `Drop`. A process killed between those points loses its last records and leaves the
file ending in half of one. A reader that fails on any bad line then refuses the whole file, so the
one recording that ran into trouble is the one nobody can read. For an append-only log meant to
survive its writer: one unbuffered `write_all` per record (the line built in memory first); a reader
that leaves out a last line cut off mid-write only when the log was never finished (no end marker,
no final metadata), says so with the line number, and fails on a bad line anywhere else; and counts
that the reader can recompute, never only the writer's summary written at the end. A record
appended after the end marker (a later annotation) counts as an end too, or the finished log reads as torn.

```rust
use std::fs::File;
use std::io::{self, Write};

/// One record, one `write_all` on an unbuffered file: a kill between two records leaves every
/// earlier one whole.
pub fn append(f: &mut File, record: &str) -> io::Result<()> {
    let mut line = String::with_capacity(record.len() + 1);
    line.push_str(record);
    line.push('\n');
    f.write_all(line.as_bytes())
}

/// The lines of a log and whether a torn last line was left out; a torn line in a finished log is
/// an error.
pub fn lines(text: &str, finished: bool) -> Result<(Vec<&str>, bool), String> {
    let mut lines: Vec<&str> = text.split_terminator('\n').collect();
    let torn = !text.is_empty() && !text.ends_with('\n');
    if torn {
        if finished {
            return Err(format!("line {}: cut off in a finished log", lines.len()));
        }
        lines.pop();
    }
    Ok((lines, torn))
}

#[test]
fn a_torn_tail_is_left_out_only_when_unfinished() {
    let text = "{\"a\":1}\n{\"a\":2}\n{\"a\"";
    assert_eq!(lines(text, false), Ok((vec!["{\"a\":1}", "{\"a\":2}"], true)));
    assert!(lines(text, true).is_err());
}
```

## A per-file safety check is a syscall per file: count them with `strace -c` per item, and skip the ones the target makes moot

**Applies:** general · **Recorded cases:** 3

A copy engine that gains checks (is the source still a plain file, did it
change while it was read, did the target keep the mode) gains one or two
syscalls per file each. On a 1 GiB file nobody sees it; on 10 000 small
files it is the whole regression, and a profiler of the Rust side shows
nothing because the time is in the kernel. Measure it where it lives: run
the engine under `strace -f -c`, divide each syscall's count by the files
copied, and compare that per-file table before and after the change. Then
cut what the target makes moot, never the check itself: a look-back after
`chmod` can find nothing on a filesystem that always stores the mode it
is given (ext4, btrfs, xfs, tmpfs), while vfat ignores chmod silently and
must still be looked at; `F_SETFL` alone clears `O_NONBLOCK` when the open
set no other status flag, so the `F_GETFL` before it is a wasted call.
A check that runs once per job is per-file work too when it walks the
job's entry list: key it by what decides the answer (a file's folder for
its device), each key once. A gate that should skip its costly test for
most files skips nothing when the test is an argument: Rust evaluates
`gate(len, detect_kind(path))` before `gate` can look at `len`, so the
`&&` inside it short-circuits too late. Pass the costly part as a closure
(`|| detect_kind(path)`), and test the wiring where the cost lands, not
only the gate with its answers injected.

```rust
/// Whether the mode a copy got must be read back after chmod: only a
/// filesystem known to store every mode it is given may skip the look.
/// Anything unknown (FUSE, SMB, NFS, vfat, exFAT) is looked at per file.
pub fn mode_needs_look(fs_type: &str) -> bool {
    !matches!(fs_type, "ext2" | "ext3" | "ext4" | "btrfs" | "xfs" | "tmpfs" | "f2fs")
}

#[test]
fn only_known_posix_filesystems_skip_the_look() {
    assert!(!mode_needs_look("ext4"));
    assert!(mode_needs_look("vfat"));
    assert!(mode_needs_look("fuse.sshfs"));
    assert!(mode_needs_look(""));
}
```

## A `Drop` that cleans up decides from what the value still owns, never a field the caller takes first

**Applies:** rust · **Recorded cases:** 1

`Drop` runs on the value as it is when it dies, after every `take()` and `mem::replace`
the leaving code did to it. A field that marks the value's kind (`outer: Some(..)`, "this
level made a temp copy") is often the field the leaving code moves out first, so the guard
is false on exactly the path it was written for. Decide from state nothing takes: the
resource itself (the file sits under the app's own temp root), its `Arc` count, or a flag
that exists only for the guard.

```rust
// BAD: `leave` takes `outer` before the level drops, so this never fires
impl Drop for Level {
    fn drop(&mut self) {
        if self.outer.is_some() {
            let _ = std::fs::remove_file(&*self.copy);
        }
    }
}
```

```rust
use std::hash::{BuildHasher, RandomState};
use std::os::unix::fs::DirBuilderExt;
use std::path::{Path, PathBuf};
use std::sync::{Arc, OnceLock};

/// A listing level; a nested one reads a temp copy it made.
struct Level {
    copy: Arc<PathBuf>,
    outer: Option<Box<Level>>,
}

static TEMP_ROOT: OnceLock<PathBuf> = OnceLock::new();

/// The app's own temp folder, made at the first call: a random name, open to this user only.
/// `create` fails on a name that exists, so a folder another user made first is never taken.
fn temp_root() -> &'static Path {
    TEMP_ROOT.get_or_init(|| {
        let root = std::env::temp_dir().join(format!("app-{:x}", RandomState::new().hash_one(0)));
        std::fs::DirBuilder::new().mode(0o700).create(&root).unwrap();
        root
    })
}

impl Drop for Level {
    // Decided from what the level still owns when it dies.
    fn drop(&mut self) {
        let ours = TEMP_ROOT.get().is_some_and(|root| self.copy.starts_with(root));
        if !ours || Arc::strong_count(&self.copy) > 1 {
            return;
        }
        if let Err(e) = std::fs::remove_file(&*self.copy) {
            eprintln!("{}: {e}", self.copy.display());
        }
    }
}

/// Back to the level this one was entered from.
fn leave(cur: &mut Option<Level>) {
    if let Some(mut level) = cur.take() {
        *cur = level.outer.take().map(|o| *o);
    }
}

fn main() {
    let root = temp_root();
    let copy = root.join("inner.tar");
    std::fs::write(&copy, b"x").unwrap();
    let outer = Level { copy: Arc::new(PathBuf::from("/data/pack.zip")), outer: None };
    let mut cur = Some(Level { copy: Arc::new(copy.clone()), outer: Some(Box::new(outer)) });
    leave(&mut cur);
    assert!(!Path::new(&copy).exists());
    assert!(cur.is_some_and(|l| l.outer.is_none()));
    std::fs::remove_dir(root).unwrap();
}
```

## A folder's mtime ignores writes into its files: re-stat the entries a watch event names

**Applies:** general · **Caught by:** a test that appends to a listed file and expects the new size without a rescan · **Recorded cases:** 1

A directory's own mtime (and size) moves when an entry is added, removed or renamed, never
when a file in it is rewritten in place: a log growing, an editor saving over the same inode.
A watcher that rereads a folder only when the folder's time moved (a cheap cursor gate on top
of inotify) therefore drops every content write, and the listing keeps the old size and time.
Tell the event kinds apart: a content write (notify's `EventKind::Modify(ModifyKind::Data(_))`
and `Access(AccessKind::Close(AccessMode::Write))`, inotify's `IN_MODIFY` and `IN_CLOSE_WRITE`)
carries the file's name, so re-stat those names and leave the folder gate for the rest. Cap
the names per debounce window and fall back to one full reread past the cap. A polled mount
(NFS, FUSE without inotify) has no such event; there the folder gate is all you have, and the
user needs a refresh key.

```rust
// GOOD: the fact the gate missed, pinned by a test
#[cfg(test)]
mod tests {
    use std::fs::{self, OpenOptions};
    use std::hash::{BuildHasher, RandomState};
    use std::io::Write;
    use std::os::unix::fs::DirBuilderExt;

    #[test]
    fn an_in_place_write_leaves_the_folder_mtime() {
        let dir = std::env::temp_dir().join(format!("mtime-{:x}", RandomState::new().hash_one(0)));
        fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
        let file = dir.join("app.log");
        fs::write(&file, b"one\n").unwrap();
        let before = fs::metadata(&dir).unwrap().modified().unwrap();
        std::thread::sleep(std::time::Duration::from_millis(20));
        let mut log = OpenOptions::new().append(true).open(&file).unwrap();
        log.write_all(b"two\n").unwrap();
        drop(log);
        let after = fs::metadata(&dir).unwrap().modified().unwrap();
        let grown = fs::metadata(&file).unwrap().len();
        fs::remove_dir_all(&dir).unwrap();
        assert_eq!(before, after, "the folder's mtime moved on an in-place write");
        assert_eq!(grown, 8);
    }
}
```

## A whole-second stamp cannot key a cache: trust an equal stamp only from a cache written in a later second

**Applies:** general · **Caught by:** an end-to-end test that changes the source twice in quick succession and reads the second state · **Recorded cases:** 1

Many services stamp their data's last change in whole seconds: MPD's `db_update`, a file's
mtime on some filesystems, an HTTP `Last-Modified`. A cache keyed on such a stamp, or a reload
that skips an event whose stamp equals the last one, reads two changes in one second as one:
the second change keeps the stamp, and the client keeps the first change's data with no error
anywhere. An equal stamp proves "no change" only when the cache was written in a later second
than the stamp: any change after the write then gets a stamp at least that later second. Store
the wall-clock second the cache was written beside the stamp and refetch when it is not past
the stamp. This needs the client's clock and the service's clock to agree; with a remote
service and no such guarantee, check one cheap fact of the data too (a count, one entry). A
reload that skips equal stamps and reads the cache needs the rule twice: once for the reload
(an equal stamp reloads when the data was fetched in the stamp's own second) and once for the
cache it reads, or the reload takes the stale cache and the live case fails as well.

```rust
// BAD: an equal stamp is taken as "nothing changed"
if cached.stamp == stamp_now { return cached.data; }
```

```rust
// GOOD: an equal stamp is trusted only from a cache written after the stamp's second
pub struct Cached {
    pub stamp: i64,      // the service's change stamp, whole seconds
    pub written_at: i64, // our clock, whole seconds, when the cache was written
}

pub fn usable(c: &Cached, stamp_now: i64) -> bool {
    c.stamp == stamp_now && c.written_at > c.stamp
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_cache_written_in_the_stamps_second_is_refetched() {
        // Written in second 100, the stamp's own second: a second change in 100 keeps the stamp.
        assert!(!usable(&Cached { stamp: 100, written_at: 100 }, 100));
        // Written in 101: any later change is stamped 101 or more.
        assert!(usable(&Cached { stamp: 100, written_at: 101 }, 100));
        assert!(!usable(&Cached { stamp: 100, written_at: 101 }, 102));
    }
}
```

## Never run `git` in a folder the user only browses: its `.git/config` names programs git runs

**Applies:** general · **Caught by:** an audit; a test whose crafted `core.fsmonitor` must never run · **Recorded cases:** 1

git obeys the configuration inside the repository it runs in, and that configuration can
name programs: `core.fsmonitor` runs on `git status`, and others (`core.pager`,
`core.sshCommand`, diff and filter drivers) run on other commands. A repository the user
downloaded or unpacked belongs to the user, so git's ownership check (`safe.directory`) does
not stop it, and git(1)'s SECURITY section says running git in an untrusted repository is
unsafe. A file manager, prompt or status line that shows a branch by running `git` in
whatever folder is open runs a stranger's program the moment the folder is opened. Read what
you need from the files instead: the branch is `.git/HEAD` (`ref: refs/heads/<name>`, or a
`gitdir:` file for a worktree or submodule). These files are the stranger's too: a FIFO there
holds a plain read for good and a link to `/dev/zero` fills the memory, so open without waiting
and read a small regular file only; and an escape sequence in the name commands the terminal that
draws it, so refuse a name with a control character. The path behind `gitdir:` is the stranger's
choice as well, and so is a link at `.git` or `HEAD`: it can lead to a dead mount or an automounter's
folder, where even an open with `O_NONBLOCK` waits. So the whole read runs on a thread that the
window does not wait for, in a local folder too, and the answer comes on a channel
([how](async-tokio.md#a-helpers-answer-the-event-loop-awaits-still-holds-the-loop-take-it-on-a-channel)).
Hardening with `-c` options is a list git keeps outgrowing.

```rust
use std::io::Read;
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;

/// The text of a regular file of at most 4 KiB; `None` for anything else.
fn read_small(path: &Path) -> Option<String> {
    let mut open = std::fs::OpenOptions::new();
    // O_NONBLOCK: the open of a FIFO returns at once instead of waiting for a writer.
    let file = open.read(true).custom_flags(libc::O_NONBLOCK).open(path).ok()?;
    let meta = file.metadata().ok()?;
    if !meta.is_file() || meta.len() > 4096 {
        return None;
    }
    let mut text = String::new();
    file.take(4096).read_to_string(&mut text).ok()?;
    Some(text)
}

/// The current branch of the repository at `dir`, read from the files: no git
/// process, so the repository's own config cannot run anything. A dead mount behind
/// `gitdir:` or a link can hold it for good: call it on a thread nothing waits for.
fn git_branch(dir: &Path) -> Option<String> {
    let dot_git = dir.join(".git");
    let git_dir = if dot_git.is_dir() {
        dot_git
    } else {
        // A worktree or submodule: `.git` is a file holding `gitdir: <path>`.
        let text = read_small(&dot_git)?;
        dir.join(text.strip_prefix("gitdir:")?.trim())
    };
    let head = read_small(&git_dir.join("HEAD"))?;
    let name = head.trim().strip_prefix("ref: refs/heads/")?;
    // git refuses the ASCII control characters in a ref name, but not U+009B, which is ESC [ to
    // some terminals; `is_control` covers both.
    (!name.contains(char::is_control)).then(|| name.to_owned())
}

#[test]
fn a_crafted_head_neither_reaches_the_terminal_nor_holds_the_reader() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    use std::{fs, process::Command, sync::mpsc, thread, time::Duration};
    let dir = std::env::temp_dir().join(format!("git-head-{:x}", RandomState::new().hash_one(0)));
    fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let head = dir.join(".git/HEAD");
    fs::create_dir(dir.join(".git")).unwrap();
    fs::write(&head, "ref: refs/heads/main\n").unwrap();
    assert_eq!(git_branch(&dir).as_deref(), Some("main"));
    for name in ["\x1b[2Jmain", "\u{9b}2Jmain"] {
        fs::write(&head, format!("ref: refs/heads/{name}\n")).unwrap();
        assert_eq!(git_branch(&dir), None, "a control character reaches the terminal");
    }
    fs::remove_file(&head).unwrap();
    assert!(Command::new("mkfifo").arg(&head).status().unwrap().success());
    let (tx, rx) = mpsc::channel();
    let repo = dir.clone();
    thread::spawn(move || tx.send(git_branch(&repo)));
    let answer = rx.recv_timeout(Duration::from_secs(5));
    fs::remove_dir_all(&dir).unwrap();
    assert_eq!(answer, Ok(None), "the read waits for a writer");
}
```

## A program that hosts a terminal gives its child default signals: an ignored SIGINT is inherited through exec

**Applies:** rust · **Caught by:** a pty test that starts the program through `sh -c 'trap "" INT HUP; exec "$@"'` and presses Ctrl+c · **Recorded cases:** 1

`exec` resets caught signals to their default, but an ignored one stays ignored. A non-interactive shell starts
what it runs with `&` with SIGINT and SIGQUIT ignored, `nohup` does it with SIGHUP, and a bash that finds a signal
ignored at its start cannot even `trap` it. `std::process::Command` resets SIGPIPE and the signal mask, nothing
else. So a program that opens a pty for a child (a multiplexer, a build runner, a test harness) sets the terminal
signals to `SIG_DFL` in its `pre_exec`, as a terminal emulator does; without it Ctrl+c in the pane does nothing, and
only for the users who started the program in an unusual way.

```rust
use std::os::unix::process::CommandExt;
use std::process::Command;

pub fn with_default_signals(command: &mut Command) -> &mut Command {
    // SAFETY: signal(2) is async-signal-safe, and nothing else runs between fork and exec.
    unsafe {
        command.pre_exec(|| {
            for signal in [libc::SIGHUP, libc::SIGINT, libc::SIGQUIT, libc::SIGTERM, libc::SIGTSTP] {
                libc::signal(signal, libc::SIG_DFL);
            }
            Ok(())
        })
    }
}
```

## A signal's default action skips every `Drop`: catch SIGHUP and SIGTERM and leave through the normal exit

**Applies:** rust · **Caught by:** a pty test that hangs up the terminal and counts what is left in `/tmp` · **Recorded cases:** 3

SIGHUP (the terminal window closed) and SIGTERM (a logout, `systemctl stop`, `kill`) end a
process by their default action: no unwinding, no `Drop`, no flush. Every cleanup you put in
a destructor (`tempfile::TempDir` fields, a lock file, a state file written on exit, a
`BufWriter`) is skipped. A program that owns such state subscribes to both signals and turns
each into the same quit path a key takes. A value held in a `static` (a `OnceLock` pool of
helpers) is never dropped at all, not even on that normal exit: what it owns is cleaned up by
hand on the quit path, and the pool refuses new work after it. What runs on that path must survive a dead
terminal: after a hangup, stderr is the terminal that went away, so a write to it fails. SIGKILL still leaks; keep temp state somewhere a later sweep or
the system cleans.

```rust
use tokio::signal::unix::{SignalKind, signal};

/// Runs until a quit key, a hangup or SIGTERM, and returns in every case, so
/// the caller's state is dropped and its cleanups run.
async fn run_until_quit(mut keys: tokio::sync::mpsc::Receiver<char>) -> std::io::Result<()> {
    let mut hangup = signal(SignalKind::hangup())?;
    let mut terminate = signal(SignalKind::terminate())?;
    loop {
        tokio::select! {
            _ = hangup.recv() => return Ok(()),
            _ = terminate.recv() => return Ok(()),
            key = keys.recv() => match key {
                Some('q') | None => return Ok(()),
                Some(_) => {}
            },
        }
    }
}
```

## A call that visits every mount hangs on one dead mount: find the file's own mount in the mount table as text

**Applies:** general · **Recorded cases:** 2

A stat of a mount point whose server is gone (an sshfs whose host went away, a FUSE filesystem
that stopped answering) waits for good, with no time limit. A library call that "finds all X"
by visiting every mount point inherits that: one dead mount anywhere on the machine stops it,
far from the file the user acted on. Before calling a library on a user action, read what it
touches. The XDG trash is the common case: the spec gives a file two places, the home trash and
`.Trash/$uid` or `.Trash-$uid` on the file's own mount, but the `trash` crate's
`os_limited::trash_folders()` and `os_limited::list()` check every mount (its `delete()` and
`restore_all()` touch only the file's own). Find the file's mount from `/proc/self/mounts` read
as text, the longest mount point its canonical path starts with (decode the `\040` octal
escapes): reading that file asks no filesystem anything. A file on the dead mount itself still
waits; that limit is the user's own mount. Test it with a FUSE server that answers INIT and
nothing else, one fresh mount per timed call, aborted at the limit.

```rust
use std::ffi::OsString;
use std::os::unix::ffi::OsStringExt;
use std::path::{Path, PathBuf};

/// The XDG trash places of `path`: the home trash and the two on the file's own mount.
pub fn trash_places(path: &Path, home_trash: PathBuf) -> Vec<PathBuf> {
    let mut out = vec![home_trash];
    if let Some(top) = mount_of(path) {
        // SAFETY: getuid has no preconditions and cannot fail
        let uid = unsafe { libc::getuid() };
        out.push(top.join(".Trash").join(uid.to_string()));
        out.push(top.join(format!(".Trash-{uid}")));
    }
    out
}

/// The mount point holding `path`, from the mount table as text: no mount point is stat-ed.
pub fn mount_of(path: &Path) -> Option<PathBuf> {
    let canonical = path.canonicalize().ok()?;
    let table = std::fs::read_to_string("/proc/self/mounts").ok()?;
    table
        .lines()
        .filter_map(|line| line.split(' ').nth(1))
        .map(unescape)
        .filter(|m| canonical.starts_with(m))
        .max_by_key(|m| m.as_os_str().len())
}

/// `\040` (space), `\011`, `\012`, `\134` back into bytes.
fn unescape(field: &str) -> PathBuf {
    let raw = field.as_bytes();
    let mut out = Vec::with_capacity(raw.len());
    let mut i = 0;
    while i < raw.len() {
        let octal = raw.get(i + 1..i + 4).filter(|d| d.iter().all(|c| (b'0'..=b'7').contains(c)));
        match (raw[i], octal) {
            (b'\\', Some(d)) => {
                out.push((d[0] - b'0') * 64 + (d[1] - b'0') * 8 + (d[2] - b'0'));
                i += 4;
            }
            (b, _) => {
                out.push(b);
                i += 1;
            }
        }
    }
    PathBuf::from(OsString::from_vec(out))
}

#[test]
fn the_root_mount_holds_the_temp_dir() {
    let top = mount_of(&std::env::temp_dir()).unwrap();
    assert!(std::env::temp_dir().canonicalize().unwrap().starts_with(top));
    assert_eq!(unescape(r"/mnt/my\040disk"), PathBuf::from("/mnt/my disk"));
    assert_eq!(trash_places(Path::new("/"), PathBuf::from("/h/Trash")).len(), 3);
}
```

## A buffer one thread allocates and another frees stays in the first thread's arena: recycle buffers through a spare list

**Applies:** general · **Caught by:** a bench that records each run's peak RSS · **Recorded cases:** 2

glibc's malloc gives each thread an arena of its own, and a freed block goes back to the
arena it came from. Per mallopt(3), the mmap threshold also rises to the size of each large
block freed (up to 32 MiB on 64-bit), so after the first one, multi-MiB buffers come from
the arenas and are kept there for reuse instead of being returned to the system. A pipeline
whose workers each allocate a fresh large buffer per item, which the consumer frees on its
own thread, then holds freed buffers in every worker's arena on top of the items in flight.
The peak grows with the number of workers, not with the budget the code counts. A smaller
queue bounds only the live items. Instead, recycle: the consumer hands each buffer back to a
spare list, a worker takes one from it before allocating, and the spare list counts its
capacity within the same budget, so one huge buffer is freed rather than kept. Cap the
workers at the count past which the work gets no faster. `MALLOC_ARENA_MAX=1` shows the
cause in a measurement, but a program cannot set it for its users, and `mallopt` needs
`unsafe`.

```rust
use std::sync::{Mutex, MutexGuard, PoisonError};

/// The buffers the consumer handed back, and their capacity in all.
#[derive(Default)]
struct Kept {
    buffers: Vec<Vec<u8>>,
    bytes: usize,
}

/// Buffers for the next items the workers decode. Their capacity stays
/// within `budget`, so a huge buffer one item needed is freed, not kept.
pub struct Spares {
    kept: Mutex<Kept>,
    budget: usize,
}

impl Spares {
    /// An empty spare list that keeps at most `budget` bytes of capacity.
    #[must_use]
    pub fn new(budget: usize) -> Self {
        Self { kept: Mutex::default(), budget }
    }

    fn lock(&self) -> MutexGuard<'_, Kept> {
        self.kept.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// A buffer to decode into: a spare one, or a new one.
    #[must_use]
    pub fn take(&self) -> Vec<u8> {
        let mut kept = self.lock();
        let buffer = kept.buffers.pop().unwrap_or_default();
        kept.bytes = kept.bytes.saturating_sub(buffer.capacity());
        buffer
    }

    /// Hands a used buffer back. One that would take the spares past the
    /// budget is freed, outside the lock.
    pub fn give(&self, mut buffer: Vec<u8>) {
        buffer.clear();
        let unkept = {
            let mut kept = self.lock();
            let bytes = kept.bytes.saturating_add(buffer.capacity());
            if bytes <= self.budget {
                kept.bytes = bytes;
                kept.buffers.push(buffer);
                None
            } else {
                Some(buffer)
            }
        };
        drop(unkept);
    }
}

#[cfg(test)]
mod tests {
    use super::Spares;

    #[test]
    fn a_buffer_past_the_budget_is_freed_and_the_next_take_reuses_one_kept() {
        let spares = Spares::new(1024);
        spares.give(Vec::with_capacity(1000));
        spares.give(Vec::with_capacity(1000));
        let reused = spares.take();
        assert!(reused.capacity() >= 1000);
        assert!(reused.is_empty());
        assert_eq!(spares.take().capacity(), 0);
    }
}
```

## A sync reports a write error only to a descriptor opened before it: open the target when the job starts

**Applies:** general · **Caught by:** none; a device that loses writes after `close` needs root to fake (dm-flakey) · **Recorded cases:** 1

Linux keeps a file system's writeback errors as an error sequence (`errseq_t`): `fsync`,
`fdatasync` and `syncfs` report an error only to a file descriptor that sampled the sequence
before the error happened, and an fd opened after it sees a clean file system. A copy that closes
its files and opens the target folder for one `syncfs` at the end cannot see a write the device
lost while the copy ran: the pages were written back after `close`, the error went into the
sequence, and the new fd started past it. Open one fd per target file system (keyed by `st_dev`)
when the job starts, sync those at the end, and keep an error a sync reported to answer every
later sync of the same job with it.

```rust
// BAD: the fd samples the error sequence after the lost writes
fn end_sync(target_dir: &std::path::Path) -> std::io::Result<()> {
    let dir = std::fs::File::open(target_dir)?; // opened only now
    syncfs(&dir)
}
```

## A worker that undoes a failed step must leave the undo to the thread that collects the result

**Applies:** general · **Caught by:** a test that failed once in about 1600 under a release gate · **Recorded cases:** 1

When a caller hands the tail of a step to a pool (a slow `close`) and goes on, the step's result
belongs to whoever collects it. A worker that also cleans up on failure (removes the partial copy)
races the caller, which may still read what the worker removes: the caller's `stat` of the new
file fails with "not found", and the one failure is reported twice under two causes. The worker
records the failure; the collecting thread, after every task is back, removes and reports. A test
proves the order by waiting on the pool's own condition variable until every task is back and
asserting the failed file is still there.

```rust
// BAD: the pool thread removes what the caller is about to stat
pool.send(Box::new(move || {
    if let Err(e) = close_checked(file) {
        std::fs::remove_file(&dst).ok(); // the caller's made_entry(&dst) may come after this
        failed.lock().unwrap().push((dst, e));
    }
}));
```

## A SAFETY note never relies on `align_offset`: it may return `usize::MAX`; compute an alignment offset from the address

**Applies:** rust · **Caught by:** none (`undocumented_unsafe_blocks` checks that a note exists, not that it holds) · **Recorded cases:** 1

A C API that wants an aligned buffer (a renderer's 64-byte rows, a SIMD decoder) is often fed
from a `Vec<u8>` one alignment longer than needed, with the start moved to the first boundary:
`buf.as_mut_ptr().add(buf.as_ptr().align_offset(64))`. The SAFETY note then says "the offset is
under 64, so the region fits". std does not promise that: `align_offset` "is permitted to always
return `usize::MAX`", and "only your algorithm's performance can depend on getting a usable
offset here, not its correctness". At run time it returns a real offset for a byte pointer, so
no test sees the gap, and the note reads right to anyone who does not open the method's docs.
When the offset is a safety condition, compute it from the address, where it is bounded by
arithmetic: `(64 - ptr.addr() % 64) % 64`. Read every SAFETY note against the docs of each std
method it leans on, not only against the C library's header.

```rust
/// The offset of the first 64-byte boundary in `buf`, always under 64.
fn aligned_start(buf: &[u8]) -> usize {
    (64 - buf.as_ptr().addr() % 64) % 64
}

#[test]
fn the_start_is_aligned_and_inside_the_slack() {
    let buf = vec![0u8; 4096 + 64];
    let off = aligned_start(&buf);
    assert!(off < 64);
    assert_eq!((buf.as_ptr().addr() + off) % 64, 0);
}
```

## Hand a syscall to a helper thread only when its measured cost beats the handover

**Applies:** general · **Caught by:** a bench per filesystem that times the in-place call and the handover, and an A/B of the switch on the box where the gain was seen · **Recorded cases:** 2

Moving a per-item call (a close, a chmod, an fsync) off the hot thread to a pool pays only
when the call costs more than handing it over (a queue push, a wake, the item's move): on
a fast filesystem a close is well under a microsecond and the handover alone costs about
as much. Neither side can be guessed from the filesystem's type, and a threshold picked
by feel lands where no local call reaches it. Time both sides where it matters (in
process, many items, medians), then switch per job by what the calls take there: time
the in-place calls in windows, and go to the pool when most of a window was slow, so one
call the scheduler paused does not decide it. Keep a one-call trigger for calls that are
plainly slow (a millisecond on a USB stick). A handover that pays still costs a wake and a
write per item until the far side batches: let the helper drain what is queued and write
once per short window.

## A library that rewrites a user's file writes a copy: read it back, then rename it into place

**Applies:** general · **Recorded cases:** 1

A tag, metadata or archive library that rewrites a file can lose data and still return Ok.
Never hand it the user's file. Copy the file beside itself (same file system, `create_new`
so nothing existing is written through), let the library write the copy, and read the copy
back against a snapshot taken before: the stream's length and layout, every key with its
count, the value written. Only then `rename` it over the original and sync the directory.
Run the library call on a thread of its own when it can panic: `join` turns the panic into
an error, while the main thread's panic hook (a TUI's terminal restore) never sees it.

## Ask a folder about its own filesystem, never its parent's: a mount point's parent is another filesystem

**Applies:** general · **Recorded cases:** 1

A check that picks a code path by where data lives (`statfs` for the filesystem type, a
timed lookup for a slow mount, `st_dev` for the device) must ask the entry it will read. For
a file, its folder is the same filesystem; for a folder, the folder itself, since the folder
the user copies is often the mount point, and its parent is the local disk the mount sits
on. Asking "the entry's parent" for every kind gives the local answer for exactly the
common case of copying a whole share.

```rust
use std::path::Path;

/// The path whose filesystem tells where an entry's data lives: a folder
/// itself (it may be a mount point), anything else its parent folder.
fn probe_of(path: &Path, is_dir: bool) -> &Path {
    if is_dir { path } else { path.parent().unwrap_or(path) }
}

fn main() {
    let share = Path::new("/mnt/share");
    assert_eq!(probe_of(share, true), share);
    assert_eq!(probe_of(&share.join("a.txt"), false), share);
}
```

## A rollback reports each step it could not undo: `let _` on the way back says all is as before when it is not

**Applies:** general · **Caught by:** an audit; a test that blocks the way back with a non-empty folder at the old name · **Recorded cases:** 1

A write that renames old files aside, renames new ones in, and puts the old ones back on a
failure has two kinds of error: the one that started the rollback, and each undo step that
failed. Drop the second kind (`let _ = fs::rename(aside, original)`) and the message names
only the first, while a file sits under its aside name and the user is told nothing moved.
Each undo step returns a line naming the file and where it was left; the error the caller
reports gains them. Only what a later run sweeps by itself (a temp file, an empty folder) may
stay silent, and the reason belongs in the code. A test makes the undo fail the same way for
every user: a non-empty folder at the old name refuses the rename even for root, which a
permission bit does not.

```rust
use std::fs;
use std::path::PathBuf;

/// Puts each `(original, aside)` back; a line per file left under its aside name.
fn put_back(asides: &[(PathBuf, PathBuf)]) -> Vec<String> {
    asides
        .iter()
        .filter_map(|(original, aside)| {
            fs::rename(aside, original).err().map(|e| {
                format!(
                    "{} could not get its name back and is kept as {} ({e})",
                    original.display(),
                    aside.display()
                )
            })
        })
        .collect()
}

/// The failure that started the rollback, plus every step the rollback could not undo.
fn with_stuck(problem: String, stuck: &[String]) -> String {
    if stuck.is_empty() {
        problem
    } else {
        format!("{problem}; the rollback could not finish: {}", stuck.join("; "))
    }
}

#[test]
fn a_blocked_way_back_is_named() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("rollback-{:x}", RandomState::new().hash_one(0)));
    fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    fs::create_dir_all(dir.join("track.flac/inside")).unwrap(); // blocks the old name
    let aside = dir.join(".track.flac.aside");
    fs::write(&aside, b"old").unwrap();
    let stuck = put_back(&[(dir.join("track.flac"), aside.clone())]);
    let message = with_stuck("the new copy failed".to_string(), &stuck);
    assert!(message.contains("the rollback could not finish"), "{message}");
    assert!(message.contains(".track.flac.aside"), "{message}");
    assert!(aside.exists(), "the old file is where the message says");
    fs::remove_dir_all(&dir).unwrap();
}
```

## An undo reverses every record its action wrote: a file taken back out of the trash takes its info file with it

**Applies:** general · **Caught by:** a count on a real trash after the undo (info files against files) · **Recorded cases:** 1

An action that moves a file often writes a second thing beside the move: a trash's info
file, an index row, a journal line, a lock. The undo that renames the file back is the
part anyone checks, and the record stays: a file manager lists the file as restorable when
it is not there, and the name stays taken, so the next file trashed under it gets a
number. List every write the action makes; the undo reverses each one, in one helper that
every undo path calls. A test fixture that builds the "done" state by hand must build the
records too. One that writes only the moved file cannot see a record left behind.

```rust
use std::fs::{self, File};
use std::io::{self, ErrorKind, Write};
use std::os::unix::ffi::OsStrExt;
use std::path::{Path, PathBuf};

/// Puts `file` into `trash` (the freedesktop layout): the info file, then the rename. A name
/// taken there gets a number. The layout's `DeletionDate=` line (local time) is left out here.
pub fn put(trash: &Path, file: &Path) -> io::Result<PathBuf> {
    let name = file.file_name().ok_or(ErrorKind::InvalidInput)?;
    let from = percent_encoded(&std::path::absolute(file)?);
    for n in 1..1000 {
        let mut free = name.to_os_string();
        if n > 1 {
            free.push(format!(".{n}"));
        }
        let target = trash.join("files").join(&free);
        if target.symlink_metadata().is_ok() {
            continue; // there without an info file: the rename would replace it
        }
        free.push(".trashinfo");
        let info = trash.join("info").join(free);
        // `create_new` fails on a name that is taken, so two programs never share one.
        let mut record = match File::create_new(&info) {
            Err(error) if error.kind() == ErrorKind::AlreadyExists => continue,
            other => other?,
        };
        let moved = write!(record, "[Trash Info]\nPath={from}\n")
            .and_then(|()| fs::rename(file, &target));
        if let Err(error) = moved {
            fs::remove_file(&info)?;
            return Err(error);
        }
        return Ok(target);
    }
    Err(io::Error::new(ErrorKind::AlreadyExists, "no free name in the trash"))
}

/// The path as the info file holds it: a space, a `%` or a newline becomes `%XX`.
fn percent_encoded(path: &Path) -> String {
    let plain = |b: u8| b.is_ascii_alphanumeric() || b"/-_.~".contains(&b);
    let bytes = path.as_os_str().as_bytes().iter();
    bytes.map(|&b| if plain(b) { char::from(b).to_string() } else { format!("%{b:02X}") }).collect()
}

/// Takes `trashed` back out to `to`: the rename, then the info file that named it. A `to` that is
/// taken is refused; one made between this look and the rename is still replaced.
pub fn restore(trashed: &Path, to: &Path) -> io::Result<()> {
    if to.symlink_metadata().is_ok() {
        return Err(ErrorKind::AlreadyExists.into());
    }
    fs::rename(trashed, to)?;
    let (Some(files), Some(name)) = (trashed.parent(), trashed.file_name()) else {
        return Ok(());
    };
    let mut info_name = name.to_os_string();
    info_name.push(".trashinfo");
    match fs::remove_file(files.with_file_name("info").join(info_name)) {
        Err(error) if error.kind() == ErrorKind::NotFound => Ok(()),
        other => other,
    }
}

#[test]
fn a_restore_leaves_no_entry_behind() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("trash-undo-{:x}", RandomState::new().hash_one(0)));
    fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    for folder in ["a", "b", "trash/files", "trash/info"] {
        fs::create_dir_all(dir.join(folder)).unwrap();
    }
    let trash = dir.join("trash");
    let (one, two) = (dir.join("a/my notes"), dir.join("b/my notes"));
    fs::write(&one, b"one").unwrap();
    fs::write(&two, b"two").unwrap();
    let first = put(&trash, &one).unwrap();
    let second = put(&trash, &two).unwrap();
    assert_eq!(fs::read(&first).unwrap(), b"one", "the second of one name replaced the first");
    let info = fs::read_to_string(trash.join("info/my notes.trashinfo")).unwrap();
    assert!(info.ends_with("/a/my%20notes\n"), "{info}");
    restore(&first, &one).unwrap();
    assert!(restore(&second, &one).is_err(), "it would replace the first");
    restore(&second, &two).unwrap();
    assert_eq!(fs::read(&one).unwrap(), b"one");
    assert_eq!(fs::read(&two).unwrap(), b"two");
    assert_eq!(fs::read_dir(trash.join("info")).unwrap().count(), 0);
    fs::remove_dir_all(&dir).unwrap();
}
```

## A path used as a key gets one spelling where it enters: real when it exists, else absolute

**Applies:** general · **Caught by:** an entry missing from a run started elsewhere; a check on a library reached through a link · **Recorded cases:** 1

A folder has many spellings: relative to the current directory, through a link, with `..`
in it. A path kept as a key (a queue entry, a map key, a row in a report) and compared as
text sees each spelling as another folder. The entry made from one directory is gone from
another, and one folder reached two ways gets two entries. Resolve the path once, where it
enters the program (the config's load, the arguments' parse): `fs::canonicalize` when it
exists, `std::path::absolute` when it does not yet. Compare and store only that form.
Every key built from it then agrees, and no later code path has to remember the rule.

```rust
use std::io::{self, ErrorKind};
use std::path::{Path, PathBuf};

/// The one spelling of a path kept as a key: its real path when it exists, else
/// absolute (a folder not made yet has no link to resolve).
pub fn key_path(path: &Path) -> io::Result<PathBuf> {
    match std::fs::canonicalize(path) {
        Err(error) if error.kind() == ErrorKind::NotFound => std::path::absolute(path),
        other => other,
    }
}

#[cfg(unix)]
#[test]
fn a_link_and_its_target_are_one_key() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("key-path-{:x}", RandomState::new().hash_one(0)));
    std::fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    std::fs::create_dir_all(dir.join("share/music")).unwrap();
    std::os::unix::fs::symlink(dir.join("share"), dir.join("nas")).unwrap();
    let through_link = key_path(&dir.join("nas/music")).unwrap();
    assert_eq!(through_link, key_path(&dir.join("share/music")).unwrap());
    assert!(key_path(Path::new("not-made-yet")).unwrap().is_absolute());
    std::fs::remove_dir_all(&dir).unwrap();
}
```

## An exit status says the request was taken, not that it happened: read the effect back, and give the fake a way to refuse

**Applies:** general · **Recorded cases:** 2

A command that asks another service to change something (`pactl
set-default-sink`, `systemctl start`, `ip link set up`, a D-Bus setter)
often exits 0 once the service has *accepted* the request, while the
service may still decide not to apply it. Code that records the asked-for
value as the new state then disagrees with the system; if it plans the next
step from that record, it can repeat the same refused request forever, and
nothing is logged because nothing failed. After the command, read the state
back from the service and decide on what is there: the asked-for value
means done, anything else is a refusal to handle (log it, try the next
candidate, bound the tries). A test fake that obeys every request cannot
catch this; give it a switch that accepts the request and leaves the state
as it was. Read the state where the user's side reads it, and make sure a
fallback cannot produce the asked-for value too: a query that answers with
the first entry of a list when nothing is set proves nothing when that entry
is yours.

```rust
// BAD: exit 0 is taken as the switch; the next press plans from a value the
// system never took.
if run("pactl", &["set-default-sink", &target])?.success() {
    self.current = Some(target);
}
```

```rust
/// What to do after a set that exited 0, decided on the state read back
/// after it, never on the request.
#[derive(Debug, PartialEq, Eq)]
pub enum Next {
    /// The read shows the asked-for value: done.
    Done,
    /// The service kept something else: ask for this candidate instead.
    Try(String),
    /// Each candidate was asked once and refused.
    GiveUp,
}

/// `asked` was set, `now` is what a fresh read shows, `tried` counts the sets
/// this attempt made.
pub fn after_set(asked: &str, now: &str, list: &[String], tried: usize) -> Next {
    if now == asked {
        return Next::Done;
    }
    if list.is_empty() || tried >= list.len() {
        return Next::GiveUp;
    }
    let at = list
        .iter()
        .position(|s| s == asked)
        .map_or(0, |i| (i + 1) % list.len());
    Next::Try(list[at].clone())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_refused_set_moves_on_and_an_accepted_one_ends() {
        let l: Vec<String> = ["a", "b", "c"].iter().map(|s| (*s).to_string()).collect();
        assert_eq!(after_set("b", "b", &l, 1), Next::Done);
        assert_eq!(after_set("b", "a", &l, 1), Next::Try("c".into()));
        assert_eq!(after_set("c", "a", &l, 3), Next::GiveUp);
    }
}
```

## A count released by flush windows moves in steps where the flush waits for nothing: on FUSE count at write

**Applies:** general · **Recorded cases:** 1

A copy that sends its writes to the device in windows (`sync_file_range` to start a window,
then a wait on the one before) and counts a window's bytes only once the device took them
makes its progress bar move at a USB stick's pace instead of the page cache's. On a FUSE
target (sshfs, rclone, ntfs-3g) there is nothing to wait for: the filesystem keeps no dirty
pages, each `write` goes to the daemon before it returns, so every wait returns at once. A
window that grows while its waits stay short then reaches its maximum and holds the count
back a whole window, released in one step: the bar jumps, and a speed graph drawn from the
count's steps reads on / off while the network runs steady. Decide the windows by the
target's filesystem type, read from the mount table (so no call reaches a maybe hung
daemon), and count at write on FUSE.

```rust
/// Whether flush windows can confirm anything on a filesystem of this type
/// (`/proc/self/mountinfo`'s type field): FUSE hands each write to its
/// daemon at once and keeps no dirty pages to wait for.
pub fn windows_confirm(fstype: &str) -> bool {
    !(fstype == "fuse" || fstype == "fuseblk" || fstype.starts_with("fuse."))
}

#[test]
fn fuse_types_take_no_windows() {
    assert!(!windows_confirm("fuse.sshfs") && !windows_confirm("fuseblk"));
    assert!(windows_confirm("nfs4") && windows_confirm("ext4"));
}
```

Measure it before blaming the network: sample the job's count and the interface's sent
bytes (`/proc/net/dev`) at the graph's own interval during one real copy, windows on and off.

## walkdir enters a link it is started on and still calls it a link: take the root's kind from `fs::metadata`

**Applies:** rust · **Recorded cases:** 1

`WalkDir::new(root)` with `follow_links(false)` does not follow the links it meets, but it
always follows the root: a root that is a link to a folder is walked. Its own entry (depth
0) still answers `file_type().is_symlink()`, not `is_dir()`. Code that does something per
folder (keeps its total, counts it, prunes it) by asking each entry `is_dir()` therefore
does it for every folder of the walk except the one the walk was asked for. Treat depth 0
apart: its kind is `fs::metadata(root)` (which follows), every deeper entry's is its own
`file_type()`. Test the walk started on a link, with a plain subfolder under the target, and
assert the root's own result.

## A file with two names gives its disk blocks to the name the walk meets first: a test asserts once, never where

**Applies:** general · **Recorded cases:** 1

A walk that counts disk usage as `du` does counts an inode with several names once, at
the first name it meets. Which name is first is the directory's own order (`readdir`: hash
order on ext4, creation order on tmpfs, neither sorted), and it differs between filesystems
and between two runs of a test that makes its files in a temp folder. So per-folder disk
totals are not a pure function of the tree: the blocks sit in one of the folders holding a
name, and their common parent has them once either way. A test may assert the parent's
total and that the two folders' totals sum to one copy; asserting which folder got them
passes on the author's disk and fails on the build host's. The same holds for what the user
sees: say "counted once" in the docs, never "counted in the first folder".

## A store of many small long-lived allocations costs twice its bytes in a busy heap: measure it alone, keep it in a few buffers

**Applies:** general · **Caught by:** a bench that reads RSS a kept item, and a test that fills the store alone · **Recorded cases:** 1

A map with one heap allocation a key (`BTreeMap<PathBuf, T>`, `HashMap<String, T>`) costs
its own bytes plus the allocator's header and rounding for every key. Filled while other
code allocates and frees around it (a directory walk's listings, a parser's buffers), it
costs that again: each small long-lived block ends up between freed temporaries, and a
freed chunk with a live neighbour on both sides is of no use to a bigger request and is
never returned to the system. So RSS a kept item, measured in the running program, can be
near twice what the store costs alone. Measure both before changing anything: the store
alone in a test (fill it with made-up keys of real shape, read RSS before and after), and
the program. Then keep the store in a few growing buffers: the items in one `Vec`, their
names in one byte buffer, a parent's children as indices, a lookup table of indices. A few
big allocations have no holes between them, and a common prefix (a path's folders) is
stored once.

```rust
/// One allocation for every node, one for every name.
#[derive(Default)]
pub struct Tree {
    nodes: Vec<Node>,
    names: Vec<u8>,
}

struct Node {
    parent: u32,
    name_at: usize,
    name_len: usize,
    bytes: u64,
}

impl Tree {
    /// A folder `name` in `parent`; its number.
    pub fn add(&mut self, parent: u32, name: &[u8], bytes: u64) -> Option<u32> {
        let id = u32::try_from(self.nodes.len()).ok()?;
        let name_at = self.names.len();
        self.names.extend_from_slice(name);
        self.nodes.push(Node { parent, name_at, name_len: name.len(), bytes });
        Some(id)
    }

    pub fn name(&self, id: u32) -> Option<&[u8]> {
        let node = self.nodes.get(usize::try_from(id).ok()?)?;
        self.names.get(node.name_at..node.name_at.checked_add(node.name_len)?)
    }

    pub fn bytes_above(&self, id: u32) -> Option<u64> {
        let node = self.nodes.get(usize::try_from(id).ok()?)?;
        self.nodes.get(usize::try_from(node.parent).ok()?).map(|p| p.bytes)
    }
}
```

## Not seen is not gone: a cache kept on disk drops an entry for its age or a cap, never because a listing did not show it

**Applies:** general · **Caught by:** none (a test written for a mount the walk leaves out) · **Recorded cases:** 1

A cache that outlives the process (sizes, thumbnails, an index of a tree) meets a file
system that changes shape while the program is not looking, and an absent entry has
several causes that look the same from inside: the folder was deleted, the share is not
mounted (the mount point lists as an empty folder), the walk was told to stay on one
filesystem and did not go in, a link was not followed, a permission was taken away. Only
the first means the cached value is worthless, and it is the cheapest to be wrong about:
a stale entry for a folder that is gone is never shown, because nothing asks for it.
Evicting on "the walk did not find it" or "the listing lost the name" throws away the
entries that were the most expensive to make, the ones on the slow, sometimes-absent
storage. So a save into such a cache adds and replaces, and entries leave by a rule that
does not read the file system: a byte cap with the oldest first, or an age. If a stale
value can come back under a reused name, mark every value from an earlier run as
unverified on screen.

## A walk that stats by whole path asks a network mount twice: stat an entry through its open folder

**Applies:** rust · **Caught by:** a FUSE rig that counts requests by kind · **Recorded cases:** 1

`lstat("/a/b/c/file")` makes the kernel look every name of the path up again unless it still
has them cached, and on a FUSE or network mount with short or no caching each look-up is a
round trip. A walk that lists a folder and then stats its entries by whole path (walkdir does)
pays that for every entry. Open the folder once and stat each entry relative to it
(`fstatat` with the folder's descriptor, `AT_SYMLINK_NOFOLLOW`): one request an entry. On a
local disk the difference hides in the name cache, so only a count of requests on a slow mount
shows it; measure there before calling a walk "as fast as it gets".

## walkdir's `skip_current_dir` after a folder's own entry skips that folder: to leave the folder being read, skip by depth

**Applies:** rust · **Recorded cases:** 1

`WalkDir`'s iterator opens a folder as it yields the folder's own entry, so right after that
entry the deepest open folder is the one just yielded, not the one being read.
`skip_current_dir()` there skips the new subfolder whole, which is right for pruning it
(a cache folder counted apart) and wrong for "stop reading the folder this file is in":
called after a file it leaves that file's folder, called after a folder it leaves the
folder itself. Code that wants to leave a named folder counts how many open folders sit at
or below it (the current entry's depth minus the named folder's, one more when the current
entry is a folder) and calls `skip_current_dir()` that many times. Test both: a request
that arrives just after a file, and one that arrives just after a subfolder's entry.

## glibc raises its mmap threshold at the first big block freed: a long-lived process that frees big tables holds it with `mallopt`

**Applies:** general · **Caught by:** a bench that reads RSS after the work, with each suspect taken out alone through glibc's environment variables · **Recorded cases:** 1

glibc's malloc serves a block of 128 KiB or more with an `mmap` of its own and gives it back
with `munmap`. Per mallopt(3) that limit is dynamic: each time such a block is freed it rises
to the block's size (up to 32 MiB on 64-bit), and the trim threshold to twice that. One table
that grew by doubling and was freed is enough. Every later buffer up to its size is then cut
from the heap, and a heap shrinks only from its top: what the program keeps for good (a
cache, a store of results) sits above the holes freed buffers left, and those pages stay in
the process's RSS. A long-lived process that does a burst of work and keeps a small result
then looks as if the result were several times its size, on one thread too. Setting
`M_MMAP_THRESHOLD` at all, even to the value it starts with, turns the adjustment off: do it
first in `main`, before a thread exists. The cost is an `mmap` and a `munmap` for every big
block, so time the paths that make a big buffer per item before and after. Look for this
with `MALLOC_MMAP_THRESHOLD_=131072` and `MALLOC_ARENA_MAX=1` in the environment before
writing code: each takes one cause out without a rebuild. A test of the call runs in a
process of its own (an integration test) and reads `mallinfo2().hblks`, with its buffers
through `std::hint::black_box` so an optimized build still allocates them.

```rust
/// Holds glibc's malloc to its first rule for big blocks: 128 KiB and up
/// come from `mmap` and go back to the kernel when freed. Left alone, the
/// limit rises to the size of each such block that is freed.
pub fn hold_mmap_threshold() {
    #[cfg(target_env = "gnu")]
    // SAFETY: sets one number of the allocator, before any thread exists;
    // no pointer is passed.
    unsafe {
        libc::mallopt(libc::M_MMAP_THRESHOLD, 128 * 1024);
    }
}
```

## A C library's "every format" registers the guessers too: a format without a signature only where the name or the magic says so

**Applies:** general · **Recorded cases:** 1

Archive libraries pick a reader by bids: each format looks at the first bytes and says how sure it is.
A format with magic bytes (zip, 7z, tar's `ustar`) bids only on them; a format whose signature is
optional bids on how the bytes look, and wins whenever nothing stronger does. libarchive's
`archive_read_support_format_all` registers mtree, a plain-text list of file names whose `#mtree`
header is optional, so a text file of one bare word a line is read as a one-member archive. A program
that asks "is this an archive?" by opening it with every format then shows ordinary text as an archive.
Register the formats one by one (copy the list from the library's own source for the version you
link), and register the guessers only when the file's name or its first bytes say so; test "not an
archive" with the shortest real files (one word on one line), not a sentence, which these guessers
refuse anyway.

```rust
use std::io::Read;
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;

/// mtree is read only for a file named as one or starting with its header.
fn mtree_wanted(path: &Path) -> bool {
    let name = path
        .file_name()
        .map(|n| n.to_string_lossy().to_ascii_lowercase())
        .unwrap_or_default();
    if name.ends_with(".mtree") || name.contains(".mtree.") {
        return true;
    }
    let mut head = [0u8; 6];
    let mut open = std::fs::OpenOptions::new();
    // O_NONBLOCK: a plain open of a FIFO in the folder would wait for a writer.
    open.read(true)
        .custom_flags(libc::O_NONBLOCK)
        .open(path)
        .and_then(|mut f| f.read_exact(&mut head))
        .is_ok()
        && &head == b"#mtree"
}

#[test]
fn a_bare_word_file_is_not_mtree() {
    use std::hash::{BuildHasher, RandomState};
    use std::os::unix::fs::DirBuilderExt;
    let dir = std::env::temp_dir().join(format!("mtree-{:x}", RandomState::new().hash_one(0)));
    std::fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let plain = dir.join("hostname");
    std::fs::write(&plain, "myhost\n").unwrap();
    let signed = dir.join("list");
    std::fs::write(&signed, "#mtree\n./a type=file\n").unwrap();
    assert!(!mtree_wanted(&plain));
    assert!(mtree_wanted(&signed));
    assert!(mtree_wanted(Path::new("set.mtree")));
    let fifo = dir.join("fifo");
    assert!(std::process::Command::new("mkfifo").arg(&fifo).status().unwrap().success());
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || tx.send(mtree_wanted(&fifo)));
    let answer = rx.recv_timeout(std::time::Duration::from_secs(5));
    std::fs::remove_dir_all(&dir).unwrap();
    assert_eq!(answer, Ok(false), "the open waits for a writer");
}
```

## A FIFO's write-open waits for a reader: a reader with a deadline holds its end for the writer's whole life

**Applies:** general · **Recorded cases:** 1

A named pipe (FIFO) is a cheap side channel to a child process: the parent makes it, the child's hook
writes a line into it on request, the parent reads. Opening a FIFO to write blocks until some process
has it open to read (POSIX `open(2)`; the kernel wait is `wait_for_partner`). A parent that opens its
read end per request, waits a bounded time for the answer and then closes it has a race nothing
catches in a quiet test: a child busy past the deadline answers later, its open finds no reader, and
it blocks there for good. If the parent then stops asking (a first-failure latch), it never opens the
read end again. Open the read end once, non-blocking and close-on-exec, before the child starts, and
hold it for the child's life; then a late writer's open returns at once, and its bytes wait in the
pipe for the next request, which drains them first. A FIFO opened read-only with `O_NONBLOCK` needs
no writer to open, and a read that returns 0 before any data means "no writer now", not end of file.

```rust
// BAD: the read end exists only while the parent waits
let fd = unsafe { libc::open(path.as_ptr(), libc::O_RDONLY | libc::O_NONBLOCK) };
send_request();
let reply = poll_read(fd, Duration::from_millis(250));
unsafe { libc::close(fd) }; // a child answering at 251 ms blocks in open(2) for good
```

```rust
use std::ffi::CString;
use std::os::fd::{FromRawFd, OwnedFd, RawFd};

/// Make the FIFO and open its read end once, before the writer starts; hold the returned fd for
/// the writer's whole life. Non-blocking: no writer is needed to open it, and reads never wait.
pub fn make_fifo(path: &str) -> std::io::Result<OwnedFd> {
    let c = CString::new(path).map_err(|_| std::io::Error::other("NUL in path"))?;
    if unsafe { libc::mkfifo(c.as_ptr(), 0o600) } != 0 {
        return Err(std::io::Error::last_os_error());
    }
    let fd = unsafe { libc::open(c.as_ptr(), libc::O_RDONLY | libc::O_NONBLOCK | libc::O_CLOEXEC) };
    if fd < 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(unsafe { OwnedFd::from_raw_fd(fd) })
}

/// Read what the pipe holds now: stops at no writer (0) or at a writer with nothing more (EAGAIN).
/// Called before each new request, it drops what a late answer left.
pub fn drain(fd: RawFd) -> Vec<u8> {
    let mut acc = Vec::new();
    let mut buf = [0u8; 1024];
    loop {
        let r = unsafe { libc::read(fd, buf.as_mut_ptr().cast(), buf.len()) };
        if r > 0 {
            acc.extend_from_slice(&buf[..r.unsigned_abs()]);
        } else if r < 0 && std::io::Error::last_os_error().kind() == std::io::ErrorKind::Interrupted {
            continue;
        } else {
            return acc;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::hash::{BuildHasher, RandomState};
    use std::os::fd::AsRawFd;
    use std::os::unix::fs::DirBuilderExt;
    use std::time::Duration;

    #[test]
    fn a_late_writer_finds_the_held_reader() {
        let dir = std::env::temp_dir().join(format!("late-{:x}", RandomState::new().hash_one(0)));
        std::fs::DirBuilder::new().mode(0o700).create(&dir).unwrap();
        let path = dir.join("line");
        let rd = make_fifo(path.to_str().unwrap()).unwrap();
        // The parent gave up long ago; the writer opens now and must not block.
        let (tx, rx) = std::sync::mpsc::channel();
        let p = path.clone();
        std::thread::spawn(move || {
            if tx.send(std::fs::write(p, b"late").is_ok()).is_err() {
                // the test gave up waiting; nothing to report to
            }
        });
        assert_eq!(rx.recv_timeout(Duration::from_secs(10)), Ok(true));
        assert_eq!(drain(rd.as_raw_fd()), b"late");
        assert!(drain(rd.as_raw_fd()).is_empty());
        drop(rd);
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
```

## systemd-run expands `${NAME}` in the command it runs: pass `--expand-environment=no`

**Applies:** general · **Caught by:** a pty test whose command carries `${HOME}`, red without the flag · **Recorded cases:** 1

`systemd-run` reads the command it is given the way a unit reads `ExecStart=`: `${NAME}` is replaced
anywhere inside an argument, and `$NAME` when it is a whole argument, from systemd-run's own
environment; a name it cannot read becomes empty, with only a warning on stderr ("Invalid
environment variable name evaluates to an empty string"). `--scope` does it too. A program that
hands text it does not control through systemd-run (a prompt, a path, a shell snippet for `sh -c`)
gets that text changed. Pass `--expand-environment=no` (in `systemd-run --help` on systemd 262),
and keep one test whose command carries `${HOME}` and checks it arrives as written.

```rust
// GOOD: a memory-capped scope whose command arrives as written
use std::process::Command;

fn scoped(cap: &str, program: &str, args: &[&str]) -> Command {
    let mut c = Command::new("systemd-run");
    c.args(["--user", "--scope", "--quiet", "--expand-environment=no", "-p"])
        .arg(format!("MemoryMax={cap}"))
        .args(["-p", "MemorySwapMax=0", "--", program])
        .args(args);
    c
}
```

## A memory scope does not hold a tmux started inside it: read the cgroup of the process you meant to cap

**Applies:** general · **Caught by:** none (the scope's `MemoryPeak` read in a real check) · **Recorded cases:** 1

A `systemd-run --scope -p MemoryMax=...` caps the processes of its cgroup, and children inherit it,
unless something moves them out. tmux 3.8a as Arch builds it (linked with libsystemd) moves each
pane's command into a `tmux-spawn-<uuid>.scope` of its own, so a tmux server started inside the
scope runs its panes outside it, uncapped. Reading `memory.max` back from the scope you started
proves only the scope. When the program doing the work may be handed to a server (tmux, a user
service, a D-Bus activated helper), read `/proc/<pid>/cgroup` of that process, and compare the
scope's `MemoryPeak` with the size the work takes.

```rust
// GOOD: check that the process doing the work is in the scope, not only the one you spawned
fn cgroup_of(pid: u32) -> std::io::Result<String> {
    let text = std::fs::read_to_string(format!("/proc/{pid}/cgroup"))?;
    Ok(text
        .lines()
        .find_map(|l| l.strip_prefix("0::"))
        .unwrap_or_default()
        .to_owned())
}

fn in_scope(pid: u32, scope: &str) -> std::io::Result<bool> {
    Ok(cgroup_of(pid)?.ends_with(&format!("/{scope}")))
}
```

## Reach a syscall through rustix, not raw libc: offer the safe wrapper first

**Applies:** rust · **Recorded cases:** 1

When a program needs a syscall std does not wrap (`poll(2)` on stdin and a signal pipe, `umask`, a
process's start time), the first crate to propose is `rustix`: typed wrappers over the same calls,
each error a `rustix::io::Errno` in a `Result`, and no `unsafe` block in the caller. `libc` hands
out the raw C prototypes: every call is `unsafe`, every return an integer to check by hand (see "A
C call's integer return is its only refusal" above). Signals go through `signal-hook` (a pipe
or an iterator the poll loop waits on), so a terminal UI's wait needs no raw `sigaction` either.
Reach for `libc` only for a call rustix does not wrap, and name that call in the dependency's
decision row.

```rust
// GOOD: wait for stdin with a timeout through rustix; no unsafe in the caller
use rustix::event::{PollFd, PollFlags, Timespec, poll};
use std::time::Duration;

fn stdin_ready(timeout: Duration) -> std::io::Result<bool> {
    let stdin = std::io::stdin();
    let mut fds = [PollFd::new(&stdin, PollFlags::IN)];
    let ts = Timespec::try_from(timeout).map_err(std::io::Error::other)?;
    Ok(poll(&mut fds, Some(&ts))? > 0)
}
```

## A D-Bus name a second instance can take leaves the first with none: one name per instance, tests on a private bus

**Applies:** rust · **Caught by:** a test that starts two instances and quits the second · **Recorded cases:** 1

zbus asks for a well-known name with `AllowReplacement`, `ReplaceExisting` and `DoNotQueue` set by
default (`RequestNameFlags::default()`, zbus 5; its builder always sets `DoNotQueue`). A second copy
of the program that asks for the same fixed name takes it, and the first is not queued for it: when
the second quits, the name goes back to nobody, and the first runs on with no name and no error.
Whatever reaches it by name (a desktop's media keys through MPRIS, a CLI that calls it) is silently
dead. Where two instances can run, give each its own name (MPRIS's form is
`org.mpris.MediaPlayer2.<app>.instance<pid>`), or ask without `ReplaceExisting` and handle
`NameTaken`. Test a D-Bus service on a private bus (`dbus-run-session -- <the test>`), never on the
session bus: there a test player shows in the desktop's widgets and can take the user's media keys.

## A C library's static answer is shared by every thread that reaches it: find who calls it, and set what makes it skip the buffer

**Applies:** general · **Seen on:** libXau 1.0.12, libpulse 17 · **Caught by:** AddressSanitizer on a small program that calls the function from six threads · **Recorded cases:** 1

A function that returns `char *` without a buffer argument often owns one buffer for the process and frees and refills it
with no lock. Your code may call it nowhere: libpulse asks xcb, xcb asks libXau, once per client, on the client's thread. Several
players that start their sound together are several threads in it.

The crash is somewhere else, in the allocator, and rare. Read the bytes of the pointer that failed as text: letters instead
of an address name the string that was written into freed memory. Then show the write alone, under AddressSanitizer
with only the suspect call in a loop; counting crashes shows nothing, since most such writes hurt nothing. If the function
answers from the environment without its buffer, set that variable first thing in `main`, before any thread
(`set_var` is unsafe once there are threads), to the very value the function would make, and keep the user's own.

## A child for a folder that may be on a dead share goes there itself: `current_dir` can hold the parent

**Applies:** rust · **Caught by:** reading what `spawn` waits for before running a user's check in the pane's folder · **Recorded cases:** 1

`std::process::Command::spawn` learns of a failed exec through a pipe the child closes at exec. Everything the child
does before that, `chdir` for `current_dir` among it, happens while the parent reads that pipe. When the folder lies
on an NFS or sshfs share whose server is gone, `chdir` blocks in the kernel, and so does the caller: an async
runtime's worker, or the UI thread. A timeout around the child's `wait` never starts.

Let a shell go there: it is exec'd at once, `spawn` returns, and the timeout and the kill of its process group cover
the `cd`. Pass the folder and the command as arguments, not inside the script's text. An exit code of its own (125)
tells "no such folder" from the command's no.

## A unix socket's path holds 107 bytes, and ssh's ControlPath needs 17 of them: measure the folder first

**Applies:** general · **Caught by:** a test rig whose temp folder lies deep in the tree · **Recorded cases:** 1

`sun_path` is 108 bytes with its NUL. A socket in the session's temp folder, under a test's temp folder, under a
scratchpad, passes that quickly, and the error names the address, not the length. ssh makes a master's socket under
the name with a random suffix of 17 bytes first and renames it, so its `ControlPath` has 90. Choose the folder by
length: `$XDG_RUNTIME_DIR/NAME.XXXX`, then a temp folder, and say so when none is short enough.

One login for many jobs is `ControlMaster=yes` and `ControlPersist`. With `ControlPersist=yes` the master outlives a
program that crashed, a logged-in door left open. Give it a few seconds and keep one client open whose stdin is a pipe
held by the program (`ssh -S SOCKET HOST cat`): when the program ends, however it ends, the pipe closes, the client
goes, and the master a few seconds later.

## Closing a locked file may not free its lock: a child being started holds a copy, so call `unlock()`

**Applies:** general · **Recorded cases:** 2

`File::try_lock` is `flock`: the lock belongs to the open file description, not to the handle. A `fork` copies every
handle, and close-on-exec drops the copy only when the child reaches its exec. A lock given back by dropping the `File`
stays taken for that moment whenever another thread is starting a program, and the next `try_lock` in the same process is
refused as if another instance were at work. `unlock()` takes it off the description, whoever still holds a copy.

```rust
use std::fs::File;

/// A file no other instance can take, given back by name.
pub struct Locked(File);

impl Locked {
    /// `None` while another has it.
    pub fn of(file: File) -> Option<Locked> {
        file.try_lock().is_ok().then_some(Locked(file))
    }
}

impl Drop for Locked {
    fn drop(&mut self) {
        // Closed next anyway; a failure leaves what dropping alone would have.
        self.0.unlock().ok();
    }
}

#[test]
fn a_copy_of_the_handle_does_not_keep_the_lock() {
    use std::hash::{BuildHasher, RandomState};
    let path = std::env::temp_dir().join(format!("locked-{:x}", RandomState::new().hash_one(0)));
    let file = File::create_new(&path).unwrap();
    let copy = file.try_clone().unwrap(); // what a forked child holds
    drop(Locked::of(file).unwrap());
    assert!(Locked::of(File::open(&path).unwrap()).is_some());
    drop(copy);
    std::fs::remove_file(&path).unwrap();
}
```

The test needs no fork: `try_clone` makes the same second handle, every time.

## A build of somebody else's code gets no desktop

**Applies:** general · **Caught by:** a run that hung for minutes in a package's own tests · **Recorded cases:** 1

A program that runs other people's builds and tests hands them its environment, the user's screen included. A test then
opens a window, or runs a command whose name is something else on this machine, and waits for a click nobody knows of. A
clean container has no screen, so the package's authors never saw it. Take `DISPLAY` and `XAUTHORITY` away. Set
`WAYLAND_DISPLAY` to an empty text and do not unset it: unset, a client falls back to the socket `wayland-0`, which is
often there. Do it in the one function every start goes through.

```rust
use std::process::Command;

/// For whatever builds or tests code of somebody else.
pub fn without_a_desktop(command: &mut Command) -> &mut Command {
    command.env_remove("DISPLAY").env_remove("XAUTHORITY").env("WAYLAND_DISPLAY", "")
}
```

## A rename that changes only the case finds itself in the way on a case-insensitive filesystem

**Applies:** general · **Caught by:** reading the "target is free" check while writing a case mask · **Recorded cases:** 1

The usual check before a rename is `symlink_metadata(target)`: there is something, so the name is taken. On vfat,
exfat or an ext4 folder with casefold the lookup of `A.JPG` finds `a.jpg`, the very entry being renamed, and
`renameat2(RENAME_NOREPLACE)` answers `EEXIST` for the same reason. Compare `(st_dev, st_ino)` of the two: equal, and
not a second hard link (`st_nlink == 1`, or a folder), means it is the entry itself. Then go through a temporary name
in the same folder, both steps without replacing. The undo of such a rename has the same trap.

No card is needed for a test: `unshare -rm`, a tmpfs mounted with `casefold`, `chattr +F` on an empty folder in it,
all without root.

## A program that clears left-overs at its start takes a lock first: a crash's folder and one in use look the same, and only `File::try_lock` tells them apart

**Applies:** general · **Caught by:** a test that starts the program twice on the same subject · **Recorded cases:** 1

"There is a folder without its `ready` mark, so the last run crashed: remove it" is true until the program is started twice. Then the
folder is the other one's work. Its age, a pid file and a look for processes all guess; an advisory lock does not: the kernel lets
it go with the process, whatever ended it.

```rust
use std::fs::{File, OpenOptions, TryLockError};
use std::io;
use std::path::Path;

/// `None`: somebody else has it. Keep the file for as long as the subject is yours.
pub fn hold(path: &Path) -> io::Result<Option<File>> {
    let mut options = OpenOptions::new();
    let file = options.read(true).write(true).create(true).truncate(false).open(path)?;
    match file.try_lock() {
        Ok(()) => Ok(Some(file)),
        Err(TryLockError::WouldBlock) => Ok(None),
        Err(TryLockError::Error(error)) => Err(error),
    }
}
```

- Bind it to a name (`let _held = ...`), never to `_`, which drops it at once.
- The lock file lies beside the folder that it protects: not in it, or clearing the folder clears the lock, and not in
  `$XDG_RUNTIME_DIR`, or two programs with different state folders block each other over nothing.
- Removing it at the end is a race: remove it while it is still locked, and after every `try_lock` compare device and inode of the open
  file with the path's; if they differ, open again.
- `truncate(false)`, and the pid is written only after the lock is there: a second start must not empty the first one's file.
- Rust opens close-on-exec, so no child keeps the lock. A C or shell program next to it may: a `gpg` that had inherited devtools' lock
  held a container for an hour after its parent was gone.

## Work done as root in a user's folder never names a file by path twice: openat2, one O_PATH descriptor, reopen it

**Applies:** Linux, any program with more rights than the owner of the files · **Caught by:** a spike that swaps a folder with a link while the copy runs · **Recorded cases:** 1

Between `lstat` and `open`, or between two `open` calls of one tree walk, a process of the user can move a folder
aside and put a link to `/etc` in its place. A copy, a delete or a chmod that walks by path then works on the other
tree, as root. `O_NOFOLLOW` guards the last part of a path only.

`openat2(dirfd, name, RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS)` refuses a link in every part and any way out of `dirfd`.
Open the entry first with `O_PATH`, look at its type on that descriptor (`fstat`), and reopen the same object under
`/proc/self/fd/N` for reading: what was looked at is what is read, and a pipe or a device is never opened. New files
are made with `O_EXCL` under a temporary name in the held folder and put in place with `renameat`. `RESOLVE_NO_XDEV`
keeps a delete or a move out of a disk mounted inside.

## Whether a filesystem keeps extended attributes is asked with getxattr: listxattr answers an empty list on FAT

**Applies:** Linux · **Caught by:** a tag set on a disk without attributes · **Recorded cases:** 1

`listxattr` on a filesystem without attributes returns zero bytes and success, the same as a file that has none, so
code that asks it first takes a FAT stick for a place where attributes can be set. `getxattr` for any `user.` name
tells them apart. A link refuses `user.` attributes with `EPERM` on every filesystem, and a full or read-only disk
fails only at `setxattr`: the set is what counts, the question before it is for the display.

## A FUSE server that dies answers two errnos: ECONNABORTED for the call on its way, ENOTCONN for every later one

**Applies:** Linux · **Caught by:** one red row in 32 runs of a fault rig · **Recorded cases:** 1

When the process behind a FUSE mount ends, the kernel aborts the requests it had already sent, and those callers get
`ECONNABORTED` (`Software caused connection abort`). Calls made after that get `ENOTCONN`. A program that knows only
the second takes the first for a problem of one file.

It shows seldom: `write` returns the count of what got through before the abort, and the error only when that was
nothing. A rig that kills the server after N bytes therefore meets it by luck. Kill it at the first WRITE of a file
and it comes every time.
