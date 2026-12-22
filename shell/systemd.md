# Shell scripts: systemd

## Test a sandboxed unit by running its own program in it, started and stopped

**Applies:** general · **Seen on:** systemd 262, .NET 10.0.14 · **Recorded cases:** 2

A sandbox test for a unit starts the unit itself: its real unit files, copied under a test name into the user
manager's runtime folder. Then systemd parses them, builds the sandbox, runs the `ExecStartPre=+` lines and starts
the units the main one requires, exactly as it will after the install. The test waits for the program's ready signal
(a port, a log line), then stops the unit and checks systemd's `Result=success`.
- **Helpers are not the program:** probing the helper tools the program calls, under the same properties, shows that
  the helpers work. It says nothing about what the program's runtime needs from the paths the sandbox takes away. A
  runtime can write where the program's own code never does: a lock, a socket, a temp folder.
- **An emulation is not systemd:** copying the unit's `[Service]` lines into a transient unit, and running the `+`
  lines by hand, tests the test's idea of how systemd combines them. Where that idea is wrong, the test passes and
  the unit fails.
- **The stop matters as much as the start:** a crash in shutdown code shows only at stop, as a core dump at every
  logout.

Run the test before the package leaves the machine.

```bash
# BAD: the helpers under the unit's properties pass; the program's runtime never ran there
systemd-run --user --wait --pipe -p ProtectHome=tmpfs -p "BindPaths=-$XDG_RUNTIME_DIR/pulse" pactl info
```

```bash
# BAD: the unit emulated: its properties on a transient unit, its ExecStartPre=+ line run by hand
mkdir -p "$HOME/.config/app"
systemd-run --user --unit=smoke -p ProtectHome=tmpfs -p "TemporaryFileSystem=$XDG_RUNTIME_DIR:mode=0700" app
```

The test copies the unit files and renames every reference between them (`Requires=`, `After=`, `PartOf=`) to the
test names, so the test units never touch the installed ones. It fails loudly if a reference was missed.

```bash
#!/bin/bash
# Start a unit from its real unit files through the user manager, wait until it is ready, stop it,
# and pass only when systemd reports a clean stop. The files are copied under a test name, so systemd
# itself builds the sandbox, runs the ExecStartPre=+ lines and starts the units the main one requires.
# Usage: unit-smoke.sh <ready check, a shell command> <main unit file> [unit files it names]
# The copies go to $XDG_RUNTIME_DIR/systemd/user (gone at logout), are overwritten on every run and
# are never enabled.
set -euo pipefail
ready=$1
shift
dir=$XDG_RUNTIME_DIR/systemd/user
mkdir -p "$dir"
names=() rename=() alternatives=
for file in "$@"; do
  name=$(basename "$file")
  names+=("smoke-$name")
  pattern=${name//./\\.}
  alternatives+=${alternatives:+|}$pattern
  # a unit name is a whole token: after '=' or a space, before a space or the line end
  rename+=(-e "s/(^|[=[:space:]])$pattern([[:space:]]|$)/\\1smoke-$name\\2/g")
done
for file in "$@"; do
  # the commands run twice: a name right after a renamed one lost its leading space to that match
  sed -E "${rename[@]}" "${rename[@]}" "$file" >"$dir/smoke-$(basename "$file")"
done
if grep -E "(^|[=[:space:]])($alternatives)([[:space:]]|$)" "${names[@]/#/$dir/}"; then
  echo "a unit name above was not renamed"
  exit 1
fi
main=${names[0]}
systemctl --user daemon-reload
systemctl --user reset-failed "${names[@]}" 2>/dev/null || true
systemctl --user start --no-block "$main"
ok=no
for _ in $(seq 1 120); do
  if sh -c "$ready"; then ok=yes; break; fi
  [ "$(systemctl --user show "$main" -p ActiveState --value)" = failed ] && break
  sleep 0.5
done
systemctl --user stop "$main" 2>/dev/null || true
result=$(systemctl --user show "$main" -p Result --value)
systemctl --user reset-failed "${names[@]}" 2>/dev/null || true
echo "ready: $ok, stop: $result"
[ "$ok" = yes ] && [ "$result" = success ]
```
