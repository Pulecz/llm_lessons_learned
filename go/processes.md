# Go: processes

## A child's peak memory from wait4 carries its parent's: compare it with your own peak

**Applies:** general · **Recorded cases:** 1

On Linux a finished child's `ru_maxrss` (Go: `cmd.ProcessState.SysUsage().(*syscall.Rusage).Maxrss`, in KiB) is
the larger of the child's own peak and the memory of the process image it replaced at `exec`. Go starts a child in
the parent's own memory until that `exec`, so a small tool started by a big parent reports the parent's peak. Before
you report a child's figure, read your own with `syscall.Getrusage(syscall.RUSAGE_SELF, ...)`: a figure at or below
it says nothing about the child, so report it as unknown, never as a size.

```go
// BAD: under 8 jobs this reports the parent's own peak as the encoder's
if ru, ok := cmd.ProcessState.SysUsage().(*syscall.Rusage); ok {
	te.RSSKiB = ru.Maxrss
}
```

```go
package toolpeak

import (
	"context"
	"os/exec"
	"syscall"
)

// Peak is a finished tool's peak memory in KiB (Linux units), and whether the figure may be the parent's.
type Peak struct {
	KiB    int64
	Hidden bool // not above the parent's own peak: the figure may be the parent's
}

// Run runs a tool and reports its peak. A child's ru_maxrss counts the image it replaced at exec,
// and Go starts the child in the parent's memory, so a figure at or below the parent's own peak
// says nothing about the tool.
func Run(ctx context.Context, name string, args ...string) (Peak, error) {
	cmd := exec.CommandContext(ctx, name, args...)
	err := cmd.Run()
	p := Peak{Hidden: true}
	if cmd.ProcessState == nil {
		return p, err
	}
	ru, ok := cmd.ProcessState.SysUsage().(*syscall.Rusage)
	if !ok {
		return p, err
	}
	var self syscall.Rusage
	p.KiB = ru.Maxrss
	p.Hidden = syscall.Getrusage(syscall.RUSAGE_SELF, &self) != nil || ru.Maxrss <= self.Maxrss
	return p, err
}
```

```go
// file: toolpeak_test.go
package toolpeak

import (
	"context"
	"testing"
)

func TestSmallToolIsHidden(t *testing.T) {
	p, err := Run(context.Background(), "true")
	if err != nil {
		t.Fatal(err)
	}
	if !p.Hidden {
		t.Errorf("true's peak of %d KiB reads as its own", p.KiB)
	}
}
```

To test a tool that really needs more than the parent holds, run the test binary itself as the tool: in `TestMain`,
an environment variable makes it hold a set amount of memory and exit, and the test starts `os.Args[0]` with that
variable set.

## A test's background children outlive the process its cleanup kills: kill the process group

**Applies:** general · **Recorded cases:** 1

A test that starts a shell script with background children (`fake &`) and cleans up by killing the pid it started
misses those children. Once the script exits (a stop, a signal it does not ignore, plain `wait` returning), the
children are reparented, and neither that pid nor a walk of its descendants reaches them. Start the script with
`SysProcAttr{Setpgid: true}`, kill the whole group with `syscall.Kill(-pgid, syscall.SIGKILL)` in `t.Cleanup`, and
fail the test when that kill errors. A stand-in that loops forever also checks that its parent still lives.

```go
// BAD: kills the one pid it started; a background child it left behind is never signalled
t.Cleanup(func() {
	job.SignalTree(pidPath, scriptPath, syscall.SIGKILL) // error dropped: "not this job's process"
	cmd.Process.Kill()
	cmd.Wait()
})
```

```go
package fakeproc

import (
	"errors"
	"os/exec"
	"syscall"
	"testing"
)

// Start runs script with bash in a process group of its own and kills the whole group when
// the test ends. A background child the script left behind is still in the group, so it dies
// too; a child that calls setsid or setpgid itself leaves the group, and this cannot reach it.
func Start(t *testing.T, script string) *exec.Cmd {
	t.Helper()
	cmd := exec.Command("bash", "-c", script)
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	pgid := cmd.Process.Pid
	t.Cleanup(func() {
		if err := syscall.Kill(-pgid, syscall.SIGKILL); err != nil && !errors.Is(err, syscall.ESRCH) {
			t.Errorf("kill process group %d: %v", pgid, err)
		}
		_ = cmd.Wait() // reaps the script; its own exit status does not matter here
	})
	return cmd
}
```

```go
// file: fakeproc_test.go
package fakeproc

import (
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"
)

func TestBackgroundChildDiesWithTheTest(t *testing.T) {
	pidFile := filepath.Join(t.TempDir(), "pid")
	var pid int
	t.Run("fake", func(t *testing.T) {
		// The script exits at once; its background loop is orphaned, as a stopped job's would be.
		Start(t, "(while :; do sleep 0.05; done) & echo $! > "+pidFile)
		for deadline := time.Now().Add(2 * time.Second); ; time.Sleep(10 * time.Millisecond) {
			if b, err := os.ReadFile(pidFile); err == nil && strings.HasSuffix(string(b), "\n") {
				pid, _ = strconv.Atoi(strings.TrimSpace(string(b)))
				return
			}
			if time.Now().After(deadline) {
				t.Fatal("the script never wrote its child's pid")
			}
		}
	})
	if pid <= 0 {
		t.Fatal("no child pid")
	}
	for deadline := time.Now().Add(2 * time.Second); ; time.Sleep(10 * time.Millisecond) {
		if err := syscall.Kill(pid, 0); errors.Is(err, syscall.ESRCH) {
			return
		}
		if time.Now().After(deadline) {
			_ = syscall.Kill(pid, syscall.SIGKILL)
			t.Fatalf("the background child %d outlived its test", pid)
		}
	}
}
```

A process killed while its parent is gone stays a zombie until its new parent reaps it, and `kill(pid, 0)` succeeds on
a zombie; the test above polls for that reason. A suite-wide guard is the other half: after `go test`, no process may
be left whose command line or working directory lies under the run's temp directories.

## Mark a test run in the environment and sweep for it afterwards: a leftover process fails the run

**Applies:** general · **Recorded cases:** 1

A test that leaks a process still passes, and so does the whole suite: nothing looks once `go test` returns. Run the
suite with an environment entry unique to the run (`RUN_ID=<pid>-<nanoseconds>` set for that one command). Every
process the run starts inherits it, and an orphan that lost its parent keeps it. When the suite returns, find the
processes whose `/proc/<pid>/environ` still holds that exact entry, then name them, kill them and fail the run. The
unique entry proves the process came from this run, so the sweep never touches another run or the user's own
programs. The wrapper and the grep it runs do not carry the entry, so the sweep never matches itself. No test reads
the variable, so `go test` keeps its cache: it compares only the environment variables a package's tests read. A
child started with an empty environment (`cmd.Env` without `os.Environ()`) escapes the sweep, and only the process
group kill of the lesson above reaches it.

```bash
# run a test command, then fail when a process it started is still alive
run="test-run-$$-$(date +%s%N)"
RUN_ID=$run go test ./...
rc=$?
for f in $(grep -lzxsF -e "RUN_ID=$run" /proc/[0-9]*/environ); do
	pid=${f#/proc/}
	pid=${pid%/environ}
	echo "left by this run: $pid $(cat /proc/$pid/comm 2>/dev/null)"
	kill -KILL "$pid"
	rc=1
done
exit $rc
```

## A job a restart runs again selects only what is left: mark each item it finished

**Applies:** general · **Recorded cases:** 1

A job queue that requeues a running in-process job when the server starts gives the job its args back, not its
progress. A sweep over a fixed list (every library video, by id) then starts again at the first item. Either select
only what is left (rows that lack the value the job writes), or record each item as it finishes, in the same
database, and select the unrecorded ones. Write the mark after the item's own write, so a failed item is tried
again. A test stops the job midway through its context and runs it again: the second run reads exactly the rest,
and each item once.

```go
// BAD: a requeue hands the job its args again, and the list starts at the first id
rows, err := db.QueryContext(ctx, "SELECT id FROM media WHERE kind='video' ORDER BY id")
```

```sql
-- GOOD: only the items no run has finished; the job inserts into chapters_read after each item's write
SELECT id FROM media m WHERE kind = 'video'
  AND NOT EXISTS (SELECT 1 FROM chapters_read r WHERE r.media_id = m.id) ORDER BY id;
```

## A test that queues a job waits for the queue's own worker: doing the job by hand races it

**Applies:** general · **Recorded cases:** 2

A server whose job queue starts its workers when the server is built runs every job a test queues, whether the test
wants it or not. A test that queues a job through a handler and then calls the job's function itself runs the job
twice, at the same moment: the worker wins some runs and the test's own call finds the work already done (a file
gone, a row already written), or both write at once. The failure comes and goes with the machine's load. Let the
queue run the job, and have the test wait for the job's end state with a deadline, then check what the job left.

```go
// BAD: the server's worker already holds the queued job; the test runs it a second time
id := q.Enqueue()
runJob(id) // races the worker: the job's file is gone, or the job runs twice
```

```go
// Package queue is a job queue whose worker starts with it, as a server's does.
package queue

import "sync"

// Queue runs each queued job on one worker, in order.
type Queue struct {
	mu    sync.Mutex
	state map[int]string
	next  int
	ch    chan int
}

// New starts the worker at once.
func New(run func(id int)) *Queue {
	q := &Queue{state: map[int]string{}, ch: make(chan int, 16)}
	go func() {
		for id := range q.ch {
			run(id)
			q.mu.Lock()
			q.state[id] = "done"
			q.mu.Unlock()
		}
	}()
	return q
}

// Enqueue queues one job and returns its id.
func (q *Queue) Enqueue() int {
	q.mu.Lock()
	q.next++
	id := q.next
	q.state[id] = "queued"
	q.mu.Unlock()
	q.ch <- id
	return id
}

// State is a job's state: queued or done.
func (q *Queue) State(id int) string {
	q.mu.Lock()
	defer q.mu.Unlock()
	return q.state[id]
}
```

```go
// file: queue_test.go
package queue

import (
	"sync/atomic"
	"testing"
	"time"
)

// waitDone waits for the queue's own worker to finish the job; the test never
// runs the job itself. It fails the test after a deadline.
func waitDone(t *testing.T, q *Queue, id int) {
	t.Helper()
	deadline := time.Now().Add(5 * time.Second)
	for q.State(id) != "done" {
		if time.Now().After(deadline) {
			t.Fatalf("job %d still %s after 5 s", id, q.State(id))
		}
		time.Sleep(10 * time.Millisecond)
	}
}

func TestQueuedJobRunsOnce(t *testing.T) {
	var runs atomic.Int32
	q := New(func(int) { runs.Add(1) })
	id := q.Enqueue()
	waitDone(t, q, id)
	if n := runs.Load(); n != 1 {
		t.Fatalf("the job ran %d times, want 1", n)
	}
}
```

## A sleep taken out of a test may also have ordered a goroutine the call started: wait for that one too

**Applies:** general · **Recorded cases:** 1

A fixed sleep in a test often stands for more than the one thing its comment names. Between two calls, `sleep 10 ms`
"so the first one's start time is earlier" also gives every goroutine the first call started the time to finish. Swap
the sleep for a fake clock and the time step is covered, but the goroutine is not: it now runs whenever the scheduler
lets it, sometimes after the second call has changed the state it reads. The test then sees a second effect and fails
a few runs in a hundred, on load. Before replacing a sleep, list each background step the code before it started, and
give each its own wait: a `sync.WaitGroup` the code counts its goroutines in, or the event each one ends with.

```go
// BAD: the sleep also let the first Open's goroutine finish; a fake clock does not
m.Open(1)
clock.Advance(time.Second) // was time.Sleep(10 * time.Millisecond)
m.Open(2)                   // the first Open's layout may run now, and see both windows
```

```go
// Package windows opens windows and lays them out once two are open, off the
// caller's goroutine.
package windows

import "sync"

// Manager opens windows; each Open asks for a layout in the background.
type Manager struct {
	mu      sync.Mutex
	open    []int
	Layouts chan []int
	async   sync.WaitGroup
}

// New returns a manager whose layouts go to a buffered channel.
func New() *Manager { return &Manager{Layouts: make(chan []int, 4)} }

// Open adds a window and asks for a layout off the call.
func (m *Manager) Open(id int) {
	m.mu.Lock()
	m.open = append(m.open, id)
	m.mu.Unlock()
	m.async.Add(1)
	go func() {
		defer m.async.Done()
		m.layout()
	}()
}

// Settle waits for every layout an Open started.
func (m *Manager) Settle() { m.async.Wait() }

func (m *Manager) layout() {
	m.mu.Lock()
	ids := append([]int(nil), m.open...)
	m.mu.Unlock()
	if len(ids) >= 2 {
		m.Layouts <- ids
	}
}
```

```go
// file: windows_test.go
package windows

import "testing"

func TestSecondWindowLaysOutOnce(t *testing.T) {
	m := New()
	m.Open(1)
	m.Settle() // the first Open's layout ran, with one window: nothing laid out
	if n := len(m.Layouts); n != 0 {
		t.Fatalf("one window open, %d layouts asked", n)
	}
	m.Open(2)
	m.Settle()
	if n := len(m.Layouts); n != 1 {
		t.Fatalf("%d layouts asked, want 1", n)
	}
}
```

## A mutant of code that starts a program can make it run without end: run each mutant inside a memory cap

**Applies:** general · **Recorded cases:** 3

Mutation testing changes the code's logic, and when that code builds a command line for an external program (a
video encoder, a converter), a mutant can hand the program work with no end: a stream that never stops, a loop. A
test timeout bounds the time, not the memory the program takes meanwhile. Run each mutant's tests in a cgroup with a
memory cap and no swap (`systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 go test -timeout 120s ...`):
past the cap the kernel stops that group alone, never the rest of the desktop.
A test binary that re-executes itself as a helper (TestMain answering an argument) is such a program too: guard
the child with an environment mark the test sets before it starts it, so a child carrying the mark runs only the
helper or exits, and never the suite; and run every mutant under the sweep that fails a run leaving a process.

```go
// BAD: a mutant that makes ffmpeg write forever takes the machine's memory first
cmd := exec.CommandContext(ctx, "go", "test", "-run", run, pkg)
```

```go
package capped

import (
	"context"
	"os/exec"
)

// Command runs name in its own user cgroup scope with a memory cap and no swap: past the cap the kernel stops
// this scope's processes only.
func Command(ctx context.Context, limit, name string, args ...string) *exec.Cmd {
	argv := append([]string{"--user", "--scope", "-q", "-p", "MemoryMax=" + limit, "-p", "MemorySwapMax=0", name}, args...)
	return exec.CommandContext(ctx, "systemd-run", argv...)
}
```

```go
// file: capped_test.go
package capped

import (
	"context"
	"strings"
	"testing"
)

func TestCommandIsCapped(t *testing.T) {
	cmd := Command(context.Background(), "4G", "go", "test", "./...")
	got := strings.Join(cmd.Args, " ")
	want := "systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 go test ./..."
	if got != want {
		t.Errorf("argv %q, want %q", got, want)
	}
}
```

## An ffmpeg graph with N inputs holds N decoders at once: batch a many-input encode and measure its peak at N

**Applies:** general · **Seen on:** ffmpeg 9.0.2 · **Recorded cases:** 1

ffmpeg opens every `-i` at the start and each input's decoder fills the filter graph's queue, even when a `concat`
filter takes the inputs one at a time: every input holds its reference frames and queued frames until its turn.
Memory grows with the number of inputs, and fewer decoder threads per input barely help. Encode a long list of inputs
in batches (a pixel budget per run, so bigger pictures make smaller batches), append the batches by stream copy, and
measure the peak at the largest input count the code will meet, inside a memory cap.

```go
// BAD: one run for any number of inputs; its memory grows with len(clips)
args := []string{}
for _, c := range clips {
	args = append(args, "-i", c)
}
```

```go
package batches

// Size is how many inputs one run decodes for a w x h picture: perHD at 1920x1080, fewer for a bigger picture,
// never under 2.
func Size(w, h, perHD int) int {
	return max(2, min(perHD, perHD*1920*1080/max(1, w*h)))
}

// Split cuts items into runs of at most size, in order; a size under 1 is 1,
// since a step of 0 would add empty runs until the memory is gone.
func Split[T any](items []T, size int) [][]T {
	size = max(1, size)
	var runs [][]T
	for i := 0; i < len(items); i += size {
		runs = append(runs, items[i:min(i+size, len(items))])
	}
	return runs
}
```

```go
// file: batches_test.go
package batches

import (
	"fmt"
	"testing"
)

func TestSize(t *testing.T) {
	for _, c := range []struct{ w, h, want int }{{1920, 1080, 32}, {3840, 2160, 8}, {10240, 5760, 2}, {0, 0, 32}} {
		if got := Size(c.w, c.h, 32); got != c.want {
			t.Errorf("Size(%d, %d) = %d, want %d", c.w, c.h, got, c.want)
		}
	}
}

func TestSplit(t *testing.T) {
	for size, want := range map[int]string{2: "[[1 2] [3 4] [5]]", 0: "[[1] [2] [3] [4] [5]]", -1: "[[1] [2] [3] [4] [5]]"} {
		if got := fmt.Sprint(Split([]int{1, 2, 3, 4, 5}, size)); got != want {
			t.Errorf("Split by %d = %s, want %s", size, got, want)
		}
	}
}
```

## A background loop with no stop keeps its owner alive: end it on a context, and wait for it at shutdown

**Applies:** go · **Recorded cases:** 1

A goroutine's stack is a root for the garbage collector. A loop started with `go` that sleeps and runs again holds
its receiver, and everything the receiver points at, for as long as the process lives. For a server that runs until
the process ends nobody sees it. A test builds the same server hundreds of times a run, and each one stays. Write
the loop with its way out: wait for the next pass and for a stop context in one `select`, count the loop in a
`sync.WaitGroup`, and have the shutdown cancel and wait. A queue's worker reading a channel in `for range` needs the
same: a stop channel beside its lane. Then test what a shut-down owner leaves, by counting goroutines whose stack
names the package.

```go
// BAD: no way out; the goroutine holds s, and all s points at, until the process ends
func (s *Server) superviseJobs() {
	for {
		s.pass()
		time.Sleep(3 * time.Second)
	}
}
```

```go
// Package loops runs a pass again and again until its owner is closed.
package loops

import (
	"context"
	"sync"
	"time"
)

// Owner starts background passes and ends them all in Close.
type Owner struct {
	ctx  context.Context
	stop context.CancelFunc
	wg   sync.WaitGroup
}

// New returns an owner whose loops run until Close.
func New() *Owner {
	ctx, stop := context.WithCancel(context.Background())
	return &Owner{ctx: ctx, stop: stop}
}

// Every runs pass now and then once a gap, until Close.
func (o *Owner) Every(gap time.Duration, pass func()) {
	o.wg.Add(1)
	go func() {
		defer o.wg.Done()
		for {
			pass()
			select {
			case <-o.ctx.Done():
				return
			case <-time.After(gap):
			}
		}
	}()
}

// Close ends every loop and returns once the pass each was in has returned.
func (o *Owner) Close() {
	o.stop()
	o.wg.Wait()
}
```

```go
// file: loops_test.go
package loops

import (
	"runtime"
	"strings"
	"testing"
	"time"
)

// loopsOf counts the goroutines whose stack names this package's loop.
func loopsOf() int {
	buf := make([]byte, 1<<20)
	n := 0
	for _, g := range strings.Split(string(buf[:runtime.Stack(buf, true)]), "\n\n") {
		if strings.Contains(g, "loops.(*Owner).Every") {
			n++
		}
	}
	return n
}

func TestCloseLeavesNoLoop(t *testing.T) {
	before := loopsOf()
	for range 3 {
		o := New()
		ran := make(chan struct{}, 1)
		o.Every(time.Hour, func() {
			select {
			case ran <- struct{}{}:
			default:
			}
		})
		<-ran
		o.Close()
	}
	if got := loopsOf(); got != before {
		t.Errorf("%d loops left after Close, %d before the owners were made", got, before)
	}
}
```

## A fake of another program refuses what the real one refuses: put the program's input limits into the fake

**Applies:** general · **Recorded cases:** 1

A test double that answers "ok" to every command proves that your code sends something, never that the other
program takes it. Every limit the real program checks on its input (a length, a count, a set of allowed words) is
part of the contract; read it from the program's source or its docs when you write the sender, and make the fake
refuse the same inputs with the same reply. Then every test that already drives the fake checks the limit for free.
And when the sender has a list of independent commands, a refusal of one costs that one: collect it, send the rest,
and stop only when the connection itself is gone.

```go
// BAD: the fake takes anything, and the sender gives up at the first refusal
for _, b := range buttons {
	if err := conn.Send("button_add", b.ID, b.Label); err != nil {
		return err // every button after this one is lost with it
	}
}
```

```go
// Package buttons sends a list of buttons to another program, one command each.
package buttons

import (
	"errors"
	"fmt"
	"strings"
	"unicode/utf8"
)

// MaxLabel is the longest label the receiving program takes.
const MaxLabel = 40

// ErrRefused is the receiver's own "no" to one command; the connection is fine.
var ErrRefused = errors.New("refused")

// Sender sends one command and returns ErrRefused (wrapped) when the receiver
// answers no, any other error when the connection is gone.
type Sender interface {
	Send(id, label string) error
}

// Button is one button to add.
type Button struct{ ID, Label string }

// Add sends every button. A refused one is reported and the rest still go; a
// dead connection ends the list at once.
func Add(to Sender, list []Button) error {
	var refused []string
	for _, b := range list {
		switch err := to.Send(b.ID, b.Label); {
		case errors.Is(err, ErrRefused):
			refused = append(refused, b.ID+": "+err.Error())
		case err != nil:
			return fmt.Errorf("%s: %w", b.ID, err)
		}
	}
	if len(refused) > 0 {
		return fmt.Errorf("%w: %s", ErrRefused, strings.Join(refused, "; "))
	}
	return nil
}

// Fits reports whether the receiver takes label.
func Fits(label string) bool {
	n := utf8.RuneCountInString(label)
	return n >= 1 && n <= MaxLabel
}
```

```go
// file: buttons_test.go
package buttons

import (
	"errors"
	"fmt"
	"strings"
	"testing"
)

// fake stands in for the receiver and keeps its rule: a label is 1 to 40 characters.
type fake struct{ got []string }

func (f *fake) Send(id, label string) error {
	if !Fits(label) {
		return fmt.Errorf("%w: a label is 1 .. %d characters", ErrRefused, MaxLabel)
	}
	f.got = append(f.got, id)
	return nil
}

func TestARefusedButtonCostsOnlyItself(t *testing.T) {
	f := &fake{}
	err := Add(f, []Button{{"a", "Info"}, {"b", strings.Repeat("x", MaxLabel+1)}, {"c", "Page"}})
	if !errors.Is(err, ErrRefused) || !strings.Contains(err.Error(), "b:") {
		t.Errorf("Add = %v, want a refusal naming b", err)
	}
	if strings.Join(f.got, ",") != "a,c" {
		t.Errorf("the receiver got %v, want a and c", f.got)
	}
}
```

## A backlog sent into a buffered channel before its reader runs waits at the channel's size: hand it to the worker as a list

**Applies:** go · **Recorded cases:** 1

A buffered channel takes as many sends as it has room for with no reader, and the next send waits. Code that
loads a backlog at its start (the jobs a restart finds queued) and sends each item before the worker runs is
right for every backlog that fits and stops for good at the first that does not: the program hangs in its start,
before it serves or logs anything. Starting the worker first does not cure it: the worker's first item may run
for hours, the channel fills behind it, and the start waits again. Give the backlog to the worker as a list it
runs before it reads the channel; the channel then carries only what arrives while the program runs. Test with a
backlog larger than the channel and a first item that is held.

```go
// BAD: the backlog goes on the channel before anything reads it
for _, id := range queued { // 1,025 ids
	q.ch <- id // cap(q.ch) is 1024: the last send waits for good
}
go q.worker()
```

```go
// Package backlog is a queue that runs the items a restart left, then the ones that arrive.
package backlog

import "sync"

// Queue runs items on one worker, in order.
type Queue struct {
	ch   chan int
	stop chan struct{}
	wg   sync.WaitGroup
}

// Start runs left, oldest first, then what Add sends. It returns at once
// however long left is: nothing of left goes through the channel.
func Start(left []int, run func(id int)) *Queue {
	q := &Queue{ch: make(chan int, 4), stop: make(chan struct{})}
	q.wg.Add(1)
	go func() {
		defer q.wg.Done()
		for _, id := range left {
			select {
			case <-q.stop:
				return // the rest stays queued for the next start
			default:
				run(id)
			}
		}
		for {
			select {
			case <-q.stop:
				return
			case id := <-q.ch:
				run(id)
			}
		}
	}()
	return q
}

// Add queues one item behind the backlog. It waits while the channel is full.
func (q *Queue) Add(id int) { q.ch <- id }

// Stop ends the worker after the item it runs, and waits for it.
func (q *Queue) Stop() {
	close(q.stop)
	q.wg.Wait()
}
```

```go
// file: backlog_test.go
package backlog

import (
	"slices"
	"testing"
	"time"
)

// A backlog far larger than the channel, its first item held: Start returns,
// and an item added later runs after the whole backlog.
func TestStartWithBacklogLargerThanChannel(t *testing.T) {
	left := make([]int, 100)
	for i := range left {
		left[i] = i
	}
	hold, ran := make(chan struct{}), make(chan int, len(left)+1)
	started := make(chan *Queue, 1)
	go func() {
		started <- Start(left, func(id int) {
			if id == 0 {
				<-hold
			}
			ran <- id
		})
	}()
	var q *Queue
	select {
	case q = <-started:
	case <-time.After(5 * time.Second):
		t.Fatal("Start did not return over a backlog larger than its channel")
	}
	q.Add(100)
	close(hold)
	got := make([]int, 0, len(left)+1)
	for range len(left) + 1 {
		select {
		case id := <-ran:
			got = append(got, id)
		case <-time.After(5 * time.Second):
			t.Fatalf("only %d items ran", len(got))
		}
	}
	q.Stop()
	if !slices.IsSorted(got) || got[len(got)-1] != 100 {
		t.Fatalf("the order is not the backlog's, then the added item: %v", got)
	}
}
```

## A leftover check looks at what its own run made: a glob of a shared directory fails on another run's files

**Applies:** general · **Recorded cases:** 1

A test that checks a temporary copy was removed must check the copy this run made, by its path. A glob of `/tmp`
before and after sees every other process's copies too: another package's tests in the same `go test ./...`, a
second run of the suite, a person running the tool. The check then fails at random and only under load, the worst
time to read it. When the code names the copy itself (`mktemp -d /tmp/app.XXXXXX` inside a script), let the fake of
the tool it hands the copy to write the path it was given into the test's own temp directory. The test reads that
path, checks there is exactly one, and checks that one is gone.

```go
// BAD: reads the whole machine's /tmp
before, _ := filepath.Glob("/tmp/app.*")
runTheRead()
after, _ := filepath.Glob("/tmp/app.*")
if len(after) != len(before) {
	t.Errorf("the copy was left: %q", after)
}
```

```go
package fakes

import (
	"errors"
	"os"
	"strings"
)

// CopyGone reports whether the one throwaway copy a fake tool recorded in log
// (one path per line) is gone. It checks that path, never a glob of the
// shared directory the copy was made in.
func CopyGone(log string) (bool, error) {
	b, err := os.ReadFile(log)
	if err != nil {
		return false, err
	}
	paths := strings.Fields(string(b))
	if len(paths) != 1 {
		return false, errors.New("want exactly one recorded copy")
	}
	_, err = os.Stat(paths[0])
	if errors.Is(err, os.ErrNotExist) {
		return true, nil
	}
	return false, err
}
```

## A tool's nothing-to-do answer is a success too: accept every success line it prints

**Applies:** general · **Seen on:** exiftool 13.65, 13.68 · **Caught by:** none (a smoke run on made-up files) · **Recorded cases:** 1

A tool that changes files often reports more than one kind of success: it changed the file, or the
file already held what was asked and it left it alone. A caller that matches only the first wording
turns every no-op into a failure, then takes its failure path (a fallback, an error line, a retry)
for files that were fine. List the outcomes the tool documents for one call, decide which of them
mean done, and test the no-op with real output: an input with nothing to change, and the same
write a second time. Ask the exit status first, then compare a whole line: an error line holds the
file's name, and a name can hold the success words, or a line break and a success line of its own.

```go
// BAD: one success wording; exiftool's "1 image files unchanged" becomes a failure
for _, l := range said {
	if strings.Contains(l, "1 image files updated") {
		return nil
	}
}
return fmt.Errorf("exiftool: %s", strings.Join(said, "; "))
```

```go
package xmpdone

import (
	"fmt"
	"strings"
)

// Done reads what exiftool printed for one file: written, or already as asked.
// status is its exit status; a -stay_open process prints it after each command
// that has -echo3 'status ${status}' before its -execute.
func Done(said []string, status int) error {
	for _, l := range said {
		l = strings.TrimSpace(l)
		if status == 0 && (l == "1 image files updated" || l == "1 image files unchanged") {
			return nil
		}
	}
	return fmt.Errorf("exiftool, status %d: %s", status, strings.Join(said, "; "))
}
```

```go
// file: xmpdone_test.go
package xmpdone

import "testing"

func TestDone(t *testing.T) {
	ok := [][]string{
		{"    1 image files updated"},
		{"    0 image files updated", "    1 image files unchanged"}, // nothing to change
	}
	for _, said := range ok {
		if err := Done(said, 0); err != nil {
			t.Errorf("Done(%q) = %v, want done", said, err)
		}
	}
	bad := [][]string{ // each file is named in its error line
		{"Error: File not found - 1 image files updated.png", "    0 image files updated", "    1 files weren't updated due to errors"},
		{"Error: File not found - x", "1 image files updated", ".png", "    0 image files updated"}, // line breaks in the name
	}
	for _, said := range bad {
		if Done(said, 1) == nil {
			t.Errorf("Done(%q) = nil, want the error", said)
		}
	}
	if eleven := []string{"   11 image files updated"}; Done(eleven, 0) == nil {
		t.Errorf("Done(%q) = nil for one file", eleven)
	}
}
```
