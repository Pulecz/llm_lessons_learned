# Go: measure

## A measure that splits its unit checks each border too, and is tested on a fault that only a border holds

**Applies:** general · **Recorded cases:** 1

A check that is too costly or too coarse on a whole thing is often run piece by piece: a file cut at its chapters,
a log cut at its days, a stream cut at its records. Each piece is then checked alone, and a fault that only two
pieces make together disappears: every piece passes, and the total still says something is wrong. Check each
border as well, the end of one piece with the start of the next, and subtract what each piece shows alone, so a
fault is counted once, in the piece or at the border. Test the measure on two fixtures: one whose fault sits inside
a piece and one whose fault sits only at a border. A suite with only the first passes a measure that sees nothing
of the second.

```go
// BAD: each piece checked alone; a step down across a border is never seen
for _, c := range chunks {
	for j := 1; j < len(c); j++ {
		if c[j] < c[j-1] {
			faults++
		}
	}
}
```

```go
// Package measure checks values cut into chunks: they must never go down.
package measure

// Fault is a place where the values go down: inside chunk Chunk, or, with
// AtStart, at its first value against the last value of the chunks before.
type Fault struct {
	Chunk   int
	AtStart bool
}

// Faults checks each chunk on its own and each border between two chunks;
// a check per chunk alone misses a fault that only two chunks make.
func Faults(chunks [][]int) []Fault {
	var fs []Fault
	last, seen := 0, false // the last value of the chunks before, empty ones skipped
	for i, c := range chunks {
		if len(c) > 0 && seen && c[0] < last {
			fs = append(fs, Fault{Chunk: i, AtStart: true})
		}
		for j := 1; j < len(c); j++ {
			if c[j] < c[j-1] {
				fs = append(fs, Fault{Chunk: i})
				break
			}
		}
		if len(c) > 0 {
			last, seen = c[len(c)-1], true
		}
	}
	return fs
}
```

```go
// file: measure_test.go
package measure

import (
	"reflect"
	"testing"
)

// One fixture with the fault inside a chunk, one with it only at a border:
// every chunk of the second passes alone.
func TestFaults(t *testing.T) {
	for _, c := range []struct {
		name   string
		chunks [][]int
		want   []Fault
	}{
		{"clean", [][]int{{1, 2}, {3, 4}}, nil},
		{"inside a chunk", [][]int{{1, 2}, {5, 3}}, []Fault{{Chunk: 1}}},
		{"only at a border", [][]int{{1, 9}, {2, 3}}, []Fault{{Chunk: 1, AtStart: true}}},
		{"across an empty chunk", [][]int{{1}, {}, {0}}, []Fault{{Chunk: 2, AtStart: true}}},
	} {
		if got := Faults(c.chunks); !reflect.DeepEqual(got, c.want) {
			t.Errorf("%s: %v, want %v", c.name, got, c.want)
		}
	}
}
```

## A test run once per mode reads the mode back first: a setting saved where nothing reads it runs one mode twice

**Applies:** general · **Recorded cases:** 1

A test that loops over modes ("unfolded, then folded") and compares two results in each proves both modes only if
the loop really switches the code under test. When the switch is saved where that code no longer reads it, every
pass runs the default mode and passes. In each pass, read the mode back through the code under test and fail when
it is not the one asked for; when a setting moves (from the server to each user, from a flag to a config key),
grep the tests for the old way of setting it.

```go
// BAD: saved as the server's setting; the code under test reads the user's own
for _, mode := range []string{"", "groups"} {
	s.saveSetting("fold", mode)
	compareCounts(t, s) // passes twice, unfolded both times
}
```

```go
// Package fold counts the rows a user sees: every file, or a group as one row.
package fold

// Settings holds the server's settings and each user's own.
type Settings struct {
	Server map[string]string
	User   map[int]map[string]string
}

// Folded reports whether user sees a group as one row: the user's own setting.
func (s Settings) Folded(user int) bool { return s.User[user]["fold"] == "groups" }

// Count is the rows user sees of files, grouped of them in groups groups.
func Count(s Settings, user, files, groups, grouped int) int {
	if s.Folded(user) {
		return files - grouped + groups
	}
	return files
}
```

```go
// file: fold_test.go
package fold

import "testing"

func TestCountBothModes(t *testing.T) {
	for _, mode := range []string{"", "groups"} {
		s := Settings{User: map[int]map[string]string{1: {"fold": mode}}}
		// The mode is read back through the code under test before a result
		// counts: saved under Server, both passes would run unfolded.
		if got := s.Folded(1); got != (mode == "groups") {
			t.Fatalf("mode %q did not take hold: folded is %v", mode, got)
		}
		want := 10
		if mode == "groups" {
			want = 8
		}
		if got := Count(s, 1, 10, 1, 3); got != want {
			t.Errorf("mode %q: count %d, want %d", mode, got, want)
		}
	}
}
```

## A mutation check compiles the mutated package before it counts a failure: a mutation that leaves a variable unused fails go test too

**Applies:** go · **Recorded cases:** 3

A mutation check edits one guard, runs the test that should catch it, and counts a non-zero exit as caught. In Go an
edit that leaves a variable or an import unused does not compile, and `go test` exits non-zero for that as well, so
the check reports a catch that no test made. A check that greps the output for `--- FAIL:` lines instead errs the
other way: a build failure prints none, and reads as a mutation no test caught. Compile the package's tests first
(`go test -run '^$'` builds them and runs none); a mutation that does not build proves nothing and is rewritten so it
does (`x == y || y >= 0` for `true`, keeping `y` used). A test name that matches no test exits 0 as well (`[no tests to
run]`), and so does a skipped test: a mutation survived only when the output has the test's own `--- PASS:` line.

```go
// BAD: any non-zero exit counts as caught, a build failure included
err := exec.Command("go", "test", "-run", "^"+test+"$", pkg).Run()
caught := err != nil
```

```go
// Package mutate runs one mutation's test and tells a catch from a package that
// no longer builds.
package mutate

import (
	"errors"
	"fmt"
	"os/exec"
	"strings"
)

// Outcome is what one mutation run showed.
type Outcome int

const (
	Caught   Outcome = iota // the test failed on the mutated code
	Survived                // the test passed: a gap in the tests
	NoBuild                 // the mutated package did not compile: proves nothing
)

// Run builds the package's tests in dir (running none), then runs test. A pkg
// that starts with "-" would be a flag of go test, and -exec= runs a program.
// A test that did not run is an error: go test exits 0 for a name it cannot find.
func Run(dir, pkg, test string) (Outcome, error) {
	if strings.HasPrefix(pkg, "-") {
		return NoBuild, fmt.Errorf("package %q starts with a dash", pkg)
	}
	build := exec.Command("go", "test", "-count=1", "-run", "^$", pkg)
	build.Dir = dir
	if err := build.Run(); err != nil {
		var exit *exec.ExitError
		if errors.As(err, &exit) {
			return NoBuild, nil
		}
		return NoBuild, err
	}
	run := exec.Command("go", "test", "-count=1", "-v", "-run", "^"+test+"$", pkg)
	run.Dir = dir
	out, err := run.Output()
	var exit *exec.ExitError
	switch {
	case err == nil && !strings.Contains(string(out), "--- PASS: "+test+" ("):
		return Survived, fmt.Errorf("%s did not run in %s: no such test, or skipped", test, pkg)
	case err == nil:
		return Survived, nil
	case errors.As(err, &exit):
		return Caught, nil
	default:
		return Survived, err
	}
}
```

```go
// file: mutate_test.go
package mutate

import (
	"os"
	"path/filepath"
	"testing"
)

func TestRunRefusesAFlag(t *testing.T) {
	if _, err := Run(t.TempDir(), "-exec=echo", "TestX"); err == nil {
		t.Error("a flag was taken as a package")
	}
}

func TestRunRefusesATestThatDidNotRun(t *testing.T) {
	dir := t.TempDir()
	for name, text := range map[string]string{
		"go.mod": "module m\n",
		"m_test.go": "package m\n\nimport \"testing\"\n\nfunc TestPasses(*testing.T) {}\n\n" +
			"func TestFails(t *testing.T) { t.Fail() }\n\nfunc TestSkips(t *testing.T) { t.Skip() }\n",
	} {
		if err := os.WriteFile(filepath.Join(dir, name), []byte(text), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	for test, want := range map[string]Outcome{"TestPasses": Survived, "TestFails": Caught} {
		if got, err := Run(dir, ".", test); got != want || err != nil {
			t.Errorf("%s: outcome %v, error %v, want outcome %v", test, got, err, want)
		}
	}
	for _, test := range []string{"TestGone", "TestSkips"} {
		if got, err := Run(dir, ".", test); err == nil {
			t.Errorf("%s did not run: outcome %v and no error", test, got)
		}
	}
}
```

## A benchmark on a copy of a data folder rewrites the copy's config and prints the file it opened: a copied config names the original

**Applies:** general · **Recorded cases:** 1

A config file copied with a data folder still names the folder it was written for. Code that opens the copy
through its config then reads the original: a change made in the copy alone (an index on trial, a changed row) is
not in the measured data, and the two sides of a comparison read one file. Write the copy's config for the copy
when the copy is made, and print the path the program opened into each run's output; the record of a run names
its data from that line, never from the flag that asked for it. Replacing the folder's name in the config's text
misses another spelling of it, such as a link's path, so read the paths back with the program's own config reader and
fail when one lies outside the copy.

```go
// BAD: the config is copied as it is; a server built from it opens the original's data
for _, name := range []string{"data.db", "keys.json", "config.toml"} {
	copyFile(filepath.Join(src, name), filepath.Join(dst, name))
}
```

```go
// Package trialcopy copies a data folder for a benchmark; the copy's config names the copy.
package trialcopy

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// Copy copies the named files of src into dst, then writes dst's config from
// src's with every mention of src replaced by dst. paths is the program's own
// reading of a config: every data path it opens, absolute. When one of them is
// not in dst, src is spelled another way there: an error, and no config.
func Copy(src, dst, config string, paths func(conf []byte) ([]string, error), files ...string) error {
	root, err := os.OpenRoot(src)
	if err != nil {
		return err
	}
	defer func() { _ = root.Close() }()
	out, err := os.OpenRoot(dst)
	if err != nil {
		return err
	}
	defer func() { _ = out.Close() }()
	for _, name := range files {
		data, err := root.ReadFile(name)
		if err != nil {
			return err
		}
		if err := out.WriteFile(name, data, 0o600); err != nil {
			return err
		}
	}
	conf, err := root.ReadFile(config)
	if err != nil {
		return err
	}
	conf = []byte(strings.ReplaceAll(string(conf), filepath.Clean(src), filepath.Clean(dst)))
	opens, err := paths(conf)
	if err != nil {
		return err
	}
	if len(opens) == 0 {
		return fmt.Errorf("%s names no data path", config)
	}
	for _, p := range opens {
		if rel, err := filepath.Rel(dst, p); err != nil || !filepath.IsLocal(rel) {
			return fmt.Errorf("%s: the copy would open %s, outside %s", config, p, dst)
		}
	}
	return out.WriteFile(config, conf, 0o600)
}
```

```go
// file: trialcopy_test.go
package trialcopy

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// dataDir stands in for the program's own config reader.
func dataDir(conf []byte) ([]string, error) {
	f := strings.Split(string(conf), `"`)
	if len(f) != 3 {
		return nil, errors.New("want one quoted path")
	}
	return []string{f[1]}, nil
}

func TestCopyConfigNamesTheCopy(t *testing.T) {
	src, link := t.TempDir(), filepath.Join(t.TempDir(), "link")
	if err := os.Symlink(src, link); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(src, "data.db"), []byte("rows"), 0o600); err != nil {
		t.Fatal(err)
	}
	for named, ok := range map[string]bool{src: true, link: false} { // link: src, spelled another way
		dst := t.TempDir()
		if err := os.WriteFile(filepath.Join(src, "config.toml"), []byte("data_dir = \""+named+"\"\n"), 0o600); err != nil {
			t.Fatal(err)
		}
		if err := Copy(src, dst, "config.toml", dataDir, "data.db"); (err == nil) != ok {
			t.Errorf("a config that names %s: %v", named, err)
		}
		got, err := os.ReadFile(filepath.Join(dst, "config.toml"))
		if ok != (err == nil) || ok && !strings.Contains(string(got), dst) {
			t.Errorf("a config that names %s: the copy's is %q (%v)", named, got, err)
		}
	}
}
```

## A benchmark of a small function times the copy inlined into its loop: keep the measured body out of line, or the benchmark's concrete types change the code

**Applies:** go · **Seen on:** go 1.27.4 · **Recorded cases:** 1

A benchmark calls the function it measures from its own loop, and a function under the inlining budget (80 nodes
in go 1.27) is inlined there. The copy is compiled with the benchmark's arguments in view: an interface the
benchmark fills with a concrete value is devirtualized, its method inlined, a constant argument folded. The
benchmark then times code that a caller holding only the interface never runs. Check what the benchmark's call
became (`go test -c -gcflags=-m` prints "inlining call to" and "devirtualizing" for the benchmark file). When the
body itself is what is measured, as in a comparison of two forms, mark it `//go:noinline`, and time the inlined
case as a case of its own when callers get it too.

```go
// BAD: AddAll is small; the benchmark inlines it and devirtualizes a.Add to *Sum
func BenchmarkAddAll(b *testing.B) {
	var s Sum
	for b.Loop() {
		AddAll(&s, xs)
	}
}
```

```go
// Package addall gives numbers to a sink through an interface, the form being measured.
package addall

// Adder takes numbers.
type Adder interface {
	Add(n int)
}

// Sum adds what it is given.
type Sum struct {
	N int
}

// Add adds n to the sum.
func (s *Sum) Add(n int) { s.N += n }

// AddAll gives every number of xs to a. It is kept out of line so that a
// benchmark times this body, with its indirect call, and not a copy inlined
// where a is known to be a *Sum.
//
//go:noinline
func AddAll(a Adder, xs []int) {
	for _, x := range xs {
		a.Add(x)
	}
}
```

```go
// file: addall_test.go
package addall

import "testing"

func TestAddAll(t *testing.T) {
	var s Sum
	AddAll(&s, []int{1, 2, 3})
	if s.N != 6 {
		t.Fatalf("sum %d, want 6", s.N)
	}
}

func BenchmarkAddAll(b *testing.B) {
	xs := make([]int, 4096)
	for i := range xs {
		xs[i] = i
	}
	var s Sum
	for b.Loop() {
		AddAll(&s, xs)
	}
}
```

## A benchmark input that repeats every iteration trains the branch predictor: time a size it cannot learn as well

**Applies:** general · **Recorded cases:** 1

A benchmark that runs the same small input every iteration lets the CPU's branch predictor learn the input's
pattern, and a branch it has learned never misses. Two forms of one loop then compare wrongly. A form the compiler
gave a branch looks fast, and a form it gave a conditional move (no branch to miss) looks slow, and on data the
predictor cannot learn the order flips. Time each form at a size the predictor learns and at one it cannot, from
the same seeded random source, and report both. A form that wins only at the first is fast on repeated data, not
in general. The large size also leaves the cache, so read its numbers as "unlearnable and out of cache".

```go
// BAD: one small input, repeated; a branchy form wins because the predictor learned it
xs := make([]int, 4096)
for b.Loop() {
	_ = Sum(xs)
}
```

```go
// Package evens sums the even numbers of a slice.
package evens

// Sum returns the sum of the even numbers in xs.
func Sum(xs []int) int {
	total := 0
	for _, x := range xs {
		if x%2 == 0 {
			total += x
		}
	}
	return total
}
```

```go
// file: evens_test.go
package evens

import (
	"fmt"
	"math/rand/v2"
	"testing"
)

func TestSum(t *testing.T) {
	if got := Sum([]int{1, 2, 3, 4}); got != 6 {
		t.Fatalf("Sum = %d, want 6", got)
	}
}

// BenchmarkSum runs at a size the branch predictor can learn (the same 4,096
// values every iteration) and at one it cannot, from one seeded source.
func BenchmarkSum(b *testing.B) {
	for _, n := range []int{4096, 1 << 20} {
		r := rand.New(rand.NewPCG(1, 2))
		xs := make([]int, n)
		for i := range xs {
			xs[i] = r.IntN(2001) - 1000
		}
		b.Run(fmt.Sprintf("n=%d", n), func(b *testing.B) {
			for b.Loop() {
				_ = Sum(xs)
			}
		})
	}
}
```

## Time a server with its background jobs off: a job left waiting in the copied data starts with it and holds the database

**Applies:** general · **Recorded cases:** 1

A server that keeps its job queue in its database resumes that queue when it starts. A benchmark that starts the
server on a copy of real or generated data starts those jobs too, and a job that holds the one write connection makes
every page wait for it. The cold numbers are the worst hit: each cold run restarts the server, so each one meets the
job again. Give the server a benchmark mode that starts no job and no schedule, time through it, and let a test fail when a
page of the benchmark's list queues one.

## A test's made-up path beside real temp files sorts by where TMPDIR is: give it a name that sorts first anywhere

**Applies:** general · **Caught by:** a suite run with another `TMPDIR` · **Recorded cases:** 1

A test that lists made-up paths (`/nowhere/a.mp4`) together with fixtures in `t.TempDir()` and asks for the first rows by
path passes while the temp files are under `/tmp` and fails under `/home`, `/dev/shm` or a CI's `/builds`. Nothing in the test
names the dependence. Start such a path with a character below every letter (`/0nowhere/a.mp4`), or read the rows by name
and not by place. Run the suite once with another `TMPDIR`: it finds these, and socket paths that are too long, at once.
