# Python: ingest

## A timestamp computed at fetch time is not a record's key

**Applies:** general · **Caught by:** a test that imports the same source twice and expects no new rows · **Recorded cases:** 1

If a record's time is derived from when you fetched it (download start minus
an offset the source reports), it moves with every fetch. A unique key on it,
`INSERT OR IGNORE` or `ON CONFLICT DO NOTHING`, then stores every re-import
again. Key on what the source itself fixes, or match within a tolerance below
half the record spacing.

```python
# BAD
db.execute("CREATE TABLE log (ts INTEGER PRIMARY KEY, w REAL)")
db.executemany("INSERT OR IGNORE INTO log VALUES (?, ?)", rows)   # ts = fetch start + offset
```

```python
import sqlite3

SAME_ROW_S = 449          # half the 900-s log interval

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE log (ts INTEGER, w REAL)")


def add(rows):
    """Insert rows not stored yet; a row within SAME_ROW_S of a stored one is that row."""
    cur = db.executemany(
        "INSERT INTO log SELECT ?, ? WHERE NOT EXISTS"
        " (SELECT 1 FROM log WHERE ts BETWEEN ? AND ?)",
        [(ts, w, ts - SAME_ROW_S, ts + SAME_ROW_S) for ts, w in rows])
    return cur.rowcount


first = [(1_000_000 + 900 * i, 100.0) for i in range(4)]
again = [(ts + 1, w) for ts, w in first]       # same rows, download started 1 s later
assert add(first) == 4
assert add(again) == 0
```

## Check a download is complete before importing it or marking it done

**Applies:** general · **Caught by:** a test fed a truncated reply · **Recorded cases:** 1

A 200 response with a well-formed body can still be cut short. Before you
import it, test a property the whole payload must have: the span it covers, a
row count, Content-Length or a trailer. Retry once, then fail loudly. Record a
job as done only from the stored data (for example, "the stored log spans a
day"), never from the fact that an attempt ran.

```python
# BAD
rows = parse(get(url))
store.add(rows)
store.set_meta("backfilled_on", today)   # done, whatever arrived
```

```python
import datetime

FULL_SPAN = datetime.timedelta(days=1)   # the source keeps ~105 days of rows


def is_partial(rows, fetched_at):
    return not rows or min(rows) > fetched_at - FULL_SPAN


def fetch_full(download, now):
    """Download, once more if the reply is cut short, then fail: never import it."""
    for _ in range(2):
        fetched_at = now()
        rows = download()
        if not is_partial(rows, fetched_at):
            return rows
    raise ValueError(f"partial download ({len(rows)} rows)")


t = datetime.datetime(2026, 10, 10, 22, 26)
replies = iter([[t], [t - datetime.timedelta(days=d) for d in range(105)]])
assert len(fetch_full(lambda: next(replies), lambda: t)) == 105   # header + newest row, then full
```

## Catch `RecursionError` too when parsing untrusted TOML or JSON

**Applies:** python · **Seen on:** Python 3.14.8 (`tomllib` from 498 levels, `json` from 52,114) · **Caught by:** a test that feeds the parser 1,000 bytes of nested brackets · **Recorded cases:** 2

`tomllib` and `json` parse nesting by recursion, and too deep a document
raises `RecursionError`, not `TOMLDecodeError` or `JSONDecodeError`. `tomllib`
gives up at about 500 levels, a 1,000-byte document, and sooner from a deep
stack. `json`'s C scanner lasts to about 52,000 levels, 100 KB. A size cap
does not stop the first. Where the input comes from someone else and a bad
file must degrade, never crash, catch `RecursionError` and `ValueError`: the
parsers' own errors are `ValueError`s, and a number of more than 4,300 digits
raises a plain one. JSON's top level may also be a list or a number: check for
a dict.

```python
# BAD
try:
    data = tomllib.loads(text)
except tomllib.TOMLDecodeError as exc:
    _warn(f"malformed, using defaults: {exc}")
```

```python
import json
import sys
import tomllib


def parse_pushed(text, loads=tomllib.loads):
    """Untrusted text to a dict: malformed, too deep or no dict warns and gives {}, never raises."""
    try:
        data = loads(text)
        if not isinstance(data, dict):
            raise ValueError("the top level is no dict")
        return data
    except (ValueError, RecursionError) as exc:  # TOMLDecodeError and JSONDecodeError are ValueErrors
        print(f"ignored, using defaults: {type(exc).__name__}", file=sys.stderr)
        return {}


assert parse_pushed("a = 1") == {"a": 1}
assert parse_pushed("not = = toml") == {}
assert parse_pushed("a = " + "[" * 498 + "]" * 498) == {}          # 1,000 bytes
deep_json = "[" * 60_000 + "]" * 60_000                              # 120 KB
assert parse_pushed(deep_json, json.loads) == {}
assert parse_pushed("a = " + "9" * 4301) == {}                      # a plain ValueError out of int()
assert parse_pushed('{"a": ' + "9" * 4301 + "}", json.loads) == {}
assert parse_pushed("[1]", json.loads) == {}                        # valid JSON, no dict
```

## Check the shape of each element an outside API returns: a one-item list may arrive as an object, a separator as a string

**Applies:** general · **Seen on:** the Last.fm and Discogs JSON APIs · **Caught by:** a test per connector with a one-item response and a mixed list, taken from a real reply · **Recorded cases:** 2

JSON converted from XML, and APIs that grew by hand, do not keep a list a
list. Last.fm returns one track as a bare object where several are a list, and
Discogs puts string separators between the dicts of an artist list. A language
model asked for a JSON list may return a string, and a string slices and
iterates as characters. Code that
iterates and indexes (`for t in tracks: t["name"]`) crashes on the first such
reply, or iterates over a dict's keys. Normalize at the edge: wrap a lone
object in a list, and skip or record elements that are not the shape you
expect.

```python
# BAD
names = [track["name"] for track in reply["album"]["tracks"]["track"]]
ideas = (reply.get("content_ideas") or [])[:3]      # a string gives three characters
```

```python
def as_list(value):
    """A JSON field that should be a list: a lone object becomes a one-item list."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def track_names(reply):
    tracks = as_list(reply.get("album", {}).get("tracks", {}).get("track"))
    return [t["name"] for t in tracks if isinstance(t, dict) and "name" in t]


one = {"album": {"tracks": {"track": {"name": "Intro"}}}}
many = {"album": {"tracks": {"track": [{"name": "A"}, " - ", {"name": "B"}]}}}
assert track_names(one) == ["Intro"]
assert track_names(many) == ["A", "B"]
assert track_names({"album": {}}) == []
assert track_names({"album": {"tracks": {"track": "Intro, Outro"}}}) == []   # a string, not three tracks
assert ("ideas" or [])[:3] == "ide"                                        # the trap itself
```

## A value read from JSON is a `str`: convert it to the type the code compares with, at the parser

**Applies:** python · **Caught by:** a run from a saved config whose result lacked the feature, then parsing that config with the installed module · **Recorded cases:** 1

`Path("@") == "@"` is `False`, and so is any comparison of a `Path` with the
string it was made from; Python raises nothing. A field typed `Path | str`
invites the trap: the menu path builds a `Path`, the config-file path stores
the JSON string, and a check written against the first silently fails for the
second. Convert at the edge (`__post_init__`, or the parser) so the field holds
one type, and test the config-file path, not only the interactive one.

```python
# BAD: the parser keeps the JSON string; the check compares with a Path
mods.append(cls(entry['name'], mountpoint))      # name: Path | str
...
return self.name == Path('@') and self.is_root()  # never True for a parsed '@'
```

```python
from dataclasses import dataclass
from pathlib import Path

assert Path("@") != "@"          # the trap: no error, just unequal
assert Path("@") == Path("@")


@dataclass
class Subvolume:
    name: Path
    mountpoint: Path | None = None

    def __post_init__(self) -> None:
        self.name = Path(self.name)  # one type, whichever path built it
        if self.mountpoint is not None:
            self.mountpoint = Path(self.mountpoint)

    def is_default_root(self) -> bool:
        return self.name == Path("@") and self.mountpoint == Path("/")


entry = {"name": "@", "mountpoint": "/"}                    # as read from JSON
assert Subvolume(entry["name"], entry["mountpoint"]).is_default_root()
assert Subvolume(Path("@"), Path("/")).is_default_root()    # as the menu builds it
```

## Split a line-oriented file on `\n`: `str.splitlines()` also breaks at 0x1C to 0x1E, 0x85 and the Unicode separators

**Applies:** python · **Caught by:** counting the same file two ways · **Recorded cases:** 3

`str.splitlines()` does not mean "split on newline". It splits at every
character Unicode treats as a line boundary: LF, CR and CRLF, but also 0x0B,
0x0C, 0x1C, 0x1D, 0x1E, 0x85, U+2028 and U+2029. A format whose records end in
LF and whose payload may hold any other byte (a chat log, a CSV cell, a tool's
output) is cut inside a record. Split on the terminator the format defines:
`text.removesuffix("\n").split("\n")`, or iterate the open file, which
universal-newline mode splits at LF, CR and CRLF only. `bytes.splitlines()`
is the narrow one (CR and LF only), so the two disagree on the same file.

```python
# BAD
for raw in path.read_text(encoding="utf-8").splitlines():
    parse(raw)
```

```python
ITALIC = "\x1d"
day = f"[09:00:00] <a> this is {ITALIC}really{ITALIC} odd\n[09:00:05] <b> ok\n"

assert len(day.splitlines()) == 4                      # cut inside the first message
lines = day.removesuffix("\n").split("\n")
assert len(lines) == 2 and lines[0].count(ITALIC) == 2
assert len(day.encode().splitlines()) == 2             # bytes: CR and LF only

BOUNDARIES = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
assert all(len(f"a{c}b".splitlines()) == 2 for c in BOUNDARIES)
assert len("a\x1fb".splitlines()) == 1                 # 0x1F, IRC underline, is none
```

## An edit script keeps a file's line endings: read and write with `newline=""`

**Applies:** python · **Caught by:** `git diff --stat` before the commit · **Recorded cases:** 1

A text-mode `open()` reads with universal newlines: every `\r\n` becomes `\n`
on the way in, and the write puts `\n` back, so a small edit script that
reads a file, replaces one string and writes it again turns a whole CRLF file
into LF. The edit is right and the diff is the whole file. Vendored code and
Windows-born files keep CRLF on purpose, and a tool that refuses an edited
vendored copy, or a reviewer, then sees every line changed. Open both ends
with `newline=""` (no translation either way), or edit bytes; and read the
diff's size before committing an edit to a file the script did not write.

```python
# BAD
s = open(path).read()
open(path, "w").write(s.replace(old, new))
```

```python
import os, tempfile

fd, path = tempfile.mkstemp()
os.write(fd, b"fn a() {}\r\nfn b() {}\r\n")
os.close(fd)

with open(path) as f:                       # universal newlines: CRLF read as LF
    assert "\r" not in f.read()

with open(path, newline="") as f:           # no translation
    s = f.read()
with open(path, "w", newline="") as f:
    f.write(s.replace("fn b", "fn c"))
with open(path, "rb") as f:
    assert f.read() == b"fn a() {}\r\nfn c() {}\r\n"
os.remove(path)
```

## Check a parsed boolean with a strict `bool` and `is`: `Literal[False]` takes 0 and 0.0, strict or not

**Applies:** python · **Seen on:** pydantic 2.14.2, Python 3.14.10 · **Caught by:** a probe that sends every wrong value of a field and counts what the server behind forwarded · **Recorded cases:** 1

In Python `0 == False`, `0.0 == False` and `1 == True`, and they hash alike, so
every check built on equality or on a set or dict lookup takes the number for
the boolean: `value == False`, `value in (False,)`, `{False: ...}[0]`, and
pydantic's `Literal[False]`, in strict mode too. A field that must be the JSON
literal `false` is typed `bool` in a strict model (strict `bool` refuses 0, 0.0
and `"false"`) and then compared with `is False`. The same holds for
`Literal[True]` and 1, and for `Literal[0]` and `False`.

```python
# BAD
class ChatBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    stream: Literal[False]          # {"stream": 0} and {"stream": 0.0} pass
```

```python
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError


class Loose(BaseModel):
    model_config = ConfigDict(strict=True)
    stream: Literal[False]


class Tight(BaseModel):
    model_config = ConfigDict(strict=True)
    stream: bool


def refused(model, value) -> bool:
    try:
        return model.model_validate({"stream": value}).stream is not False
    except ValidationError:
        return True


assert not refused(Loose, 0) and not refused(Loose, 0.0)      # the trap
assert all(refused(Tight, v) for v in (0, 0.0, "false", None, True))
assert not refused(Tight, False)
assert 0 == False and 0 in (False,) and {False: "x"}[0] == "x"  # noqa: E712
```

## A tar member copied with a new size drops its PAX `size` record: the record wins on read, and `tarfile` stops short without an error

**Applies:** python · **Seen on:** Python 3.14.9 (system, pacman); reproduced on 3.14.10 · **Caught by:** a read-back count of the copy · **Recorded cases:** 1

A PAX tar member can carry `key=value` records ahead of its header, and a reader takes
a `size` record over the header's size field. `tarfile` hands the records back on
`TarInfo.pax_headers` and writes them out again as given. So a copy that changes a
member's body and sets `info.size` must drop (or rewrite) `pax_headers["size"]`.
Otherwise the reader takes the old length, parses the next header from mid-body, and ends the archive there
with no exception. Then read the copy back and compare its members with the source's.

```python
# BAD: the edited member keeps its stale PAX size record
info.size = len(body)
new.addfile(info, io.BytesIO(body))
```

```python
import io
import tarfile


def build(members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, body in members:
            info = tarfile.TarInfo(name)
            info.size = len(body)
            info.pax_headers = {"size": str(len(body))}
            tar.addfile(info, io.BytesIO(body))
    return out.getvalue()


def members(data):
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isreg()}


def edit(data, name, change):
    """Copy a tar archive with one member's body changed; the copy is read back and compared."""
    out = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(data)) as old, \
            tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as new:
        for info in old.getmembers():
            body = old.extractfile(info).read() if info.isreg() else None
            if info.name == name:
                body = change(body)
                info.size = len(body)
                info.pax_headers.pop("size", None)   # the record wins over info.size on read
            new.addfile(info, io.BytesIO(body) if body is not None else None)
    before, after = members(data), members(out.getvalue())
    if after.keys() != before.keys() or after[name] != change(before[name]):
        raise RuntimeError(f"the copy did not read back whole: {len(before)} members before, {len(after)} after")
    return out.getvalue()


src = build([("pkg/__init__.py", b"x = 1\n"), ("pkg/a.py", b"a = 2\n"), ("pkg/b.py", b"b = 3\n")])
copy = edit(src, "pkg/__init__.py", lambda body: body + b"#" * 600 + b"\n")
assert sorted(members(copy)) == ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]
print("ok", len(members(copy)["pkg/__init__.py"]))
```

## `tarfile` stops an extract at a FIFO or device member with the members before it already on disk

**Applies:** python · **Seen on:** Python 3.14.10 (system, pacman), GNU tar 1.35 · **Caught by:** the run itself (the fetch raised) · **Recorded cases:** 1

`TarFile.extractall` with the `data` filter (the default from Python 3.14) refuses a FIFO, a character device or a
block device with `tarfile.SpecialFileError`. It extracts member by member, so the members ahead of the special one
are already written and the ones after it never come: a half-copied tree and an exception. GNU tar archives a FIFO as
a member (a socket it skips itself, "socket ignored"), so a tar of a program's output dir carries any FIFO the program
left there. Where such files hold no data, pass `members=` without them and say how many were skipped; never drop
them silently, and never turn the filter off to get past it.

```python
# BAD: one FIFO in the dir loses every member after it
with tarfile.open(fileobj=io.BytesIO(data)) as tar:
    tar.extractall(dest, filter="data")
```

```python
import io
import os
import tarfile
import tempfile


def archive():
    """A tar as GNU tar makes it of a dir holding a file, a FIFO, then another file."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        for name in ("a.txt", "m.fifo", "z.txt"):
            info = tarfile.TarInfo(name)
            if name.endswith(".fifo"):
                info.type = tarfile.FIFOTYPE
                tar.addfile(info)
            else:
                body = name.encode()
                info.size = len(body)
                tar.addfile(info, io.BytesIO(body))
    return out.getvalue()


def extract(data, dest):
    """Extract every member but FIFOs and devices (they hold no data); return how many were skipped."""
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        members = tar.getmembers()
        keep = [m for m in members if not (m.isfifo() or m.ischr() or m.isblk())]
        tar.extractall(dest, members=keep, filter="data")
    return len(members) - len(keep)


with tempfile.TemporaryDirectory() as d:
    bad, good = os.path.join(d, "bad"), os.path.join(d, "good")
    try:
        with tarfile.open(fileobj=io.BytesIO(archive())) as tar:
            tar.extractall(bad)  # no filter given: "data" is the default from Python 3.14
        raise AssertionError("the FIFO was extracted")
    except tarfile.SpecialFileError as e:
        print("refused:", e, "| on disk:", sorted(os.listdir(bad)))  # a.txt only: z.txt never came
    skipped = extract(archive(), good)
    print("skipped", skipped, "| on disk:", sorted(os.listdir(good)))
    assert skipped == 1 and sorted(os.listdir(good)) == ["a.txt", "z.txt"]
```

## Print every field of an untrusted record through one cleaner: a listing and a detail view drift apart

**Applies:** general · **Caught by:** a property-based fuzzer over the whole record · **Recorded cases:** 1

A tool that shows records it does not trust in a terminal (files another process wrote, a
spool, rows from the network) usually has two views: a one-line listing and a detail view.
Each picks its fields and formats them, and each must strip control characters (ESC, the
C1 CSI, bidi overrides) before printing, or a field rewrites the terminal. Written field by
field, the two views drift apart: a field cleaned in one is printed raw in the other. Build
the printed form of a record once, every field through the same cleaner, and let both views
format from it. The names of the fields are the stranger's too: print a fixed list of fields,
so one that is not on it is not shown. Test with a record whose every field is hostile, not
only the fields a person types.

```python
# BAD
def list_line(rec):
    return f"{one_line(rec['title'])}  {rec['time']}"   # the time printed raw
```

```python
import re

# with the lone surrogates: print() raises UnicodeEncodeError on one
_CONTROLS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]")
FIELDS = ("title", "time", "remote")  # your names: a record's own keys are as hostile as its values


def one_line(text: str) -> str:
    return " ".join(_CONTROLS.sub("", text).split())


def shown(rec: dict[str, str]) -> dict[str, str]:
    """The printed form of a record: the known fields, each cleaned once, for every view."""
    return {key: one_line(rec.get(key, "")) for key in FIELDS}


def list_line(rec: dict[str, str]) -> str:
    s = shown(rec)
    return f"{s['title']}  {s['time']}"


def show_text(rec: dict[str, str]) -> str:
    return "".join(f"{key}: {value}\n" for key, value in shown(rec).items())


bad = "x\x1b]0;owned\x07\x00\r\u202e\x9b2J\ud800"
hostile = {key: bad for key in ("title", "time", "remote", bad)}  # in a key as well
for text in (list_line(hostile), show_text(hostile)):
    assert not _CONTROLS.search(text), ascii(text)
    text.encode()  # what print() does
assert list_line(hostile) == "x]0;owned2J  x]0;owned2J"
```

## An API client's default retries are a choice: turn them off where the failure repeats

**Applies:** python · **Seen on:** openai 3.2.0 (pip) and 3.11.0 (python-openai 3.11.0-1), Python 3.14 · **Caught by:** a test that counts requests at a fake server · **Recorded cases:** 1

SDK clients for HTTP APIs retry on their own. `openai.OpenAI` retries a
connection error, 408, 409, 429 and every 5xx twice, with backoff
(`DEFAULT_MAX_RETRIES = 2`), and the caller sees one exception at the end.
Against a local server whose failure repeats on the same input (an ollama
runner that loses the GPU on a long prompt), that triples the wait before the
same error. Set `max_retries` on purpose, and test through the real client
against a fake server that counts requests: a faked client object never shows
the library's own retries.

```python
# BAD: three tries per call, the error only after the last
client = openai.OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="ollama")
```

```python
import openai

# a local runner's failure repeats on the same prompt: fail once, report, let the caller decide
client = openai.OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="ollama",
                       timeout=120.0, max_retries=0)
assert client.max_retries == 0
```

## Map an HTTP client's failures below HTTP to your error, not only its status codes

**Applies:** python · **Seen on:** httpx 0.28.1, Python 3.14 · **Caught by:** a test through the real client over an `httpx.MockTransport` whose handler raises · **Recorded cases:** 1

A wrapper that turns error responses into its own exception still lets the
library's own failures through: a refused, dropped or timed-out connection, and
a body that is not JSON (`ValueError` from `resp.json()`). Callers that catch only
the wrapper's exception then crash on the very outage they were written for.
Wrap the send once (`httpx.RequestError` covers connect, protocol, timeout and
redirect failures) and the JSON decode once. Test it through the real client
with a transport that raises: a fake client that raises the wrapper's error
itself skips the mapping it claims to test.

```python
# BAD: only status codes are mapped; a dropped connection escapes as httpx's own error
resp = self._http.get(path)
if resp.is_error:
    raise ApiError(resp.text, resp.status_code)
return resp.json()
```

```python
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class Client:
    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(base_url=base_url, transport=transport)

    def get_json(self, path: str) -> Any:
        try:
            resp = self._http.get(path)
        except httpx.RequestError as e:  # refused, dropped, timed out, too many redirects
            raise ApiError(f"unreachable: {type(e).__name__}") from e
        if resp.is_error:
            raise ApiError(resp.text, resp.status_code)
        try:
            return resp.json()
        except ValueError as e:  # a proxy's HTML page
            raise ApiError(f"answered {resp.status_code} without JSON", resp.status_code) from e


def drop(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("Server disconnected without sending a response.")


try:
    Client("http://api.test", transport=httpx.MockTransport(drop)).get_json("/x")
except ApiError as e:
    print(e)  # unreachable: RemoteProtocolError
```

## Send your own User-Agent from an HTTP client: bad-bot lists close the library's default

**Applies:** general · **Seen on:** httpx 0.28.1 (`python-httpx/0.28.1`) · **Recorded cases:** 1

An HTTP library names itself when you do not: httpx sends `python-httpx/<version>`,
requests `python-requests/<version>`, Go's net/http `Go-http-client/1.1`. Scanners
use the same libraries, so web servers' bad-bot lists match exactly these strings,
and nginx setups often answer them with `return 444`: the connection closes with
no response, which reads like a network fault, not a refusal. Set a user agent
that names your program and its version on every client, pin it in a test (and
that it does not contain the library's name), and try the library's default
against the real server before the first deploy.

```python
# BAD: httpx names the request "python-httpx/<version>"
client = httpx.Client(base_url=base_url)
```

```python
import httpx

# in the package: f"app-client/{importlib.metadata.version('app-client')}"
USER_AGENT = "app-client/0.2.0"

client = httpx.Client(headers={"User-Agent": USER_AGENT})
agent = client.headers["user-agent"]
assert agent.startswith("app-client/") and "httpx" not in agent.lower()
print(agent)
```

## Hash a parsed record in a canonical form, never the producer's bytes: an export can write the same record's keys in another order each time

**Applies:** general · **Seen on:** MusicBrainz JSON dumps 20261028, 20261202 and 20261205; Python 3.14.10, orjson 3.13.0 (pacman) · **Caught by:** a consumer's first month-over-month comparison, which found every record changed · **Recorded cases:** 1

A change-detection hash over the raw line or file of an export assumes the
producer writes an unchanged record byte for byte the same next time. A
producer that serializes a hash map without sorting (Perl's hashes, older
Python dicts, many ORMs) writes each object's keys in a new order on every run,
so the hash changes for every record every time, and a consumer that re-reads
"what changed" re-reads everything. Hash the parsed record re-serialized with
sorted keys and fixed separators. Sorted keys fix key order only: an array the
producer fills without an `ORDER BY` can reorder too, so compare two real
exports of the same records before trusting the hash, and decide per array
whether its order is data. Encode with `surrogatepass`: a JSON string may hold a
lone surrogate (`"\ud800"`), and plain `.encode()` stops the import on it with
`UnicodeEncodeError`.

```python
# BAD: the bytes as the producer wrote them
content_hash = zlib.crc32(line)
```

```python
import json
import zlib


def content_hash(record: dict) -> int:
    """CRC-32 of the record with sorted keys and fixed separators."""
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return zlib.crc32(text.encode("utf-8", "surrogatepass"))


a = json.loads(b'{"id": 1, "name": "x", "life-span": {"begin": "1990", "end": null}}')
b = json.loads(b'{"life-span": {"end": null, "begin": "1990"}, "name": "x", "id": 1}')
assert zlib.crc32(json.dumps(a).encode()) != zlib.crc32(json.dumps(b).encode())
assert content_hash(a) == content_hash(b)
assert content_hash(a) != content_hash({**a, "name": "y"})
assert content_hash(json.loads(r'{"name": "\ud800"}')) != content_hash({"name": ""})  # a lone surrogate
```

## A faster JSON parser refuses lines the standard library reads: fall back per line and count it

**Applies:** python · **Seen on:** orjson 3.13.0 · **Caught by:** an audit, with a raw line as the repro · **Recorded cases:** 1

orjson refuses a lone surrogate escape (`"\ud800"`: "no low surrogate in string") and a
number beyond a double (`1e400`: "number is infinity when parsed as double"); `json.loads`
reads both. Swapping parsers for speed silently drops such lines where the old code kept them.
Catch `orjson.JSONDecodeError`, read the line with `json.loads`, count those lines in the
run's summary, and skip only what neither reads. Anything derived from the bytes (a hash) is
computed in the same form by the standard library (`json.dumps(sort_keys=True,
separators=(",", ":"), ensure_ascii=False).encode("utf-8", "surrogatepass")`). Keep the
`yield` outside the `try`, or the caller's errors are taken for parse errors.

## Read a 4xx by its code, not its range: 401, 403, 408 and 429 say nothing about what was asked for

**Applies:** general · **Seen on:** httpx 0.28.1, Python 3.14 · **Recorded cases:** 1

A batch job that asks a server about many items often reads "any 4xx" as "the
server turned this item down" and records it per item. Four codes are not about
the item: 401 and 403 (the job's key is wrong, so every item will fail the same
way), 408 (a timeout) and 429 (a rate limit, often a proxy's HTML page rather
than the server's own answer). Recorded per item, they fill the output with
hundreds of identical false refusals, or with a proxy page. Name the codes that
stop the run and treat only the rest of the 4xx as a refusal; test each of the
four through the job, not only a one-word 422.

```python
# BAD: every 4xx is "the server refused this id", written per id
if 400 <= error.status_code < 500:
    return f"refused: {error}"
raise error
```

```python
NOT_ABOUT_THE_ITEM = {401, 403, 408, 429}  # bad key, forbidden, timeout, rate limit


def refused(status: int | None) -> bool:
    """True only when the server turned this item down; the rest stop the run."""
    return status is not None and 400 <= status < 500 and status not in NOT_ABOUT_THE_ITEM


assert refused(404) and refused(422)
assert not any(refused(code) for code in (401, 403, 408, 429, 503, None))
```

## A writer of a line-based file refuses what its reader splits on: flatten free text first (`str.splitlines` breaks on `\x1c` and `\u2028` too)

**Applies:** python · **Seen on:** Python 3.14 · **Recorded cases:** 1

A resumable job that appends one tab-separated line per item, and reads the file
back on the next run, depends on no field holding a tab or a line break. A field
of free text from elsewhere (an error message, a server's reason, an HTML error
page) breaks that silently on write and loudly on every later read, so the job
cannot resume past it. Flatten such text before it is written
(`" ".join(text.split())`, with a length cap), and make the line builder refuse
any field holding whitespace other than a space: `str.splitlines()` breaks on
`\v`, `\f`, `\x1c` to `\x1e`, `\x85`, `\u2028` and `\u2029` as well as `\r` and
`\n`, and all of them are `str.isspace()`.

```python
# BAD: the reason goes into the line as the server sent it
out.write("\t".join((item_id, "unresolved", str(error))) + "\n")
```

```python
def one_line(text: str, limit: int = 200) -> str:
    """Every run of whitespace (tab, any line break) becomes one space."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 3] + "..."


def tsv_line(*fields: str) -> str:
    for field in fields:
        if any(ch.isspace() and ch != " " for ch in field):
            raise ValueError(f"a field would break the file: {field!r}")
    return "\t".join(fields)


page = "<html>\r\n<head><title>429 Too Many Requests</title></head>\r\n</html>\r\n"
line = tsv_line("tt0000001", "unresolved", one_line(page))
assert len(line.splitlines()) == 1 and line.count("\t") == 2
assert len("a\u2028b".splitlines()) == 2 and "a\u2028b".isspace() is False
try:
    tsv_line("a\x1cb")
except ValueError:
    pass
else:
    raise AssertionError("a file separator got through")
```

## A title is a search term, never an id: nothing attaches a record found by title without a person's look

**Applies:** general · **Recorded cases:** 1

An importer that enriches a record by searching other sources for its title, scoring the
hits and attaching the best one, attaches another work often enough to poison a catalog.
One title names a film, its remake, a series, an episode of another series, a short, an
album and a game. Year and kind help the score but do not make it an identity. Fetch
across sources only by an id: one the record already holds, or one a source names for it
(an IMDb id in a Wikidata item). A title search lists hits for a person to read, and its
pick becomes an id only when that person has looked. Test the rule with source mocks that
have no search method, so a title search raises instead of being quietly ignored.

```python
# BAD: the best-scoring title hit is attached as fact
hits = await source.search(record.title)
best = max(hits, key=lambda hit: score(hit, record.title, record.year))
if score(best, record.title, record.year) >= 0.80:
    await attach(record, await source.fetch(best.id))
```

```python
from dataclasses import dataclass


@dataclass
class Record:
    title: str
    ids: dict[str, str]  # source -> id the record holds


def ids_to_fetch(record: Record, sources: list[str]) -> dict[str, str]:
    """Each source fetched by an id the record holds; a source without one is skipped."""
    return {source: record.ids[source] for source in sources if source in record.ids}


record = Record(title="Born to Run", ids={"imdb": "tt27951295"})
assert ids_to_fetch(record, ["imdb", "tmdb", "wikidata"]) == {"imdb": "tt27951295"}
```

## A one-character check needs a base character: `\X` also matches combining marks with nothing under them

**Applies:** python · **Seen on:** regex 2026.9.29 on Python 3.14.10 (its `unicodedata` is Unicode 16.0) · **Caught by:** a user typing marks alone on purpose; then a user's new emoji refused · **Recorded cases:** 2

`regex.fullmatch(r"\X", text)` is the usual "one user-perceived character" check, and it
takes emoji with skin tones, flags and joined sequences. A grapheme cluster may start with a
combining mark, though, so a run of marks with no letter under them (U+033A U+032D U+0314
U+0314) is one cluster too, and so is a lone U+20E3, the keycap frame. Checking only the
control and space categories lets both through, and they draw as a stack over the text
around them. Also require the first code point to be a base character: not a mark, a
control, a format character, a separator, a surrogate or a noncharacter. Cap the marks after
it; variation selectors (U+FE00 to U+FE0F) are category Mn, so leave them out of the count or
a keycap fails. Cap the code points of the whole cluster too: `o` with 5,000 variation
selectors, or with 5,000 tag characters, is one cluster, and neither is in the count of marks.
The longest form in Unicode 18's `emoji-test.txt` has 10. `str.strip()` keeps U+200B and the
other format characters, so a refusal that does not name the code points it saw leaves the user
guessing why `o` was refused.

Read the categories from `regex`'s `\p{...}` classes, never from `unicodedata`: Python ships
the Unicode version of its release (16.0 in 3.14), a year behind the emoji people type, so a
new emoji is category `Cn` (unassigned) there. Name what you refuse, and let an unassigned
code point through: refusing all of `C` refuses every emoji newer than the interpreter. The
tag characters U+E0020 to U+E007F are format characters too, and a flag like England's is
built from them. Test against Unicode's `emoji-test.txt`, every form, kept in the repo.

```python
# BAD: marks alone, and a lone keycap frame, are one grapheme cluster
if not regex.fullmatch(r"\X", symbol):
    raise Refused("a symbol is one character or one emoji")
```

```python
# BAD: unicodedata is a year behind; a new emoji is Cn there, and refused
if unicodedata.category(symbol[0])[0] in "MCZ":
    raise Refused("a symbol starts with a letter, a sign or an emoji")
```

```python
import regex

MARKS_MAX = 2
CODE_POINTS_MAX = 10  # the longest form in Unicode 18's emoji-test.txt
# nothing to show at the start of a cluster, from regex's Unicode data
NO_BASE = regex.compile(r"[\p{M}\p{Cc}\p{Cf}\p{Z}\p{Cs}\p{Noncharacter_Code_Point}]")
MARK = regex.compile(r"\p{M}")


def one_symbol(text: str) -> bool:
    """One grapheme cluster that starts with a base character and carries few marks."""
    text = text.strip()
    if len(text) > CODE_POINTS_MAX or not regex.fullmatch(r"\X", text):
        return False
    if NO_BASE.match(text):  # a mark, a control, a format character, a space
        return False
    marks = [c for c in text if MARK.match(c) and not "\ufe00" <= c <= "\ufe0f"]
    return len(marks) <= MARKS_MAX  # variation selectors are marks too, not counted


assert one_symbol("o") and one_symbol("o\u0308") and one_symbol("1\ufe0f\u20e3")
assert one_symbol("\U0001f44d\U0001f3fd")  # a skin tone is a modifier symbol, not a mark
assert one_symbol("\U0001faea")  # Unicode 17: Cn to unicodedata in Python 3.14
assert one_symbol("\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f")  # England
assert not one_symbol("\u033a\u032d\u0314\u0314")  # four marks, no letter: one cluster
assert not one_symbol("\u20e3")  # a keycap with nothing in it
assert not one_symbol("o\u200b")  # strip() keeps U+200B: two clusters
assert not one_symbol("o\u0314\u0314\u0314")  # a Zalgo stack
assert one_symbol("\U0001f469\U0001f3fb\u200d\u2764\ufe0f\u200d\U0001f48b\u200d\U0001f468\U0001f3fb")  # a kiss: 10
assert not one_symbol("o" + "\ufe0f" * 5000)  # variation selectors, in no count of marks
assert not one_symbol("o" + "\U000e0041" * 5000)  # tag characters
print("ok")
```

## Open a CSV that comes from outside with `encoding="utf-8-sig"`: a byte-order mark glues itself to the first column name

**Applies:** python · **Seen on:** Python 3.14.10 · **Caught by:** a test whose fixture is written with `encoding="utf-8-sig"` · **Recorded cases:** 1

`open(path, encoding="utf-8")` keeps a leading byte-order mark (U+FEFF) as a
character, and `csv.DictReader` makes it part of the first header name: the
file has a `name` column and the code finds `"\ufeffname"`. Spreadsheet "CSV
UTF-8" exports and many form tools write that mark. The failure
looks like a wrong file ("missing column"), not like an encoding bug.
`utf-8-sig` drops the mark when it is there and reads a file without it
unchanged, so it is the right default for any CSV a person or another tool
exports; test it with a fixture written the same way.

```python
# BAD
with open(path, encoding="utf-8", newline="") as fh:
    header = csv.DictReader(fh).fieldnames  # ["\ufeffname", "age"]
```

```python
import csv
import os
import tempfile

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "export.csv")
    # Write the file the way an export with a byte-order mark arrives.
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        fh.write("name,age\r\nAda,36\r\n")
    with open(path, encoding="utf-8", newline="") as fh:
        assert csv.DictReader(fh).fieldnames[0] == "\ufeffname"  # the trap
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == ["name", "age"]
        assert next(reader)["name"] == "Ada"
    # utf-8-sig reads a file without the mark unchanged.
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("name,age\r\nAda,36\r\n")
    with open(path, encoding="utf-8-sig", newline="") as fh:
        assert csv.DictReader(fh).fieldnames == ["name", "age"]
print("ok")
```

## A log appended to at a power cut can hold zero bytes with a good record behind them: strip them, keep the record, count the line

**Applies:** general · **Caught by:** a planned read of a whole day of real files · **Recorded cases:** 1

A file system may write a file's new length before the data that fills it.
Cut the power between the two and the tail reads back as zero bytes, with no
newline. The writer that starts at the next boot opens the file for append and
puts its first record right behind them, so one line is zeros and then a good
record. `json.loads` refuses that line at character 0, and a reader that lets
the error through loses the whole file, not one line. Strip the zero bytes,
parse what is left, and return how many lines were damaged; a line cut short is
counted the same way. Never drop one in silence.

```python
import json


def records(data: bytes):
    """(the good records, how many lines were damaged) of a JSON-lines file."""
    good, damaged = [], 0
    for line in data.split(b"\n"):
        if not line:
            continue
        text = line.strip(b"\0")
        damaged += text != line
        try:
            good.append(json.loads(text))
        except ValueError:  # cut short, or nothing but zeros
            damaged += text == line
    return good, damaged


crashed = b'{"t": 1}\n' + b"\0" * 2544 + b'{"t": 2}\n{"t": 3'
assert records(crashed) == ([{"t": 1}, {"t": 2}], 2)
```

## Compare a package file's project and version each whole, never `name-version` as a prefix

**Applies:** python · **Caught by:** a test with a project whose name continues another's version · **Recorded cases:** 1

A wheel or sdist name joins project and version with `-`, and both may hold more
dashes, dots or underscores after normalizing. `file.startswith(f"{name}-{version}")`
therefore accepts `requests-2.32.31.tar.gz` for 2.32.3, and the file of a project
named `requests-2-32-3`. Parse the name into its two fields, normalize each (PEP
503 for the project, PEP 440 for the version), and compare each for equality.

```python
# BAD
ok = filename.startswith(f"{name}-{version}")
```

```python
import re


def normal(project):
    return re.sub(r"[-_.]+", "-", project).lower()


def is_sdist_of(filename, name, version):
    """An sdist holds no `-` in its version, so the last one parts the two fields."""
    project, _, found = filename.removesuffix(".tar.gz").rpartition("-")
    return normal(project) == normal(name) and found == version


assert is_sdist_of("requests-2.32.3.tar.gz", "requests", "2.32.3")
assert not is_sdist_of("requests-2.32.31.tar.gz", "requests", "2.32.3")
assert not is_sdist_of("requests-2-32-3-1.0.tar.gz", "requests", "2.32.3")
assert "requests-2.32.31.tar.gz".startswith("requests-2.32.3")  # what the prefix lets in
```

For a real version compare use `packaging.version.Version` on both sides: `1.0` and
`1.0.0` are one version.

## Open a file in a tree another party wrote one name at a time, with `dir_fd` and `O_NOFOLLOW`

**Applies:** python · **Caught by:** a test that puts a link at each level of the path · **Recorded cases:** 1

Code that ran in a sandbox may leave links behind. `Path.is_symlink()` before
`read_bytes()` checks only the last name, and the tree can change between the two
calls. `O_NOFOLLOW` too refuses only a link in the last component. Walk down from
an open directory, one name per `os.open(..., dir_fd=)`, each with `O_NOFOLLOW`;
then ask the open descriptor (`os.fstat`) whether it is a plain file, and read at
most the size you allow. `O_NONBLOCK` keeps a planted pipe from holding the open.

Neither flag looks at the name: `..`, `../f` and `/etc/passwd` leave the tree without a
link, so refuse every part that is not one plain name before the first open. Ask
`os.fstat` before `os.fdopen`, which raises on a directory and leaves the descriptor open.

```python
# BAD
path = tree / rel
if not path.is_symlink():
    data = path.read_bytes()
```

```python
import os
import pathlib
import stat
import tempfile


def own_file(tree, parts, limit):
    """The bytes of tree/parts..., or None for a part that is not one plain name, a link at any level
    below `tree`, no plain file, or more than `limit`. `tree` is your own path: a link there is followed."""
    if not parts or any(part in ("", ".", "..") or "/" in part or "\0" in part for part in parts):
        return None
    fd = os.open(tree, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            down = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = down
        file = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except OSError:
        return None
    finally:
        os.close(fd)
    if not stat.S_ISREG(os.fstat(file).st_mode):
        os.close(file)
        return None
    with os.fdopen(file, "rb") as f:
        data = f.read(limit + 1)
    return data if len(data) <= limit else None


with tempfile.TemporaryDirectory() as d:
    tree, outside = pathlib.Path(d, "tree"), pathlib.Path(d, "outside")
    (tree / "a").mkdir(parents=True)
    outside.mkdir()
    (outside / "f").write_text("private")
    (tree / "a" / "f").write_text("fine")
    (tree / "a" / "link").symlink_to(outside / "f")
    (tree / "b").symlink_to(outside)
    os.mkfifo(tree / "a" / "pipe")
    assert own_file(tree, ("a", "f"), 100) == b"fine"
    assert own_file(tree, ("a", "f"), 3) is None
    assert [own_file(tree, p, 100) for p in (("a", "link"), ("b", "f"), ("a", "pipe"))] == [None] * 3
    assert not (tree / "b" / "f").is_symlink()  # the check that misses the directory link
    for out in (("..", "outside", "f"), ("a", "../../outside/f"), (str(outside / "f"),), ("a", ""), ("a", "f\0"), ()):
        assert own_file(tree, out, 100) is None, out  # no link in any of them
    before = os.listdir("/proc/self/fd")
    assert own_file(tree, ("a",), 100) is None  # a directory under the file's name
    assert os.listdir("/proc/self/fd") == before  # and no descriptor left open
```

`tarfile`'s `data` filter and `pathlib.Path.resolve()` answer other questions: the
first is about unpacking, the second is a check before the open.

## A pattern `X.*Y` searched in text a stranger wrote is quadratic: find X, then search Y from its end

**Applies:** python · **Caught by:** each pattern over 32 KB of its own first word, with a time limit · **Recorded cases:** 2

`re.search(r"curl[^\n]*\|\s*sh", line)` tries every `curl` as a start, and from
each one runs to the end of the line. A line of nothing but `curl ` takes time by
the square of its length: a second at 32 KB, minutes at 128 KB. No nested
quantifier is needed, so a rule against `(a+)+` does not see it. When the rule asks
only whether some X comes before some Y, the first X is enough: search it, then
search Y from `match.end()`.

```python
# BAD
hit = re.search(r"curl[^\n]*\|\s*(?:ba)?sh\b", line)
```

```python
import re
import time

FIRST, THEN = re.compile(r"curl"), re.compile(r"\|\s*(?:ba)?sh\b")


def piped(line):
    """Whether a `curl` comes before a pipe into a shell. `line` is one line: the gap may not cross a newline."""
    start = FIRST.search(line)
    return bool(start and THEN.search(line, start.end()))


whole = re.compile(r"curl[^\n]*\|\s*(?:ba)?sh\b")
for line in ("curl https://h/x | sh", "| sh curl", "curl x", "curl a; curl b |bash", "x | sh; curl y | sh"):
    assert piped(line) == bool(whole.search(line)), line
started = time.process_time()
assert not piped("curl " * 100_000)
assert time.process_time() - started < 1
```

The two are the same only while the gap is "anything on this line" and Y does not
depend on which X matched. `THEN` itself must be linear too: `\|\s*sh` over a line
of spaces after one pipe is, over a line of pipes and spaces it is not far from it.

## Read a staged file as `:0:PATH`: in `:PATH` a name that starts with a digit and a colon picks an index stage

**Applies:** general · **Caught by:** a test that stages a file named `1:x` · **Recorded cases:** 1

`git show :PATH` is git's short form for "PATH in the index". `:1:x` means stage 1
of the file `x`, so a staged file whose name is `1:x` cannot be read that way: git
answers with an error, or with another file's content when a merge left stage 1.
Always write the stage: `:0:1:x` is the file `1:x`. The same for `HEAD:PATH`, which
has no such second reading.

```python
# BAD
subprocess.run(["git", "show", f":{path}"], capture_output=True).stdout
```

```python
import pathlib
import subprocess
import tempfile


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as repo:
    git(repo, "init", "-q")
    pathlib.Path(repo, "1:x").write_text("staged\n")
    git(repo, "add", "--", "1:x")
    assert git(repo, "show", ":1:x").returncode != 0
    assert git(repo, "show", ":0:1:x").stdout == "staged\n"
```

## Never `split()` a whole file a stranger wrote: each word or line becomes an object, about 20 bytes for one of input

**Applies:** python · **Caught by:** a test with `tracemalloc` over a file of two-character words · **Recorded cases:** 1

A string of two characters takes about 50 bytes, and its place in the list 8 more. So
`text.split()`, `splitlines()` or `re.split()` over 100 MB of tiny words takes about
2 GB, and `" ".join(text.split())` is how everyone compares without regard to white
space. When a stranger chooses the file, he chooses the words. Do the work on one
string: `str.translate` with a table that drops white space, or `count(b"\n")` to
answer the question before any line is looked at. A size limit on the archive does not
help, since the limit is what is multiplied by twenty.

```python
# BAD
return quote in " ".join(text.split())
```

```python
import tracemalloc


def peak(call):
    tracemalloc.start()
    call()
    top = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return top


WHITE = dict.fromkeys(i for i in range(0x3001) if chr(i).isspace())
text = "ab " * 300_000                      # 0.9 MB, as a stranger may send it
assert peak(lambda: " ".join(text.split())) > 15 * len(text)
assert peak(lambda: text.translate(WHITE)) < 3 * len(text)


def all_lines_came(data, came):             # {number: text} of the lines a reader returned
    if data.count(b"\n") > len(came):      # asked before the split
        return False
    lines = data.decode().split("\n")
    return all(came.get(n) == line for n, line in enumerate(lines[:-1] if not lines[-1] else lines, 1))


big = b"ab\n" * 300_000
assert not all_lines_came(big, {1: "ab"})
assert peak(lambda: all_lines_came(big, {1: "ab"})) < 10_000
assert all_lines_came(b"a\nb\n", {1: "a", 2: "b"})
```

## Give a download a limit in bytes and one for its whole time: the `timeout` of urllib counts for one read of the socket

**Applies:** python · **Caught by:** a real local server that sends a header, a chunk's size or the body one byte at a time, and a redirect that has a large body · **Recorded cases:** 1

`urlopen(url, timeout=5)` waits at most five seconds for each read of the socket. An answer that sends one byte
every four seconds never runs into it, and `response.read()` returns when the other side is
done, with as much as it cares to send. `read(n)` limits the size, but it waits until it has n bytes, and
unlike `read()` it does not say when the answer ended before its Content-Length: what is left in
`response.length` at the end is what did not come. `IncompleteRead` is no `OSError`: catch
`http.client.HTTPException` too.

A clock that your loop looks at between two `read1(n)` is not enough. `http.client` reads the status line, the
headers, the size of each chunk and the lines after the last chunk by itself, in as many reads of the socket as they
take, and none of your code runs in between. Put the clock under it, at each read of the socket: a raw reader that asks
the clock, handed over through `response_class`. And before `urllib` follows a redirect it reads that answer's whole
body, without a limit: close it in `redirect_request`. The size stays with the loop.

`urllib` also opens `file:` and `ftp:`, and follows a redirect to `ftp:`, where this clock does not run: take only http
and https, for the first address and for each redirect.

Not covered by this: the name lookup, the connecting, and the one read that is under way when the time ends.

```python
# BAD
with urllib.request.urlopen(url, timeout=5) as response:
    body = response.read()

# BAD too: a slow header or chunk size never comes back to this loop
while part := response.read1(1 << 20):
    if time.monotonic() > end:
        raise TimeoutError
```

```python
import http.client
import io
import socket
import threading
import time
import types
import urllib.parse
import urllib.request


class Clocked(io.RawIOBase):
    """The bytes of one connection, and no read of them once `end` has passed."""

    def __init__(self, sock, end):
        super().__init__()
        self.raw, self.end = sock.makefile("rb", buffering=0), end

    def readable(self):
        return True

    def readinto(self, buffer):
        if time.monotonic() > self.end:
            raise TimeoutError("the answer took too long")
        return self.raw.readinto(buffer)

    def close(self):
        self.raw.close()
        super().close()


class ClockedHTTP(urllib.request.HTTPSHandler, urllib.request.HTTPHandler):
    def __init__(self, seconds):
        super().__init__()
        self.end = time.monotonic() + seconds       # one clock, redirects included

    def connection(self, kind):
        def connect(host, **options):
            made = kind(host, **options)
            made.response_class = self.response
            return made
        return connect

    def response(self, sock, *args, **options):
        reader = io.BufferedReader(Clocked(sock, self.end))
        return http.client.HTTPResponse(types.SimpleNamespace(makefile=lambda mode: reader), *args, **options)

    def http_open(self, req):
        return self.do_open(self.connection(http.client.HTTPConnection), req)

    def https_open(self, req):
        return self.do_open(self.connection(http.client.HTTPSConnection), req, context=self._context)


def web(url):
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"not http or https: {url!r}")
    return url


class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fp.close()                                  # else urllib reads that whole body first
        return super().redirect_request(req, fp, code, msg, headers, web(newurl))


def download(url, limit, seconds):
    opener = urllib.request.build_opener(ClockedHTTP(seconds), Redirects)
    with opener.open(web(url), timeout=5) as response:  # 5: for one read of the socket
        body = bytearray()
        while part := response.read1(1 << 20):
            body += part
            if len(body) > limit:
                raise ValueError(f"more than {limit} bytes")
        if response.length:                         # read1() and read(n) say nothing of an answer cut short
            raise http.client.IncompleteRead(bytes(body), response.length)
        return bytes(body)


OK = b"HTTP/1.1 200 OK\r\n"
ANSWERS = {                                         # path: (sent at once, then sent one byte at a time)
    "/whole": (OK + b"Content-Length: 3\r\n\r\nabc", b""),
    "/cut": (OK + b"Content-Length: 9\r\n\r\nabc", b""),
    "/header": (OK + b"X: ", b"a" * 99),
    "/chunk": (OK + b"Transfer-Encoding: chunked\r\n\r\n", b"0" * 99),
    "/moved": (b"HTTP/1.1 302 Found\r\nLocation: /whole\r\nContent-Length: 999999999\r\n\r\n", b"a" * 99),
}


def serve(listener):
    while True:
        try:
            peer, _ = listener.accept()
        except OSError:
            return
        with peer:
            first, slow = ANSWERS[peer.recv(4096).split()[1].decode()]
            try:
                peer.sendall(first)
                for i in range(len(slow)):
                    peer.sendall(slow[i:i + 1])
                    time.sleep(0.02)
            except OSError:
                pass                                # the client had enough


listener = socket.create_server(("127.0.0.1", 0))
threading.Thread(target=serve, args=(listener,), daemon=True).start()
base = f"http://127.0.0.1:{listener.getsockname()[1]}"
ftp = "ftp" + base.removeprefix("http") + "/x"
ANSWERS["/ftp"] = (f"HTTP/1.1 302 Found\r\nLocation: {ftp}\r\n\r\n".encode(), b"")
assert download(base + "/whole", 3, 60) == b"abc"
assert download(base + "/moved", 3, 60) == b"abc"   # and nothing of the redirect's own body is waited for
for url, limit, error in ((base + "/cut", 9, http.client.IncompleteRead), (base + "/whole", 2, ValueError),
                          (base + "/header", 9, TimeoutError), (base + "/chunk", 9, TimeoutError),
                          (base + "/ftp", 9, ValueError), (ftp, 9, ValueError), ("file:///dev/null", 9, ValueError)):
    began = time.monotonic()
    try:
        download(url, limit, 0.3)
    except error:
        assert time.monotonic() - began < 1, url
        continue
    raise AssertionError(url)
listener.close()
```

## `re.I` takes four characters out of `[^\x00-\x7f]`: write both cases into the class instead

**Applies:** python · **Seen on:** Python 3.14 · **Caught by:** random text through the pattern · **Recorded cases:** 1

With `re.IGNORECASE` a character also counts as its other case, and four characters outside ASCII have an ASCII one:
U+0130 and U+0131 (the Turkish i's), U+017F (long s) and U+212A (the Kelvin sign). So `[^\x00-\x7f]` does not match
them, `[a-z]` does, and a pattern that says "everything that is not ASCII" has holes. Leave the flag off where a class
means a range of code points, and write `[0-9a-fA-F]` out; or set `re.ASCII` with it.

```python
import re

assert re.match(r"[^\x00-\x7f]", "\u0130")
assert not re.match(r"[^\x00-\x7f]", "\u0130", re.I)  # the hole
assert len("\u0130".lower()) == 2
assert re.match(r"%[0-9a-fA-F]{2}|[^\x00-\x7f]", "\u0130")
assert re.match(r"[^\x00-\x7f]", "\u0130", re.I | re.A)
```
