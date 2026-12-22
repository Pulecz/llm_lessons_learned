# Go: files

## A file that holds a secret is created 0600, and a rewrite chmods it: `os.WriteFile` keeps an old file's mode

**Applies:** go · **Caught by:** gosec (G306, the create mode only) · **Recorded cases:** 1

`os.WriteFile(p, b, perm)` uses `perm` only when it creates `p`; over an existing file it truncates and writes,
and the old mode stays. A config, token or key file written `0o644` is readable by every account on the
machine, and a later fix to `0o600` changes nothing for the files already out there. Write a file that holds or
will hold a secret with `0o600`, call `os.Chmod(p, 0o600)` after writing over one, and for a file the user edits
by hand (which the program must not chmod behind their back) say at load which keys it holds and the `chmod`
that closes it.

```go
// BAD
func initConfig(p string) error {
	return os.WriteFile(p, []byte(sample), 0o644) // the user adds api_key = "..." to it later
}
```

```go
package secretfile

import "os"

// Write writes b to p readable by its owner only, also when p already exists:
// os.WriteFile's mode applies only when it creates the file.
func Write(p string, b []byte) error {
	if err := os.WriteFile(p, b, 0o600); err != nil {
		return err
	}
	return os.Chmod(p, 0o600)
}
```

```go
// file: secretfile_test.go
package secretfile

import (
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
	if err := Write(p, []byte("api_key = \"k\"\n")); err != nil {
		t.Fatal(err)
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
