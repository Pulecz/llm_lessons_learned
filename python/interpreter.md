# Python: interpreter

## The interpreter is `python`, never `python3`

**Applies:** general · **Caught by:** `git grep -n python3 -- ':!CLAUDE.md'` (must print nothing) · **Recorded cases:** 3

Write `python` wherever a command runs Python:
- shebangs (`#!/usr/bin/env python`);
- Makefile recipes and `command -v` checks;
- runbooks, handoffs, commit messages and chat.

On Arch Linux, `python` has been Python 3 since 2010, and `python3` is only a
compatibility name. Supporting a host that has no `python` (Debian, Ubuntu or
RHEL without `python-is-python3`) is a portability decision the project makes
explicitly, in its README. It must never come from habit.

```sh
# BAD
python3 tools/content-eval/contenteval.py measure
```

```sh
python tools/content-eval/contenteval.py measure
```

## Say which Python ran only from the process that ran it: print `sys.version`

**Applies:** general · **Caught by:** a probe child that prints `sys.executable` and `sys.version`; `uv run --verbose` · **Recorded cases:** 1

A directory listing says which interpreters are installed, not which one a run
used: `uv`, a venv, a shebang or a `PATH` entry picks among them. Before naming
the version that ran a test, a build or a script, ask that process: start the
same command with `-c "import sys; print(sys.executable, sys.version)"`, or run
it once under `uv run --verbose`, which prints the interpreter it chose. A
version not measured that way is reported as UNVERIFIED, or not at all.

```python
# BAD: what is installed, not what ran
version = sorted(Path("/usr/bin").glob("python3.*"))[-1].name
```

```python
import subprocess
import sys

PROBE = "import sys; print(sys.executable); print('.'.join(map(str, sys.version_info[:3])))"


def ran_on(cmd):
    """(executable, version) as the command's own interpreter reports them."""
    out = subprocess.run([*cmd, "-c", PROBE], capture_output=True, text=True, check=True,
                         stdin=subprocess.DEVNULL).stdout.split()
    return out[0], out[1]


exe, version = ran_on([sys.executable])
assert exe == sys.executable
assert version == ".".join(map(str, sys.version_info[:3]))
system_exe, system_version = ran_on(["/usr/bin/python"])   # what /usr/bin/python runs today
print(f"this run: {version} ({exe}); /usr/bin/python: {system_version} ({system_exe})")
```
