# Python: source

## Lint a script before running it: an undefined name fails only when its line runs

**Applies:** python · **Seen on:** ruff 0.17.0 · **Caught by:** `ruff check` (its default rules include F821, undefined name) · **Recorded cases:** 3

Python looks a name up when its line runs, not when the file loads. A typo, a
renamed variable or an import missing from a branch that no test takes is a
`NameError` waiting for that branch. `ruff check` reports every undefined name
(F821) in a second, before anything runs. Run it on every script, one-offs
included, and put it in the project's check over every directory that holds
Python: a `make lint` limited to `src/` and `tests/` never sees `scripts/`.

```sh
ruff check .    # the default rules include F821
```

```python
def report(fmt):
    if fmt == "json":
        return json.dumps({"ok": True})   # json is never imported: fails only here
    return "ok"


assert report("text") == "ok"             # the path a test takes passes
try:
    report("json")
except NameError as error:
    assert "json" in str(error)
else:
    raise AssertionError("an undefined name ran")
```

## Keep ruff and mypy at zero: a backlog hides the error that matters

**Applies:** python · **Seen on:** ruff 0.17.0 (F811 "Redefinition of unused `delete_work`"), mypy strict · **Caught by:** a `make lint` that fails on any finding, run on every commit · **Recorded cases:** 2

A second `def` with the same name in a module silently replaces the first. Only
F811 says so, and among a hundred open findings nobody reads it. The same goes
for mypy: an argument swap is one `arg-type` line among 268. Bring both to zero
once, then fail the check on any new finding, so a real bug is the only line in
the output. A spike or throwaway script inside the repo is linted like the rest:
run the repo's lint before its commit too, and read which table an `exclude`
list sits under before trusting it (`[tool.uv.workspace] exclude` is uv's, not
ruff's).

```python
def delete_work(work_id):            # the audited one: lock, 404, cascade, index
    return {"found": work_id == 1, "locked": True}


def delete_work(work_id):            # noqa: F811 - the shadowing this lesson shows
    return {"deleted": 1}


assert delete_work(2) == {"deleted": 1}   # the first definition is gone, without a warning
```

## A module does nothing consequential at import: no `sys.exit`, no work at module scope

**Applies:** python · **Caught by:** a test that imports every module with a broken environment and expects the import to succeed · **Recorded cases:** 1

Code at module scope runs for every importer, including one that wants a single
constant. If it can exit (`sys.exit`, an uncaught error), importing the module
kills the program that imported it. If it does work (a `main()` call, a network
request, a commit), importing does that work. Keep module scope to definitions.
Compute what may fail inside a function, or record the failure and raise it at
the entry points that need the value.

```python
# BAD
PROJECT = find_project()        # raises SystemExit at import on a bad environment variable
```

```python
import pathlib
import subprocess
import sys
import tempfile

BAD = "import sys\nsys.exit('bad PROJECT')\nKIT_VERSION = '1.0'\n"
GOOD = '''
class ProjectError(Exception):
    pass

def _find():
    raise ProjectError("bad PROJECT")

try:
    PROJECT = _find()
    PROJECT_ERROR = None
except ProjectError as error:
    PROJECT, PROJECT_ERROR = None, error

KIT_VERSION = "1.0"

def require_project():
    if PROJECT_ERROR:
        raise SystemExit(2)
    return PROJECT
'''

with tempfile.TemporaryDirectory() as tmp:
    for name, body in (("bad_paths", BAD), ("good_paths", GOOD)):
        pathlib.Path(tmp, f"{name}.py").write_text(body)
    probe = "import {}; print({}.KIT_VERSION)"
    bad = subprocess.run([sys.executable, "-c", probe.format("bad_paths", "bad_paths")],
                         cwd=tmp, capture_output=True, text=True)
    good = subprocess.run([sys.executable, "-c", probe.format("good_paths", "good_paths")],
                          cwd=tmp, capture_output=True, text=True)
assert bad.returncode == 1 and bad.stdout == ""      # the importer died before its next line
assert good.returncode == 0 and good.stdout == "1.0\n"
```

## A script's exit code is `sys.exit(main())`: a bare `main()` drops every `return 3`

**Applies:** python · **Caught by:** a test that runs the script on a failing input and checks its exit code · **Recorded cases:** 1

A function's `return 3` is a value, not the process's exit status. A script that ends
with a bare `main()` exits 0 whatever `main()` returns, so every early `return <code>`
written for a caller (a stop, a refusal, "not comparable") reaches the shell as success.
End with `sys.exit(main())`: `None` (a plain `return`) is 0, an int is the status.

```python
# BAD
if __name__ == "__main__":
    main()                      # main() returns 3: the process still exits 0
```

```python
import subprocess
import sys

BAD = "def main():\n    return 3\n\nif __name__ == '__main__':\n    main()\n"
GOOD = "import sys\n\ndef main():\n    return 3\n\nif __name__ == '__main__':\n    sys.exit(main())\n"
assert subprocess.run([sys.executable, "-I", "-c", BAD]).returncode == 0
assert subprocess.run([sys.executable, "-I", "-c", GOOD]).returncode == 3
```

## A Typer app called with `standalone_mode=False` returns its exit status: read the return value, and catch Typer's own errors, not Click's

**Applies:** python · **Seen on:** python-typer 0.29.5, python-click 8.5.1 (Arch) · **Caught by:** a test that stops the command with a real SIGINT and checks what the caller reports · **Recorded cases:** 1

A program that calls its own command line in-process (`app(args, standalone_mode=False)`)
expects errors as exceptions. Two of them do not come that way. Ctrl-C inside a command
comes back as the return value 130, and `typer.Exit(3)` as 3; a caller that takes "it
returned" for "it worked" reports a stopped run as finished. And Typer carries a private
copy of Click (`typer._click`), so `except click.ClickException` does not catch a
`typer.BadParameter`; it has no base class in common with the installed Click. Read the
return value (`None` or 0 is success) and catch the error by Typer's class, or by its
`format_message`.

```python
# BAD
try:
    app(args, standalone_mode=False)
except (click.Abort, KeyboardInterrupt):
    report("stopped")           # never reached: Typer returned 130
except click.ClickException as exc:
    report(exc.format_message())  # never reached: it is typer._click's class
else:
    report("done")
```

```python
import signal

import typer

app = typer.Typer()


@app.command()
def stop():
    signal.raise_signal(signal.SIGINT)


@app.command()
def leave():
    raise typer.Exit(3)


@app.command()
def wrong():
    raise typer.BadParameter("no such town")


def run(name: str) -> str:
    try:
        code = app([name], standalone_mode=False) or 0
    except (typer.Abort, KeyboardInterrupt):
        code = 130
    except Exception as exc:
        words = getattr(exc, "format_message", None)
        return f"failed: {words() if words else exc}"
    return {0: "done", 130: "stopped"}.get(code, f"failed with status {code}")


assert run("stop") == "stopped"
assert run("leave") == "failed with status 3"
assert run("wrong") == "failed: Invalid value: no such town"
```

## A system package's broken stub fails mypy in a project that never imports it: skip that module, stubs included

**Applies:** python · **Seen on:** mypy 1.19.1, python-pyqt6 6.12.0-1, python-pillow 13.0.0-1 (Arch, system site-packages) · **Caught by:** `make lint` failing on a path outside the repository · **Recorded cases:** 1

A venv built with system site-packages lets mypy follow imports into whatever
pacman installed. One typed dependency that imports a GUI toolkit is enough:
when an upgrade ships a stub mypy cannot parse, every project's lint goes red
overnight with no change in its own code. Skip the module the project never
uses. `follow_imports = "skip"` alone does not touch `.pyi` files; it needs
`follow_imports_for_stubs = true` in the same override.

```toml
# BAD: mypy still parses PyQt6's .pyi stubs
[[tool.mypy.overrides]]
module = ["PyQt6.*"]
follow_imports = "skip"
```

```toml
# GOOD: skip covers the stubs too
[[tool.mypy.overrides]]
module = ["PyQt6.*"]
follow_imports = "skip"
follow_imports_for_stubs = true
```

## A star import can shadow a builtin: Limnoria's `from supybot.commands import *` replaces `any`, and the call fails with a bare `AssertionError`

**Applies:** python · **Seen on:** limnoria-git 2026.10.18 on Python 3.14 · **Caught by:** none (ruff F403 flags the star import, not the shadowed name) · **Recorded cases:** 1

A star import binds every public name of the module over the builtins of the same name, with
no warning. Limnoria's plugin template starts with `from supybot.commands import *`, and its
`__all__` exports the argument converters `any` and `many` (`supybot/commands.py`, `class
any(context)`): in a plugin, `any(x for x in xs)` builds a converter from a generator and
fails inside it with an `AssertionError` whose message is empty. In a plugin module, call
`builtins.any` or avoid it (a set lookup, a loop); before using a builtin's name in a module
with a star import, check the imported module's `__all__`.

```python
# BAD: in a Limnoria plugin, any is supybot.commands.any, a converter
if not any(ircutils.nickEqual(line.nick, nick) for nick in words):
    continue
```

```python
import builtins

from supybot.commands import *  # noqa: F403, the Limnoria plugin template's import

assert any is not builtins.any
try:
    any(word == 'bob' for word in ['alice', 'bob'])
except AssertionError as error:
    assert str(error) == ''  # nothing in the message says which name went wrong
wanted = {'bob'}
assert 'bob' in wanted
assert builtins.any(word == 'bob' for word in ['alice', 'bob'])
```

## Take flags from both ends of a chat command: `getopt.getopt` and Limnoria's `getopts` stop at the first plain word

**Applies:** python · **Seen on:** limnoria-git 2026.10.18 on Python 3.14 · **Recorded cases:** 1

`getopt.getopt` ends its options at the first argument that is not one; every flag after it
is returned as text, with no error. Limnoria's `getopts` converter calls it. People type a
chat command's flags last ("... --web"), so parse free text yourself: take the known flags
off both ends of the word list and leave the middle alone. `getopt.gnu_getopt` is no way out
for free text: it takes a flag's word from mid-sentence and fails on any unknown word with a
dash. Test the command the way people type it, not the way its help line prints it.

```python
import getopt

words = 'who directed Ran? --web'.split()
assert getopt.getopt(words, '', ['web']) == ([], words)  # no error, no flag

FLAGS = {'--web', '--think'}


def split(words: list[str]) -> tuple[set[str], str]:
    found, first, last = set(), 0, len(words)
    while first < last and words[first] in FLAGS:
        found.add(words[first])
        first += 1
    while last > first and words[last - 1] in FLAGS:
        last -= 1
        found.add(words[last])
    return found, ' '.join(words[first:last])


assert split(words) == ({'--web'}, 'who directed Ran?')
assert split('what does --web do?'.split()) == (set(), 'what does --web do?')
```

## Make a path from the command line absolute before using its name: `Path(".").name` is empty

**Applies:** python · **Seen on:** Arch's Python 3.14.10 · **Caught by:** walking the built package by hand, from inside the directory · **Recorded cases:** 1

A program that names its output after a directory it was given reads `path.name`. For `.` that
is the empty string, for `..` it is `..`, and neither fails: the empty name goes on into the
output paths. `out / f"{name}/page.html"` is then `/page.html`, because a second absolute part
replaces the first; with `..` it is a page beside `out`. Call `os.path.abspath` where the
argument is parsed. It takes `..` out and keeps a symlink's own name: `Path.absolute()` leaves
`..` in, and `.resolve()` puts the target's name in place of the link's. `a/link/..` then means
`a`, not the folder above the link's target. `/` has no name even so: refuse an empty one.

```python
import os
from pathlib import Path


def named(argument: str) -> Path:
    """The directory of a command-line argument, absolute and with a name of its own."""
    path = Path(os.path.abspath(argument))
    if not path.name:
        raise ValueError(f"{argument!r} has no name to call the output after")
    return path


assert Path(".").name == ""
assert Path("/srv/out") / "/page.html" == Path("/page.html")   # what an empty name leads to
assert Path("/srv/a/..").absolute().name == ".."               # absolute() is not enough
assert named(".").name == Path.cwd().name
assert named("/srv/a/..").name == "srv"
for argument in ("/", "//", "/srv/.."):
    try:
        named(argument)
    except ValueError:
        continue
    raise AssertionError(f"{argument} went through without a name")
```
