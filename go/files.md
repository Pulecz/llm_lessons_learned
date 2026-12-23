# Go: files

## A file that holds a secret is created 0600, and a rewrite renames a new 0600 file over it: `os.WriteFile` keeps an old file's mode

**Applies:** go · **Caught by:** gosec (G306, the create mode only) · **Recorded cases:** 1

`os.WriteFile(p, b, perm)` uses `perm` only when it creates `p`; over an existing file it truncates and writes,
and the old mode stays. A config, token or key file written `0o644` is readable by every account on the
machine, and a later fix to `0o600` changes nothing for the files already out there. Write a file that holds or
will hold a secret with `0o600`, and to rewrite one, write a new `0o600` file beside it and rename that over the
old. A chmod after the write comes too late: the secret is in a readable file until then, and stays there when the
write fails halfway. For a file the user edits by hand (which the program must not chmod behind their back) say at
load which keys it holds and the `chmod` that closes it.

```go
// BAD
func initConfig(p string) error {
	return os.WriteFile(p, []byte(sample), 0o644) // the user adds api_key = "..." to it later
}
```

```go
package secretfile

import (
	"errors"
	"os"
	"path/filepath"
)

// Write puts b at p, readable by its owner only, also when a readable p exists:
// b goes into a new file beside p, which os.CreateTemp makes 0600, and that file
// takes p's name once it is whole. A p that is a link is replaced, not followed.
func Write(p string, b []byte) error {
	f, err := os.CreateTemp(filepath.Dir(p), "."+filepath.Base(p)+".*")
	if err != nil {
		return err
	}
	_, err = f.Write(b)
	if err = errors.Join(err, f.Sync(), f.Close()); err == nil {
		err = os.Rename(f.Name(), p)
	}
	if err != nil {
		return errors.Join(err, os.Remove(f.Name()))
	}
	return nil
}
```

```go
// file: secretfile_test.go
package secretfile

import (
	"io"
	"os"
	"path/filepath"
	"testing"
)

func TestWriteTightensAnOldFile(t *testing.T) {
	p := filepath.Join(t.TempDir(), "config.toml")
	if err := os.WriteFile(p, []byte("old"), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(p, 0o644); err != nil { // the file an older release wrote
		t.Fatal(err)
	}
	reader, err := os.Open(p) // another account has the readable file open
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = reader.Close() }()
	if err := Write(p, []byte("api_key = \"k\"\n")); err != nil {
		t.Fatal(err)
	}
	if b, err := io.ReadAll(reader); err != nil || string(b) != "old" {
		t.Errorf("the readable file holds %q (%v), want the old text", b, err)
	}
	fi, err := os.Stat(p)
	if err != nil {
		t.Fatal(err)
	}
	if fi.Mode().Perm() != 0o600 {
		t.Fatalf("mode %v, want 0600", fi.Mode().Perm())
	}
}
```

## Limit what an archive entry unpacks to, and hold a big one's place until its bytes are stored: a limit on the read alone leaves the queue behind it full

**Applies:** go · **Caught by:** none (gosec's G110 sees a decompressing `io.Copy`, not `io.ReadAll`) · **Recorded cases:** 1

An entry's size in the archive says nothing about its size outside it: deflate packs zeros about a thousand to one. So a
read of an entry into memory needs a limit in three places. The size the archive declares is checked before the read; the
bytes that come out are counted again, since the declared size can lie (`archive/zip` on go1.27 ends such an entry
with `zip.ErrFormat` itself; a gzip stream or a tool's pipe does not); and a big entry takes a place that is given back when its bytes are
**let go of**, not when they are read. A worker that reads one, sends it into a buffered channel and gives its place back is
free to read the next while the channel holds the first. When the limit sits in a type's own `Write`, keep its
`bytes.Buffer` in a named field: an embedded one offers `ReadFrom` too, which `io.Copy` prefers, past the limit.

```go
// BAD: no limit, and the place is free again while the bytes wait in the queue
slot <- struct{}{}
b, err := io.ReadAll(r)
<-slot
out <- item{b, err}
```

```go
// Package entries reads the files of a zip within limits.
package entries

import (
	"archive/zip"
	"errors"
	"fmt"
	"io"
)

// ErrTooBig is the error for an entry over the limit.
var ErrTooBig = errors.New("entry over the limit")

// Item is one entry on its way to the writer. The writer calls Done when it
// has let go of Data.
type Item struct {
	Name string
	Data []byte
	Err  error
	Done func()
}

// Reader reads entries of at most Max bytes; those over Big hold the one place
// in Slot (a channel of capacity 1) until their Done.
type Reader struct {
	Max, Big uint64
	Slot     chan struct{}
}

// Read is one entry, with its place still held when it is a big one.
func (r Reader) Read(f *zip.File) Item {
	it := Item{Name: f.Name, Done: func() {}}
	if f.UncompressedSize64 > r.Max {
		it.Err = fmt.Errorf("%s: %w", f.Name, ErrTooBig)
		return it
	}
	if f.UncompressedSize64 > r.Big {
		r.Slot <- struct{}{}
		it.Done = func() { <-r.Slot }
	}
	it.Data, it.Err = r.bytes(f)
	return it
}

// bytes counts what comes out: the declared size can lie.
func (r Reader) bytes(f *zip.File) (_ []byte, err error) {
	rc, err := f.Open()
	if err != nil {
		return nil, err
	}
	defer func() { err = errors.Join(err, rc.Close()) }()
	b, err := io.ReadAll(io.LimitReader(rc, int64(r.Max)+1)) //nolint:gosec // Max is the caller's, far under 1<<63
	if err != nil {
		return nil, err
	}
	if uint64(len(b)) > r.Max {
		return nil, fmt.Errorf("%s: %w", f.Name, ErrTooBig)
	}
	return b, nil
}
```

```go
// file: entries_test.go
package entries

import (
	"archive/zip"
	"bytes"
	"errors"
	"fmt"
	"testing"
)

func zeros(t *testing.T, sizes ...int) []*zip.File {
	t.Helper()
	var buf bytes.Buffer
	w := zip.NewWriter(&buf)
	for i, n := range sizes {
		e, err := w.Create(fmt.Sprintf("%d.png", i))
		if err != nil {
			t.Fatal(err)
		}
		if _, err := e.Write(make([]byte, n)); err != nil {
			t.Fatal(err)
		}
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	r, err := zip.NewReader(bytes.NewReader(buf.Bytes()), int64(buf.Len()))
	if err != nil {
		t.Fatal(err)
	}
	return r.File
}

func TestReadRefusesTheDeclaredAndTheLyingSize(t *testing.T) {
	r := Reader{Max: 1000, Big: 1000, Slot: make(chan struct{}, 1)}
	fs := zeros(t, 1000, 1001, 5000)
	fs[2].UncompressedSize64 = 10 // the archive says 10 bytes
	for i, want := range []error{nil, ErrTooBig} {
		if it := r.Read(fs[i]); !errors.Is(it.Err, want) {
			t.Errorf("%s: %v, want %v", it.Name, it.Err, want)
		}
	}
	if it := r.Read(fs[2]); it.Err == nil || it.Data != nil { // zip.ErrFormat on go1.27
		t.Errorf("%s: %d bytes, err %v, want an error and no bytes", it.Name, len(it.Data), it.Err)
	}
}

// The place is free only after the writer's Done, not once the read returned.
func TestABigEntryHoldsItsPlaceUntilStored(t *testing.T) {
	r := Reader{Max: 1000, Big: 100, Slot: make(chan struct{}, 1)}
	fs := zeros(t, 500, 50)
	big := r.Read(fs[0])
	if big.Err != nil || len(r.Slot) != 1 {
		t.Fatalf("after the read: err %v, places held %d, want 1", big.Err, len(r.Slot))
	}
	small := r.Read(fs[1]) // a small one never waits for the place
	small.Done()
	big.Done()
	if len(r.Slot) != 0 {
		t.Fatalf("after Done: places held %d, want 0", len(r.Slot))
	}
}
```
