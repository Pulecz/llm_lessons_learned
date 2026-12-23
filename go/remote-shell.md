# Go: remote shell

## A probe never throws its errors away: denied is not absent

**Applies:** general · **Recorded cases:** 2

A check that asks "does it exist" has more than two answers: present, absent, denied, and
something else went wrong. `2>/dev/null` and a bare `[ -e ]` fold the last two into "absent",
and the code acting on the answer then creates, rewrites or deletes. Make the probe print one
word per outcome, retry "denied" with the privilege it needs, and turn anything unexpected
into an error that names the path. Match the reason at the end of the tool's message, never
anywhere in it: the message holds the path too, and a folder can be named `No such file`.

```go
// BAD: a directory the user cannot enter makes every file in it "absent"
script := fmt.Sprintf(`[ -e %s ] 2>/dev/null && echo present || echo absent`, path)
```

```go
package probe

import (
	"fmt"
	"strings"
)

// State of one path as the probing user sees it.
type State string

const (
	Present State = "present"
	Absent  State = "absent"
	Denied  State = "denied" // retry with escalation; never read as absent
)

// Script prints one line: present, absent, denied or "error <reason>". Nothing goes to
// /dev/null; LC_ALL=C keeps stat's messages in the words the case matches, and it matches
// them at the end, after the path.
func Script(path string) string {
	quoted := "'" + strings.ReplaceAll(path, "'", `'\''`) + "'"
	return `export LC_ALL=C; P=` + quoted + `
if OUT=$(stat -c %F -- "$P" 2>&1); then
  case $OUT in
    "regular file"|"regular empty file") if [ -r "$P" ]; then echo present; else echo denied; fi ;;
    *) echo "error not a regular file: $OUT" ;;
  esac
else
  case $OUT in
    *": No such file or directory") echo absent ;;
    *": Permission denied") echo denied ;;
    *) echo "error $OUT" ;;
  esac
fi`
}

// Parse turns the script's output into a State; anything else is an error naming the path.
func Parse(path, out string) (State, error) {
	switch line := strings.TrimSpace(out); line {
	case string(Present), string(Absent), string(Denied):
		return State(line), nil
	default:
		return "", fmt.Errorf("probe %s: %q", path, line)
	}
}
```

```go
// file: probe_test.go
package probe

import (
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

func probe(t *testing.T, path string) (State, error) {
	t.Helper()
	out, err := exec.Command("sh", "-c", Script(path)).Output()
	if err != nil {
		t.Fatal(err)
	}
	return Parse(path, string(out))
}

func TestProbe(t *testing.T) {
	if os.Geteuid() == 0 {
		t.Skip("root enters every directory")
	}
	dir := t.TempDir()
	file := filepath.Join(dir, "it's here")
	if err := os.WriteFile(file, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	locked := filepath.Join(dir, "No such file") // the path is in stat's message too
	if err := os.Mkdir(locked, 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(locked, 0); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = os.Chmod(locked, 0o700) })

	for path, want := range map[string]State{
		file:                            Present,
		filepath.Join(dir, "missing"):   Absent,
		filepath.Join(locked, "a.rule"): Denied,
	} {
		if got, err := probe(t, path); err != nil || got != want {
			t.Errorf("%s: got %q, %v; want %q", path, got, err, want)
		}
	}
	if _, err := probe(t, dir); err == nil {
		t.Errorf("%s: a directory must be an error", dir)
	}
}
```

## Test generated shell by running it under `sh` with a fake command, not with canned replies

**Applies:** general · **Recorded cases:** 4

Shell that Go code generates is code: its bugs live in the shell, so a test that stubs the
transport with the answer you expect never meets them. Run the generated script under the
real `sh`, with a fake of the command it calls first on `PATH`, printing what the real one
prints and exiting with its real status. The classic bug it catches: `$(cmd || echo x)`
when `cmd` prints a word and exits non-zero, as `systemctl is-enabled` does for
"disabled" and `is-active` for "inactive"; the substitution then holds both words. Give
that `PATH` only the fakes and the tools the smallest target installs (symlinks to the
real ones), so a tool the dev machine has and the target lacks fails in the test too.

```go
// BAD: for a disabled unit E becomes "disabled unknown"
script := `E=$(systemctl is-enabled ` + unit + ` || echo unknown)`
```

```go
package service

// StateScript prints "<is-enabled> <is-active>" for a validated unit name. systemctl
// prints a word AND exits non-zero for "disabled" and "inactive", so the fallback
// applies only when it printed nothing.
func StateScript(unit string) string {
	return `E=$(systemctl is-enabled ` + unit + `); [ -n "$E" ] || E=unknown
A=$(systemctl is-active ` + unit + `); [ -n "$A" ] || A=unknown
echo "$E $A"`
}
```

```go
// file: service_test.go
package service

import (
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

func TestStateScriptUnderSh(t *testing.T) {
	bin := t.TempDir()
	fake := "#!/bin/sh\ncase $1 in\n  is-enabled) echo disabled; exit 1 ;;\n  is-active) echo active ;;\nesac\n"
	if err := os.WriteFile(filepath.Join(bin, "systemctl"), []byte(fake), 0o755); err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command("sh", "-c", StateScript("upower.service"))
	cmd.Env = append(os.Environ(), "PATH="+bin+":/usr/bin:/bin") // the last PATH wins
	out, err := cmd.Output()
	if err != nil {
		t.Fatal(err)
	}
	if got, want := string(out), "disabled active\n"; got != want {
		t.Fatalf("got %q, want %q", got, want)
	}
}
```

## `mkdir -p` through sudo leaves every new parent root-owned: make the directories as the file's user, a root chown follows the user's links

**Applies:** general · **Recorded cases:** 1

A file written with privilege into a user's directory tree gets its owner set; the
directories `mkdir -p` created on the way do not, and stay root's. The user then cannot
write next to their own file. Make the directories as the user, so they never are root's.
The chown of the new subtree, as root, is right only where root alone can write to the
parents: the user can make `~/.config` a link, and root then creates a directory
where the link points and gives it away. Where the user may not create one, `mkdir` fails;
report that, do not go back to root. Write the file as the user too (`sudo -u "$OWNER" tee
"$P"`), since root follows a link at `$P` as well.

```sh
# BAD: with ~/.config a link, root makes and gives away a directory outside the home
# mkdir -p "$(dirname "$P")"; chown -R "$OWNER" "$TOP"

# GOOD: P: the file, OWNER: the user it belongs to; run with privilege
sudo -u "$OWNER" mkdir -p -- "$(dirname -- "$P")"
```

```sh
# the case, as root in a container; SCRIPT: a file with the lines above
H=$(mktemp -d); OUT=$(mktemp -d); chown "$OWNER" "$H"; chmod 755 "$OUT"
sudo -u "$OWNER" ln -s "$OUT" "$H/.config"
P=$H/.config/sway/config OWNER=$OWNER sh "$SCRIPT" && echo "FAIL: it followed the link"
[ -z "$(ls -A "$OUT")" ] || echo "FAIL: a directory outside the home"
```

## `reset-failed` before restarting a unit: past its start limit a restart is refused

**Applies:** general · **Recorded cases:** 1

A tool that restarts a systemd unit to restore it (after removing an override, after a
test) may meet a unit that already failed several times in a short window. Past
`StartLimitBurst` within `StartLimitIntervalSec`, systemd refuses a plain `restart` and the
unit stays failed. Run `systemctl reset-failed <unit>` first; it flushes the restart rate
counter. Do it in the restore path, where a refused restart would leave the box broken.

```sh
systemctl reset-failed ollama.service
systemctl restart ollama.service
```

## A step that changes two things does the one that can fail first, and its read checks both

**Applies:** general · **Recorded cases:** 1

A remote step that edits a config and downloads what the config points at leaves a half
state when the download fails after the edit. Worse, a read that checks only the edit then
calls the step done, and no later run repairs it. Download into a temporary name first,
replace the config last, rename the download into place, and make the read look at both
halves.

```sh
# BAD: the edit lands, then the download fails
# mv "$conf_new" "$conf"; curl -fsS -o "$db" "$url" || exit 1

# GOOD: the step that can fail runs before anything is replaced
db_new="$db.new"
trap 'rm -f "$db_new"' EXIT
curl -fsS -o "$db_new" "$url" || exit 1
mv "$conf_new" "$conf" && mv "$db_new" "$db"
```

## A failed command's reason can be on stdout: never report its stderr alone

**Applies:** general · **Recorded cases:** 1

Code that runs a command and reports its failure as "exited N: <stderr>" assumes the tool
writes its refusals to stderr. Interactive tools often do not: a question the tool asks goes
to stdout, and run with nothing on stdin it takes the default "no" and exits non-zero with
stderr empty. The report then ends at the colon. Name the refusals you know, show stderr
when there is one, else stdout's last line, and never an empty reason.

```go
// BAD: a refusal on stdout reads "exited 1: "
return fmt.Errorf("pacman exited %d: %s", res.ExitCode, strings.TrimSpace(string(res.Stderr)))
```

```go
package refusal

import "strings"

// holdPkg is the question pacman asks on stdout before it refuses.
const holdPkg = "HoldPkg was found in target list"

// Reason is why a failed command failed, never "": a refusal it knows by
// name, else stderr, else stdout's last line.
func Reason(stdout, stderr string) string {
	if strings.Contains(stdout, holdPkg) {
		return "the set holds a package HoldPkg protects, and pacman never removes one"
	}
	if s := strings.TrimSpace(stderr); s != "" {
		return s
	}
	if lines := strings.Split(strings.TrimSpace(stdout), "\n"); lines[len(lines)-1] != "" {
		return lines[len(lines)-1]
	}
	return "(the command printed nothing)"
}
```

```go
// file: refusal_test.go
package refusal

import (
	"strings"
	"testing"
)

func TestReason(t *testing.T) {
	for _, c := range []struct{ stdout, stderr, want string }{
		{":: HoldPkg was found in target list. Do you want to continue? [y/N] ", "", "HoldPkg protects"},
		{"", "error: target not found: vlc\n", "error: target not found: vlc"},
		{"checking dependencies...\nerror: only on stdout\n", "", "error: only on stdout"},
		{"", "", "printed nothing"},
	} {
		if got := Reason(c.stdout, c.stderr); !strings.Contains(got, c.want) {
			t.Errorf("Reason(%q, %q) = %q, want %q in it", c.stdout, c.stderr, got, c.want)
		}
	}
}
```

## A batch read must answer as the per-name query does: `pacman -Q <name>` also matches what a package provides

**Applies:** general · **Caught by:** none (a manual check while planning) · **Recorded cases:** 1

Replacing one query per name with one listing and a lookup on your side changes the answer
wherever the per-name query resolves something the listing does not show: an alias, a
symlink, a provided name. Before the batch, ask the tool by hand for a name that is not an
entry's own and compare. Then look up the listing first and ask the names it does not hold
the old way, in one more call, so every answer stays what the single query gave.

```go
// BAD: a provided name reads as missing, and the plan installs it
present := strings.Contains(list, "\n"+name+" ")
```

```go
package pkgread

import (
	"fmt"
	"strings"
)

// Split reads `pacman -Q` (every installed package, one "name version" line each) and
// splits names into the versions the list holds and the names to ask alone with
// `pacman -Q <name>`, which also answers through provides (`pacman -Q sh` gives bash).
func Split(list string, names []string) (versions map[string]string, askAlone []string, err error) {
	all := map[string]string{}
	for _, line := range strings.Split(strings.TrimSpace(list), "\n") {
		// a package name holds no ':' (makepkg allows letters, digits and @._+-), so
		// "warning: ..." is never read as a package called "warning:"
		f := strings.Fields(line)
		if len(f) != 2 || strings.Contains(f[0], ":") {
			return nil, nil, fmt.Errorf("pacman -Q printed %q, want \"name version\"", line)
		}
		all[f[0]] = f[1]
	}
	versions = map[string]string{}
	for _, n := range names {
		if v, ok := all[n]; ok {
			versions[n] = v
		} else {
			askAlone = append(askAlone, n)
		}
	}
	return versions, askAlone, nil
}
```

```go
// file: pkgread_test.go
package pkgread

import (
	"strings"
	"testing"
)

func TestSplit(t *testing.T) {
	v, alone, err := Split("bash 5.3.20-1\nhtop 3.4.1-1\n", []string{"bash", "sh", "missing"})
	if err != nil {
		t.Fatal(err)
	}
	if len(v) != 1 || v["bash"] != "5.3.20-1" {
		t.Errorf("versions %v, want bash alone", v)
	}
	if strings.Join(alone, " ") != "sh missing" {
		t.Errorf("ask alone %q, want sh (provided by bash) and missing", alone)
	}
	if _, _, err := Split("warning: something\n", []string{"a"}); err == nil {
		t.Error("a line that is not \"name version\" must be an error")
	}
}
```
