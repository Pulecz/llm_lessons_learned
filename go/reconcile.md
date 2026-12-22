# Go: reconcile

## A file at the path is yours only when its content matches

**Applies:** general · **Recorded cases:** 1

A tool that creates a file and later asks "is my file there" must compare content, not
existence: another declaration, another tool or a hand edit can own the same path. Hash what
you declared, hash what is there, and treat a mismatch as foreign: report it, never remove
or overwrite it as yours. An unreadable file is an error, not "absent".

```go
package window

import (
	"crypto/sha256"
	"encoding/hex"
)

// Kind of a declared path on the host.
type Kind int

const (
	Absent  Kind = iota
	Ours         // the file holds exactly the declared content
	Foreign      // something else is there: another declaration's file, or a hand edit
)

// Classify compares the observed sha256 (hex, "" when the file is absent) with the
// declared content. An unreadable file never reaches here: the probe returns an error.
func Classify(observedSHA256 string, declared []byte) Kind {
	if observedSHA256 == "" {
		return Absent
	}
	sum := sha256.Sum256(declared)
	if observedSHA256 == hex.EncodeToString(sum[:]) {
		return Ours
	}
	return Foreign
}
```

```go
// file: window_test.go
package window

import (
	"crypto/sha256"
	"encoding/hex"
	"testing"
)

func TestClassify(t *testing.T) {
	mine, theirs := []byte("HSA_OVERRIDE_GFX_VERSION=10.3.0\n"), []byte("HSA_OVERRIDE_GFX_VERSION=10.3.1\n")
	sum := sha256.Sum256(theirs)
	if got := Classify(hex.EncodeToString(sum[:]), mine); got != Foreign {
		t.Fatalf("another window's file: got %v, want Foreign", got)
	}
	sum = sha256.Sum256(mine)
	if got := Classify(hex.EncodeToString(sum[:]), mine); got != Ours {
		t.Fatalf("own file: got %v, want Ours", got)
	}
}
```

## Plan, status and verify share one comparison

**Applies:** general · **Recorded cases:** 1

A reconciling tool asks "does the host match the declaration" in several places: plan,
status, and the verify after apply. Give each resource type one comparison function and call
it from all of them. Compare what the observer actually reports (a hash, not the content). A
desired property the observer never reports is a conflict that names it, never a silent
skip (hides drift) and never a permanent difference (drift forever).

```go
package reconcile

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
)

// FileMatches is the only comparison for a file: plan, status and verify all call it.
// Content is compared by hash because observation carries only content_hash.
func FileMatches(desired, observed map[string]string) (bool, error) {
	for key, want := range desired {
		switch key {
		case "content":
			sum := sha256.Sum256([]byte(want))
			if observed["content_hash"] != hex.EncodeToString(sum[:]) {
				return false, nil
			}
		case "mode", "owner", "group":
			got, ok := observed[key]
			if !ok {
				return false, fmt.Errorf("%s is desired but never observed", key)
			}
			if got != want {
				return false, nil
			}
		default:
			return false, fmt.Errorf("%s is desired but never observed", key)
		}
	}
	return true, nil
}
```

```go
// file: reconcile_test.go
package reconcile

import (
	"crypto/sha256"
	"encoding/hex"
	"testing"
)

func TestFileMatches(t *testing.T) {
	sum := sha256.Sum256([]byte("hello\n"))
	observed := map[string]string{"content_hash": hex.EncodeToString(sum[:]), "mode": "0644"}
	if ok, err := FileMatches(map[string]string{"content": "hello\n", "mode": "0644"}, observed); !ok || err != nil {
		t.Fatalf("in sync file: %v, %v", ok, err)
	}
	if _, err := FileMatches(map[string]string{"selinux_label": "x"}, observed); err == nil {
		t.Fatal("an unobserved property must be a conflict")
	}
}
```

## Normalize both sides before comparing: `0644` is `644`

**Applies:** general · **Recorded cases:** 2

Two sources that print the same value differently (a mode as `0644` and `644`, a size in
bytes and in KiB, a path with and without a trailing slash, a query token a person types
two ways) compare unequal as strings. Parse each side into its value and print it one
canonical way at both entry points: where the declaration is loaded (fail loudly on an
invalid value) and where the observation is read (fail on output you cannot parse). Then
read the existing tests: one that asserts the raw form protects the bug, and a table that
writes only one spelling of each input never sees the other.

```go
package mode

import (
	"fmt"
	"strconv"
)

// Normalize parses an octal mode from a policy ("0644") or from stat -c %a ("644") and
// prints it one way, so the two compare equal. Invalid input is an error at load or
// observe time, never a string that silently differs.
func Normalize(s string) (string, error) {
	v, err := strconv.ParseUint(s, 8, 32)
	if err != nil || v > 0o7777 {
		return "", fmt.Errorf("invalid file mode %q", s)
	}
	return fmt.Sprintf("%04o", v), nil
}
```

```go
// file: mode_test.go
package mode

import "testing"

func TestNormalize(t *testing.T) {
	for in, want := range map[string]string{"0644": "0644", "644": "0644", "2755": "2755", "07777": "7777"} {
		if got, err := Normalize(in); err != nil || got != want {
			t.Errorf("Normalize(%q) = %q, %v; want %q", in, got, err, want)
		}
	}
	for _, bad := range []string{"", "0648", "17777", "rw-r--r--"} {
		if _, err := Normalize(bad); err == nil {
			t.Errorf("Normalize(%q) accepted an invalid mode", bad)
		}
	}
}
```

## A map key carries every dimension of identity, the host too

**Applies:** general · **Recorded cases:** 1

When results from many hosts (tenants, accounts) land in one map, the key must include
every dimension that makes two entries different. A key built from what identifies the
thing on one host collides as soon as two hosts declare the same thing, and the last write
silently wins. In Go use a comparable struct as the key: every field takes part, and a new
dimension is a new field the compiler shows at every literal.

```go
// BAD: two hosts that declare pkg:git share one entry
observed[r.Type+":"+r.Identity] = props
```

```go
package observe

// Key addresses one resource on one host.
type Key struct {
	Host     string
	Type     string
	Identity string
}

// Observations holds what each host reported, one entry per host and resource.
type Observations map[Key]map[string]string

// Record stores one host's report for one resource.
func (o Observations) Record(host, typ, identity string, props map[string]string) {
	o[Key{Host: host, Type: typ, Identity: identity}] = props
}
```

## An empty value and a missing key are two declarations: read the map with its second value

**Applies:** general · **Recorded cases:** 1

A declaration held as a map of strings (properties, labels, settings) has three cases per key: absent (it says
nothing), present and empty (it declares emptiness), present with a value. `m[k]` gives "" for the first two. Code
that tests `v != ""` then treats a declared empty value as undeclared, and code that uses `v` unconditionally treats
an undeclared value as a declared empty one: both in one resource is a writer that empties what nobody declared and a
comparer that never checks what was declared empty. In Go read `v, ok := m[k]` wherever "" is a value a user can
declare, and let `ok` decide both the comparison and the write.

```go
// BAD: "" is both "declared empty" and "not declared"
content := props["content"]
if content != "" && observedHash != hash(content) { // a declared empty file is never compared
	return false
}
write(path, content) // a file declared without content is emptied
```

```go
package declared

// Props is a resource's declared properties: an absent key is not
// declared, a key present with "" declares an empty value.
type Props map[string]string

// ContentMatches reports whether observed text satisfies the declaration:
// declared content must equal it, the empty text included; content that is
// not declared matches anything.
func ContentMatches(p Props, observed string) bool {
	want, declared := p["content"]
	return !declared || want == observed
}

// WriteContent is what a writer puts in the file: the declared text, or
// ok false when none is declared, so an existing file keeps its text.
func WriteContent(p Props) (string, bool) {
	text, ok := p["content"]
	return text, ok
}
```

```go
// file: declared_test.go
package declared

import "testing"

func TestContentMatches(t *testing.T) {
	for _, c := range []struct {
		name     string
		p        Props
		observed string
		want     bool
	}{
		{"empty declared, file has text", Props{"content": ""}, "x\n", false},
		{"empty declared, file empty", Props{"content": ""}, "", true},
		{"not declared, any text", Props{"mode": "0600"}, "x\n", true},
	} {
		if got := ContentMatches(c.p, c.observed); got != c.want {
			t.Errorf("%s: got %v, want %v", c.name, got, c.want)
		}
	}
	if _, ok := WriteContent(Props{"mode": "0600"}); ok {
		t.Error("a file declared without content would be written")
	}
}
```
