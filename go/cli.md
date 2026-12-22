# Go: cli

## cobra runs a command with arguments it never declared: set `Args` on every command

**Applies:** go · **Seen on:** github.com/spf13/cobra v1.8.1 · **Recorded cases:** 1

A cobra command without `Args` accepts any positional arguments and passes them to `RunE`,
which ignores what it does not read. A user who types a target the command does not support
gets the command run on everything. Set `Args` on every command: `cobra.NoArgs`,
`cobra.ExactArgs(n)`, or a function whose error says why the argument is refused.

```go
// BAD: no Args; cobra passes "web1" to RunE, which ignores it and applies everywhere
var applyCmd = &cobra.Command{Use: "apply", RunE: runApply}
```

```go
package cli

import (
	"fmt"

	"github.com/spf13/cobra"
)

// fleetOnly refuses positional arguments and says why: the command covers every host.
func fleetOnly(cmd *cobra.Command, args []string) error {
	if len(args) > 0 {
		return fmt.Errorf("%s takes no host or group (got %q): it always covers the whole fleet",
			cmd.Name(), args[0])
	}
	return nil
}

// NewApply returns the apply command. Args is set, so `apply web1` fails before any work.
func NewApply(run func() error) *cobra.Command {
	return &cobra.Command{
		Use:  "apply",
		Args: fleetOnly,
		RunE: func(*cobra.Command, []string) error { return run() },
	}
}
```

```go
// file: cli_test.go
package cli

import "testing"

func TestApplyRefusesAHost(t *testing.T) {
	ran := false
	cmd := NewApply(func() error { ran = true; return nil })
	cmd.SetArgs([]string{"web1"})
	cmd.SilenceUsage, cmd.SilenceErrors = true, true
	if err := cmd.Execute(); err == nil || ran {
		t.Fatalf("Execute() = %v, ran = %v; want an error and no run", err, ran)
	}
}
```

## Print a typed error's extra fields at the top: `Error()` alone drops them

**Applies:** go · **Recorded cases:** 1

An error type that carries more than its message (a code, suggested fixes, the host) shows
that only where someone asks for it. `fmt.Println(err)` calls `Error()`, which by design
returns one line. The top of the program, where every error ends, finds the type with
`errors.As` (it walks `%w` wrapping) and prints the extra fields; every command that returns
the error then gets them for free.

```go
// BAD: Error() is one line; the Remediation field never reaches the user
if err := run(); err != nil {
	fmt.Fprintln(os.Stderr, err)
	os.Exit(1)
}
```

```go
package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"strings"
)

// CodedError carries a code and the steps that fix it; Error() is the one-line message.
type CodedError struct {
	Code        string
	Message     string
	Remediation []string
}

func (e *CodedError) Error() string { return e.Code + ": " + e.Message }

// PrintError writes the message and, for a CodedError anywhere in the chain, its remediation.
func PrintError(w io.Writer, err error) error {
	var b strings.Builder
	b.WriteString(err.Error() + "\n")
	var coded *CodedError
	if errors.As(err, &coded) {
		for _, step := range coded.Remediation {
			b.WriteString("  " + step + "\n")
		}
	}
	_, werr := io.WriteString(w, b.String())
	return werr
}

func run(args []string) error {
	if len(args) > 0 {
		return fmt.Errorf("apply: %w", &CodedError{
			Code:        "ERR_CONFIG_INVALID",
			Message:     fmt.Sprintf("apply takes no host (got %q)", args[0]),
			Remediation: []string{"run it without arguments"},
		})
	}
	return nil
}

func main() {
	if err := run(os.Args[1:]); err != nil {
		_ = PrintError(os.Stderr, err) // stderr is the last place to report to
		os.Exit(1)
	}
}
```

```go
// file: main_test.go
package main

import (
	"strings"
	"testing"
)

func TestPrintErrorShowsRemediation(t *testing.T) {
	var b strings.Builder
	if err := PrintError(&b, run([]string{"web1"})); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(b.String(), "  run it without arguments") {
		t.Fatalf("remediation missing from %q", b.String())
	}
}
```

## Stream a long command's output: a buffered run looks like a freeze

**Applies:** general · **Recorded cases:** 1

A command that can run for minutes shows that it is alive while it runs: each step as it
starts, and the child process's own lines as they come. `CombinedOutput()` and `Output()`
return only when the child exits. Hand the long-running layer an `io.Writer` (through the
context when the call chain is deep) and point the child's `Stdout` and `Stderr` at it;
collect the summary at the end as before.

```go
// BAD: nothing reaches the user until pacman exits
out, err := exec.CommandContext(ctx, "pacman", args...).CombinedOutput()
```

```go
package stream

import (
	"context"
	"io"
	"os/exec"
)

type outputKey struct{}

// WithOutput hands a writer to whatever long command runs under ctx.
func WithOutput(ctx context.Context, w io.Writer) context.Context {
	return context.WithValue(ctx, outputKey{}, w)
}

// Run streams the child's stdout and stderr to the context's writer as they come. One
// comparable writer for both means os/exec calls its Write from one goroutine at a time.
func Run(ctx context.Context, name string, args ...string) error {
	cmd := exec.CommandContext(ctx, name, args...)
	if w, ok := ctx.Value(outputKey{}).(io.Writer); ok {
		cmd.Stdout, cmd.Stderr = w, w
	}
	return cmd.Run()
}
```

```go
// file: stream_test.go
package stream

import (
	"bytes"
	"context"
	"testing"
)

func TestRunStreams(t *testing.T) {
	var b bytes.Buffer
	ctx := WithOutput(context.Background(), &b)
	if err := Run(ctx, "sh", "-c", "echo one; echo two >&2"); err != nil {
		t.Fatal(err)
	}
	if b.String() != "one\ntwo\n" {
		t.Fatalf("got %q", b.String())
	}
}
```

## A count someone will act on saves the rows to act on in the same pass

**Applies:** general · **Recorded cases:** 1

When a pass exists to find the records a later step will change, it writes their keys as it
finds them, even when the printed output must stay aggregate: the list goes to a file beside
the data, not to stdout. A counts-only pass over slow storage is paid for twice. Before handing
over a long pass, estimate its time and ask what a second run would cost.

```go
// BAD: a two-hour walk that keeps only the tally; the fix must walk again to find the rows
for _, it := range items {
	if it.Have != it.Want {
		wrong[it.Have+" -> "+it.Want]++
	}
}
```

```go
package census

import (
	"bufio"
	"fmt"
	"io"
)

// Item is one record the pass looks at: what it holds and what it should hold.
type Item struct {
	ID         int64
	Have, Want string
}

// Count tallies the items that need a fix and writes each one's id to list in the same pass,
// so the fix reads only those instead of repeating the walk. The tally is what gets printed;
// the list holds record-level ids and stays with the data.
func Count(items []Item, list io.Writer) (map[string]int, error) {
	wrong := map[string]int{}
	w := bufio.NewWriter(list)
	for _, it := range items {
		if it.Have == it.Want {
			continue
		}
		wrong[it.Have+" -> "+it.Want]++
		if _, err := fmt.Fprintf(w, "%d\t%s\n", it.ID, it.Want); err != nil {
			return nil, err
		}
	}
	if err := w.Flush(); err != nil {
		return nil, err
	}
	return wrong, nil
}
```

```go
// file: census_test.go
package census

import (
	"bytes"
	"testing"
)

func TestCountLists(t *testing.T) {
	var list bytes.Buffer
	items := []Item{{ID: 1, Have: "png", Want: "jpeg"}, {ID: 2, Have: "jpeg", Want: "jpeg"}, {ID: 3, Have: "png", Want: "jpeg"}}
	wrong, err := Count(items, &list)
	if err != nil {
		t.Fatal(err)
	}
	if wrong["png -> jpeg"] != 2 || list.String() != "1\tjpeg\n3\tjpeg\n" {
		t.Fatalf("wrong %v, list %q", wrong, list.String())
	}
}
```

## A refusal is its own error: returning `err` when `ok` is false returns nil

**Applies:** go · **Recorded cases:** 1

A check that answers `(ok bool, err error)` has two ways to say stop; a function that
returns only `error` has one. `if ok, err := check(); err != nil || !ok { return err }`
reads as "stop on either", but when `ok` is false `err` is nil, and every caller reads nil
as success. Give the refusal a sentinel error of its own, and let a caller that only skips
on it ask `errors.Is`.

```go
// BAD: a busy box gives ok == false and err == nil, so the caller sees success
if ok, err := gate.box(ctx, tr, h); err != nil || !ok {
	return err
}
```

```go
package upgrade

import "errors"

// ErrBusy is Host's answer for a box another run owns: a caller leaves the
// host out and counts no failure.
var ErrBusy = errors.New("another run owns the box")

// Check says whether host is free; err is a failure to ask.
type Check func(host string) (ok bool, err error)

// Host upgrades host once check says it is free.
func Host(host string, check Check, upgrade func(string) error) error {
	ok, err := check(host)
	if err != nil {
		return err
	}
	if !ok {
		return ErrBusy
	}
	return upgrade(host)
}

// First upgrades each host and returns the ones the caller may change next,
// and the ones whose upgrade failed; a busy host is in neither.
func First(hosts []string, check Check, upgrade func(string) error) (keep, failed []string) {
	for _, h := range hosts {
		err := Host(h, check, upgrade)
		switch {
		case errors.Is(err, ErrBusy):
			// left out; the busy report names it
		case err != nil:
			failed = append(failed, h)
		default:
			keep = append(keep, h)
		}
	}
	return keep, failed
}
```

```go
// file: upgrade_test.go
package upgrade

import (
	"errors"
	"slices"
	"testing"
)

func TestFirstLeavesOutABusyHost(t *testing.T) {
	check := func(h string) (bool, error) { return h != "busy", nil }
	var ran []string
	up := func(h string) error {
		ran = append(ran, h)
		return nil
	}
	keep, failed := First([]string{"busy", "free"}, check, up)
	if !slices.Equal(keep, []string{"free"}) || len(failed) != 0 || !slices.Equal(ran, []string{"free"}) {
		t.Fatalf("keep %v, failed %v, ran %v", keep, failed, ran)
	}
	if err := Host("busy", check, up); !errors.Is(err, ErrBusy) {
		t.Fatalf("Host(busy) = %v, want ErrBusy", err)
	}
}
```
