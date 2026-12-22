# Go: formats

## A file name in a one-entry-per-line file: a line break in it makes a second entry

**Applies:** general · **Recorded cases:** 1

On Linux a file name may hold any byte but `/` and NUL, a newline and a carriage return
included. A file that lists one name per line (a playlist, a manifest, a list handed to
another tool) reads such a name back as two entries, and the second one is whatever the
name's author wrote after the break. Before joining names with `"\n"`, refuse any name that
holds `\n` or `\r`. Then take a path that carries a name whole: a framed or quoted form such
as JSON over an IPC, or one call per item. Test it with a name that holds each byte.

```go
// BAD: a name with "\n" in it is two playlist entries
os.WriteFile(pl, []byte(strings.Join(paths, "\n")+"\n"), 0o600)
```

```go
package playlist

import (
	"errors"
	"os"
	"strings"
)

// ErrLineBreak means an entry would read back as two; the caller then loads item by item
// over the player's IPC, where JSON carries the name whole.
var ErrLineBreak = errors.New("playlist entry holds a line break")

// WriteLines writes one entry per line and refuses an entry holding \n or \r.
func WriteLines(path string, lines []string) error {
	for _, l := range lines {
		if strings.ContainsAny(l, "\n\r") {
			return ErrLineBreak
		}
	}
	return os.WriteFile(path, []byte(strings.Join(lines, "\n")+"\n"), 0o600)
}
```

```go
// file: playlist_test.go
package playlist

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestWriteLinesRefusesALineBreak(t *testing.T) {
	path := filepath.Join(t.TempDir(), "list.pl")
	for _, name := range []string{"a.mp4\nhttp://evil/x", "a.mp4\rhttp://evil/x"} {
		if err := WriteLines(path, []string{"ok.mp4", name}); !errors.Is(err, ErrLineBreak) {
			t.Errorf("%q: got %v, want ErrLineBreak", name, err)
		}
	}
	if _, err := os.Stat(path); !errors.Is(err, os.ErrNotExist) {
		t.Errorf("a refused list must not be written: %v", err)
	}
	if err := WriteLines(path, []string{"a b.mp4", "c.mp4"}); err != nil {
		t.Fatal(err)
	}
}
```

## A token split at its separator can split into nothing: check the count before reading a part

**Applies:** go · **Recorded cases:** 1

A search, a path list or a key:value field is often split at a separator (`|`, `,`, `:`) into
parts, and the first part read as "the kind" or "the key". A token made only of separators,
which a user types without thinking (`a | b`, a space each side of the pipe, so the pipe is a
token of its own), splits into no part at all; `parts[0]` then panics with "index out of range
[0] with length 0". In an HTTP handler the server catches the panic per request, so the page
simply fails and the log fills with stack traces. Check the length before reading any part,
in the function that splits, not only in its callers. Test the parser with odd inputs (only
separators, separators at either end, doubled, a lone quote) sent through every page that
reads it, and fail on a panic and on a server error: the same table also finds the sibling
bug where an empty list builds SQL `IN ()`.

```go
// BAD: reads the first part of whatever the split returned
parts := alternatives(tok)
kind := prefixKind(parts[0])
```

```go
package search

import "strings"

// alternatives are a token's parts at its pipes, empty parts dropped: "|"
// and "||" have none.
func alternatives(tok string) []string {
	var out []string
	for _, p := range strings.Split(tok, "|") {
		if p != "" {
			out = append(out, p)
		}
	}
	return out
}

// TokenKind is the one kind a token's first part names, "" when it has no
// part or names none.
func TokenKind(tok string) string {
	parts := alternatives(tok)
	if len(parts) == 0 {
		return ""
	}
	if strings.HasPrefix(parts[0], "codec:") {
		return "video"
	}
	return ""
}
```

```go
// file: search_test.go
package search

import "testing"

func TestTokenKindOddInputs(t *testing.T) {
	for _, tok := range []string{"|", "||", "-|", "|a", "a|", "", "codec:hevc|av1"} {
		func() {
			defer func() {
				if r := recover(); r != nil {
					t.Errorf("%q panicked: %v", tok, r)
				}
			}()
			TokenKind(tok)
		}()
	}
	if got := TokenKind("codec:hevc|av1"); got != "video" {
		t.Errorf("codec:hevc|av1 = %q, want video", got)
	}
}
```
