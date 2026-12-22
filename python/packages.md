# Python: packages

## A run line other repos copy never carries `uv run --no-sync`: the venv outlives a Python update

**Applies:** python · **Seen on:** uv 0.13.5, Arch `python` 3.14.7 to 3.14.8 · **Caught by:** none (a warning on stderr every run) · **Recorded cases:** 2

`--no-sync` tells uv to use the project venv as it is: no lock check, no
rebuild. A run line written into a skill, a README or another repo's handoff
is copied and run for months, so when pacman moves the interpreter the venv
stays on the old one and every caller gets a warning nobody acts on; a minor
bump (3.14 to 3.15) leaves a venv whose interpreter link is gone. Without the
flag uv rebuilds the venv in seconds on the first run after the update, and a
stale build-backend pin surfaces at the same moment instead of months later.
Keep `--no-sync` for a hot loop inside one session, never in a line others copy.
The rebuild restores only the default dependency set: extras and groups a
`uv sync --extra ...` added are gone, and `uv run <tool>` for a tool that only
an extra provided then runs whatever `<tool>` is first on PATH, the system one.
Run tests as `uv run --extra dev pytest` (or `uv run python -m pytest`, which
fails loudly on a missing pytest), never as a bare `uv run pytest`.

## Import a dependency on the system Python before adopting it

**Applies:** python · **Seen on:** Python 3.14 (Arch's since 2026-01-10), cinemagoer 2023.5.1 · **Caught by:** `python -c 'import <module>'` on the system Python before the dependency is added · **Recorded cases:** 1

A library's newest release can be older than the Python you run. Before adding
a dependency, import it on the system Python and look at its last release
date. A last release older than your Python is a decision to make before code
depends on it: pin a commit, fork or replace. Python removes deprecated APIs on
a schedule (3.14 removed `pkgutil.find_loader` and `pkgutil.get_loader`), so a
library that worked last year proves nothing.

```python
# BAD: what cinemagoer 2023.5.1 does at import time
from pkgutil import find_loader
```

```python
import importlib.util
import pkgutil
import sys

assert sys.version_info >= (3, 14)
assert not hasattr(pkgutil, "find_loader")            # removed in 3.14
assert importlib.util.find_spec("json") is not None   # what replaces it
```

## After pacman bumps a library's major version, run every program built on it: a stdio server that dies at import shows only a closed connection

**Applies:** python · **Seen on:** python-mcp 1.30.0 -> 2.3.0 (pacman, 2026-10-27); python-duckdb 1.5.6 -> 2.0.1 (pacman, 2026-11-27); Python 3.14 · **Caught by:** the project's own `python -m pytest` (collection error), when someone ran it; an older reader refusing the file the program wrote · **Recorded cases:** 2

Arch upgrades a Python library across a major version with the rest of the
system, and a `>=1.0` floor in `pyproject.toml` does not stop it. After an
update, read `/var/log/pacman.log` for `python-*` packages whose major version
changed and run the suite of every project that imports one. A program whose
caller sees only a dropped pipe (an MCP stdio server, a language server) gets
its entry point run as well: `python -m <server>` prints the traceback that the
client swallows. A library that writes files (a database engine) can change the
format it writes in the same bump: open one file the program wrote after the
update with the oldest reader that must still open it, and pin the format in
the writer if the readers cannot all move.

```python
import re
from pathlib import Path

# A major-version bump of a python- package in the pacman log.
BUMP = re.compile(r"\[ALPM\] upgraded (python-[\w.+-]+) \((?:\d+:)?(\d+)\.\S* -> (?:\d+:)?(\d+)\.")
for line in Path("/var/log/pacman.log").read_text(errors="replace").splitlines():
    m = BUMP.search(line)
    if m and m[2] != m[3]:
        print(line[1:11], m[1], f"{m[2]} -> {m[3]}")
```

## A package build targets the system Python only: `maturin build -i python`, never `--find-interpreter`

**Applies:** python · **Seen on:** maturin, Arch's python 3.14.6 beside the AUR's python310 3.10.19 · **Caught by:** a `check()` step that finds exactly one wheel in `dist/` · **Recorded cases:** 1

A build step that discovers interpreters builds one artefact per Python on the
host. A clean chroot has one Python, so the PKGBUILD works for its maintainer.
A real machine with a second versioned Python gets two wheels, and the next step
that globs `dist/*.whl` installs both. Name the interpreter the package is for
(`maturin build --release -o dist -i python`), and make the step after the build
fail on more than one wheel.

```sh
# BAD
maturin build --find-interpreter --release -o dist
python -m installer --destdir="$pkgdir" dist/*.whl
```

```sh
# in check() and package(): exactly one wheel, or stop
set -- dist/*.whl
[ "$#" -eq 1 ] || { echo "expected one wheel in dist/, got $#: $*" >&2; exit 1; }
```

## Entry points come from every directory on `sys.path`: isolate a test run from an installed copy with a venv, not `PYTHONPATH`

**Applies:** python · **Seen on:** Python 3.14.7 · **Caught by:** a test that asserts the bare core loads no plugin, run on a host that has the package installed · **Recorded cases:** 3

Putting a fresh build first on `PYTHONPATH` wins imports, and nothing more.
`importlib.metadata.entry_points()` reads every distribution on `sys.path`,
system site-packages included. A plugin, console script or pytest plugin
installed on the host joins the run under test. Test in a venv that does not
see system site-packages (`python -m venv --without-pip`), and hand it pacman's
dependencies one by one if it needs them. The same goes for configuration:
point a test at an empty config directory, never at `/etc`. A development
venv that reads system site-packages, as the pacman lesson above asks, sees an
installed copy of the project too: install the project with
`pip install -e . --config-settings editable_mode=compat`. That puts the tree
on `sys.path` ahead of system site-packages. setuptools' default editable
install hooks in after the path search and loses to the installed copy.

```python
# BAD
env = dict(os.environ, PYTHONPATH=str(build_root))   # imports: the build; entry points: the build and the host
subprocess.run([sys.executable, "-m", "pytest"], env=env, check=True)
```

```python
import os
import pathlib
import subprocess
import sys
import sysconfig
import tempfile
import venv

PROBE = ("import importlib.metadata as m, sys; sys.path.append(sys.argv[1]); "
         "print(sorted(e.name for e in m.entry_points(group='demo.plugins')))")


def plant(directory, module):
    """An installed distribution as pacman leaves it: a module's dist-info."""
    info = directory / f"{module}-1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {module}\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(f"[demo.plugins]\n{module} = {module}:Plugin\n")


def output(*command, **kwargs):
    return subprocess.run(command, capture_output=True, text=True, check=True, **kwargs).stdout.strip()


with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    plant(root / "host", "demo_highlight")      # stands in for system site-packages
    plant(root / "build", "demo_core")          # the wheel under test
    env = dict(os.environ, PYTHONPATH=str(root / "build"))
    found = output(sys.executable, "-c", PROBE, str(root / "host"), env=env)
    assert found == "['demo_core', 'demo_highlight']"       # PYTHONPATH first, both register
    venv.create(root / "venv", with_pip=False)               # no system site-packages
    venv_path = output(str(root / "venv" / "bin" / "python"), "-c", "import sys; print(sys.path)")
    assert sysconfig.get_paths()["purelib"] not in venv_path
```

## Build the wheel you ship and list it: an editable install puts the whole tree on `sys.path`

**Applies:** python · **Seen on:** a hatchling wheel; reproduced with hatchling 1.32.4 · **Caught by:** a test that builds the wheel and compares its top-level names with the packages the docs tell users to import · **Recorded cases:** 1

An editable install (`uv pip install -e .`, `uv sync` of the project itself)
makes the project importable through a `.pth` file that points at the source
tree. Every directory in it imports, whether the wheel's configuration
includes it or not. The author never sees the gap, and the first person to
install a release gets `ModuleNotFoundError`. After changing packaging, build
the wheel and list what is in it. A non-editable install in a clean venv,
run from outside the tree, is the full check.

```python
# BAD
# pyproject.toml: [tool.hatch.build.targets.wheel] packages = ["loop", "recorder"]
# docs: "run pytest protocol/conformance"; it works here only because of the editable .pth
```

```python
import pathlib
import subprocess
import sys
import tempfile
import zipfile

PYPROJECT = """[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "kit"
version = "0.1.0"

[tool.hatch.build.targets.wheel]
packages = {packages}
"""


def wheel_tops(packages):
    """Build the wheel offline with the installed backend; return its top-level names."""
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        for name in ("loop", "protocol"):
            (root / name).mkdir()
            (root / name / "__init__.py").write_text("")
        (root / "pyproject.toml").write_text(PYPROJECT.format(packages=packages))
        subprocess.run([sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", "dist", "."],
                       cwd=root, check=True, capture_output=True)
        wheel = next((root / "dist").glob("*.whl"))
        names = zipfile.ZipFile(wheel).namelist()
        return sorted({n.split("/")[0] for n in names if not n.split("/")[0].endswith(".dist-info")})


assert wheel_tops('["loop"]') == ["loop"]                      # protocol/ is not in what ships
assert wheel_tops('["loop", "protocol"]') == ["loop", "protocol"]
```

## uv locks every extra together: an extra no code imports can hold a shared dependency back for every install

**Applies:** python · **Seen on:** uv 0.13.13, Arch's Python 3.14.10; numpy 2.2.6 held by the extra's cupy-rocm-5-0 13.3.0 · **Caught by:** `uv sync` on the new Python failing to build numpy from source · **Recorded cases:** 1

`uv lock` writes one universal resolution for the project: every extra and every group, used
or not, shares one version of each package. An optional extra's upper bound on a shared
dependency therefore holds back the default install too. `uv lock --upgrade` and `uv lock
--upgrade-package <pkg>` stop at that bound without saying why. When a Python update needs a
newer release (the held one has no wheel for the new interpreter), `uv sync` falls back to
the sdist and fails in its build.

Find the holder before upgrading anything else. `uv tree --invert --package <pkg>` lists
every package that depends on it, with `(extra: <name>)` on the line under a dependent an
extra pulls in. Prove the suspect in a scratch copy of `pyproject.toml`, `uv.lock` and
`.python-version`: lock once as is and once with the extra removed. An extra no module
imports is removed; one that is used and holds the bound decides when the project can move.

```sh
uv tree --invert --package numpy     # a dependent pulled by an extra shows "(extra: <name>)" under it
uv lock --upgrade-package numpy      # in a scratch copy, once as is and once without the extra
```
