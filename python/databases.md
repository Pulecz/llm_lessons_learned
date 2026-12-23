# Python: databases

## A bound parameter is a value, never SQL

**Applies:** python · **Caught by:** a test that reads the column back and checks its type or format · **Recorded cases:** 1

A `?` (or `:name`) placeholder carries data. The database never evaluates it,
so `datetime('now')`, `CURRENT_TIMESTAMP` or `NULL` written as a string in the
bound values is stored as that text. Put SQL functions in the statement
itself, or compute the value in Python and bind the result.

```python
# BAD
fields = {"status": status, "updated_at": "datetime('now')"}
db.execute("UPDATE posts SET status = :status, updated_at = :updated_at WHERE id = 1", fields)
```

```python
import datetime
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE posts (id INTEGER PRIMARY KEY, status TEXT, updated_at TEXT)")
db.execute("INSERT INTO posts (id) VALUES (1)")

db.execute("UPDATE posts SET updated_at = ? WHERE id = 1", ("datetime('now')",))
assert db.execute("SELECT updated_at FROM posts").fetchone()[0] == "datetime('now')"   # the text

db.execute("UPDATE posts SET updated_at = datetime('now') WHERE id = 1")                # SQL in the statement
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
db.execute("UPDATE posts SET status = ?, updated_at = ? WHERE id = 1", ("done", now))  # or a value from Python
assert db.execute("SELECT updated_at FROM posts").fetchone()[0] == now
```

## Give each item of a batch its own savepoint, and count it only after the commit

**Applies:** general · **Seen on:** SQLAlchemy 2.0.48 on PostgreSQL 18 · **Caught by:** a test that feeds a batch with one bad item and compares the reported count with the rows stored · **Recorded cases:** 1

A batch that commits every N items and calls `rollback()` when one item fails
throws away every uncommitted item before it. A summary counted as items went
in then reports rows that are gone. On PostgreSQL, an error caught and ignored
without a rollback is worse: the transaction stays aborted, and every later
statement in the batch fails. Wrap each item in a savepoint (SQLAlchemy
`with session.begin_nested():`, SQL `SAVEPOINT` / `ROLLBACK TO`), and add an
item to the counts only once its batch has committed.

```python
# BAD
except Exception:
    session.rollback()        # every uncommitted title of this batch, not just this one
    continue
```

```python
import sqlite3


def import_titles(db, titles, savepoint):
    """Insert each title; a bad one is skipped. Returns the count the summary reports."""
    created = 0
    for title in titles:
        if savepoint:
            db.execute("SAVEPOINT title")
        try:
            db.execute("INSERT INTO work (title) VALUES (?)", (title,))
        except sqlite3.IntegrityError:
            if savepoint:
                db.execute("ROLLBACK TO title")      # undo this title only
            else:
                db.rollback()                        # undo every uncommitted title
            continue
        finally:
            if savepoint:
                db.execute("RELEASE title")
        created += 1
    db.commit()
    return created


def run(savepoint):
    db = sqlite3.connect(":memory:", autocommit=False)
    db.execute("CREATE TABLE work (title TEXT NOT NULL CHECK (title != ''))")
    db.commit()
    created = import_titles(db, ["Alien", "", "Heat"], savepoint)
    return created, db.execute("SELECT count(*) FROM work").fetchone()[0]


assert run(savepoint=False) == (2, 1)    # the summary says 2, the table holds 1
assert run(savepoint=True) == (2, 2)
```

## A name is not a key: look up by the source's id first, and never let a name match override a different id

**Applies:** general · **Seen on:** SQLAlchemy 2.0 on PostgreSQL · **Caught by:** a test with two people of the same name and different source ids, imported twice · **Recorded cases:** 1

People, characters and places share names. A lookup by name that expects one
row crashes the first time two exist (`scalar_one_or_none()`: "Multiple rows
were found when one or none was required"). `limit(1)` stops the crash and
starts something worse: it picks an arbitrary row, and it merges different
people. Look up by the source's own id. Fall back to a name only for rows that
have no id, and never to a row that holds a different id; a miss creates a new
row. Give the fallback a full order. `created_at` alone is not one: rows
written in one transaction share it on PostgreSQL, since `now()` is the
transaction's start.

```python
# BAD
agent = session.scalars(select(Agent).where(func.lower(Agent.name) == name.lower()).limit(1)).first()
```

```python
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE agent (id INTEGER PRIMARY KEY, imdb_id TEXT UNIQUE, name TEXT)")


def find_or_create(imdb_id, name):
    """The agent for this source id; a name matches only rows without an id."""
    if imdb_id:
        row = db.execute("SELECT id FROM agent WHERE imdb_id = ?", (imdb_id,)).fetchone()
        if row:
            return row[0]
    row = db.execute(
        "SELECT id FROM agent WHERE imdb_id IS NULL AND lower(name) = lower(?) ORDER BY id",
        (name,),
    ).fetchone()
    if row and not imdb_id:
        return row[0]
    if row:                                    # an id-less row of that name: give it the id
        db.execute("UPDATE agent SET imdb_id = ? WHERE id = ?", (imdb_id, row[0]))
        return row[0]
    return db.execute("INSERT INTO agent (imdb_id, name) VALUES (?, ?)", (imdb_id, name)).lastrowid


first = find_or_create("nm0001", "John Smith")
other = find_or_create("nm0002", "John Smith")
assert first != other                                    # same name, two people
assert find_or_create("nm0002", "john smith") == other   # the id decides, not the name
assert db.execute("SELECT count(*) FROM agent").fetchone()[0] == 2
```

## Give every foreign key a `relationship()`, or flush parents first: SQLAlchemy orders INSERTs by relationships

**Applies:** python · **Seen on:** SQLAlchemy 2.0.48, reproduced on 2.0.54 · **Caught by:** a test that adds parent and child in one session with foreign keys enforced (SQLite: `PRAGMA foreign_keys=ON`) · **Recorded cases:** 1

The unit of work sorts a flush by the `relationship()`s it knows. A column with
only `ForeignKey(...)` gives it no order. A child and its new parent added to
the same session can then be inserted child first, and the database refuses the
foreign key. The order you call `add()` in does not decide it. Declare the
`relationship()`, or `flush()` the parents before adding the children.

```python
# BAD
class Appearance(Base):
    __tablename__ = "appearance"
    id: Mapped[int] = mapped_column(primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("work.id"))   # no relationship()
```

```python
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship


def flush_order_ok(with_relationship):
    class Base(DeclarativeBase):
        pass

    class Appearance(Base):
        __tablename__ = "appearance"
        id: Mapped[int] = mapped_column(primary_key=True)
        work_id: Mapped[int] = mapped_column(sa.ForeignKey("work.id"))
        if with_relationship:
            work = relationship("Work")

    class Work(Base):
        __tablename__ = "work"
        id: Mapped[int] = mapped_column(primary_key=True)

    engine = sa.create_engine("sqlite://")
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Work(id=7), Appearance(id=1, work_id=7)])   # parent added first
        try:
            session.commit()
        except sa.exc.IntegrityError:
            return False
    return True


assert not flush_order_ok(with_relationship=False)   # the child is inserted first
assert flush_order_ok(with_relationship=True)
```

## Rebuild a search index into a new directory and swap it in: `tantivy.Index(schema, path)` reopens and appends

**Applies:** python · **Seen on:** tantivy-py 0.25.1, duckdb 1.5.0 · **Caught by:** a status check that compares index doc counts with table row counts · **Recorded cases:** 1

`tantivy.Index(schema, path=...)` on a directory that already holds an index opens it, and the
writer adds to what is there. A "rebuild" into the same path doubles every document; deleting the
directory first leaves readers with no index until the build finishes. Build into `<dir>.new`,
rename the live one to `<dir>.old`, rename `.new` into place, then delete `.old`; on failure
delete `.new` and keep the live index. Pin it with a check that doc counts equal the source's
row counts, and a test that runs the import twice.

```python
import os
import shutil
import tempfile
from pathlib import Path

import tantivy


def schema() -> tantivy.Schema:
    sb = tantivy.SchemaBuilder()
    sb.add_text_field("id", stored=True, tokenizer_name="raw")
    return sb.build()


def build(index_dir: Path, ids: list[str]) -> None:
    index_dir.mkdir(parents=True, exist_ok=True)
    index = tantivy.Index(schema(), path=str(index_dir))  # reopens an existing index
    writer = index.writer(heap_size=15_000_000)
    for i in ids:
        writer.add_document(tantivy.Document(id=i))
    writer.commit()


def num_docs(index_dir: Path) -> int:
    index = tantivy.Index.open(str(index_dir))
    index.reload()
    return index.searcher().num_docs


def rebuild(index_dir: Path, ids: list[str]) -> None:
    """Build beside the live index and swap; readers never see a half-built one."""
    new = index_dir.with_name(index_dir.name + ".new")
    old = index_dir.with_name(index_dir.name + ".old")
    shutil.rmtree(new, ignore_errors=True)
    try:
        build(new, ids)
    except BaseException:
        shutil.rmtree(new, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
    if index_dir.exists():
        os.rename(index_dir, old)
    os.rename(new, index_dir)
    shutil.rmtree(old, ignore_errors=True)


with tempfile.TemporaryDirectory() as tmp:
    live = Path(tmp) / "index"
    ids = ["tt1", "tt2", "tt3"]
    build(live, ids)
    build(live, ids)  # BAD: a "reimport" into the same path
    assert num_docs(live) == 6, num_docs(live)
    rebuild(live, ids)
    rebuild(live, ids)
    assert num_docs(live) == 3, num_docs(live)
    print("ok")
```

## A tantivy reader writes its index's meta lock: an index copied for a service needs `.tantivy-meta.lock` writable by the service's user

**Applies:** python · **Recorded cases:** 1

Reading a tantivy index is not read-only on disk: before it loads the index's segments,
the reader opens `<index>/.tantivy-meta.lock` for writing and locks it, creating the file
when it is absent. An index built or copied by one user and searched by another (a
service user, a container's user) fails every search with `ValueError: Failed to acquire
Lockfile: IoError(Os { code: 13, kind: PermissionDenied, ... }). None` when the lock is
0644 or the directory 0755. Opening the index object lazily hides it until the first
search, so a start-up check that opens the rest of the store passes. When you copy an
index for another user, leave its lock files behind and make each meta lock in the copy
0660, owned by a group that both the copying user and the service's user are in: `chgrp`
the lock, or make the copy's directory setgid with that group before the copy (the writer
lock is not taken by a reader). Not 0666, nor 0664: any local user who can open the lock,
for reading is enough, can hold it, and every search waits until they let go. Check the
mode and the group as the serving host sees them, and exercise a search as the service's
user in the read-back.

```python
# BAD: copies the source's lock files with the copier's umask; another user cannot search
for rel in files:  # every file under tantivy/, locks included
    shutil.copyfile(source / rel, target / rel)
```

```python
import grp
import os
import shutil
import stat
import tempfile
from pathlib import Path


def is_lock(path: Path) -> bool:
    """tantivy's lock files: made by whoever opens the index, never data to copy."""
    return path.name.startswith(".tantivy-") and path.name.endswith(".lock")


def copy_index(source: Path, target: Path, group: str) -> None:
    """Copy one index for a service; the copying user and the service's are both in `group`."""
    target.mkdir(parents=True)
    shutil.chown(target, group=group)
    target.chmod(0o750)  # the files get the umask's mode, often 0644: this keeps other accounts out
    for f in source.iterdir():
        if not is_lock(f):
            shutil.copyfile(f, target / f.name)
    lock = target / ".tantivy-meta.lock"
    lock.touch(mode=0o660)
    shutil.chown(lock, group=group)  # needs no root: the lock's owner is in the group
    os.chmod(lock, 0o660)  # the umask took the group's write bit; the reader needs it
    st = lock.stat()
    if stat.S_IMODE(st.st_mode) != 0o660 or st.st_gid != grp.getgrnam(group).gr_gid:
        raise RuntimeError(f"{lock} is not 0660 with group {group}")


with tempfile.TemporaryDirectory() as d:
    source, target = Path(d, "built"), Path(d, "copy")
    source.mkdir()
    for name in ("meta.json", ".tantivy-meta.lock", ".tantivy-writer.lock"):
        (source / name).touch()
    copy_index(source, target, grp.getgrgid(os.getgid()).gr_name)  # yours: the shared group
    assert sorted(p.name for p in target.iterdir()) == [".tantivy-meta.lock", "meta.json"]
    assert stat.S_IMODE(target.stat().st_mode) == 0o750
print("ok")
```

## Order a list down to a unique key when two code paths must return it equal

**Applies:** general · **Seen on:** duckdb 1.5.6 · **Caught by:** an exact `==` comparison of both paths on the real data, run after the package was built · **Recorded cases:** 2

`ORDER BY count DESC` orders by count only: rows with equal counts come back in whatever order
the engine produces, and a query with no `ORDER BY` over a parallel scan has no order at all.
One code path may happen to return them in storage order while another, reading the same
table through an IN list or another plan, does not. When two paths promise the same result
(a per-id lookup and its batch twin, an old query and its rewrite), give every list a full
order down to a unique key (`ORDER BY count DESC, name`) and write it the same in both. Prove
"same result" with `==` on data that has ties, not with sorted copies: a comparison that sorts
both sides first cannot see an order bug.

```python
import sqlite3

con = sqlite3.connect(":memory:")
con.execute("CREATE TABLE genre (entity INTEGER, name TEXT, count INTEGER)")
con.executemany("INSERT INTO genre VALUES (?, ?, ?)",
                [(1, "rock", 1), (1, "art rock", 1), (1, "zeuhl", 5)])

# BAD: ties on count keep whatever order the plan gives; another plan may differ
# SELECT name FROM genre WHERE entity = ? ORDER BY count DESC

ORDER = "ORDER BY count DESC, name"  # one full order, shared by both paths
per_id = [r[0] for r in con.execute(f"SELECT name FROM genre WHERE entity = ? {ORDER}", [1])]
batch = [r[1] for r in con.execute(
    "SELECT entity, name FROM genre WHERE entity IN (1, 2) ORDER BY entity, count DESC, name")]
assert per_id == batch == ["zeuhl", "art rock", "rock"], (per_id, batch)
print("ok")
```

## Time the SQL you ship, not the spike's: one dropped predicate turned a DuckDB IN list into a full scan

**Applies:** general · **Seen on:** duckdb 1.5.6 · **Caught by:** timing the shipped call on the real store after the release · **Recorded cases:** 1

A benchmark's number holds for the exact SQL it ran. In DuckDB an IN list of literals on a
sorted column skips row groups only when another predicate narrows them, such as the leading
sort key; without it, 100 random UUIDs span every row group and the list becomes a MARK hash
join over the whole column. Keep the call's SQL in one constant that the call, its test and
its benchmark all use, with `?` for each id and the ids bound: an id from a request, put between
quotes, can end the literal and add SQL, and the plan is the same. If the call needs an index,
pin it with `EXPLAIN ANALYZE`: DuckDB picks the index scan at run time, and a plain `EXPLAIN`
prints "Sequential Scan" with or without it.

```python
import duckdb

con = duckdb.connect()
con.execute("CREATE TABLE redirect (kind VARCHAR, old_id UUID, new_id UUID)")
con.execute("INSERT INTO redirect SELECT ['a', 'b', 'c'][1 + i % 3], uuid(), uuid() "
            "FROM range(300000) t(i) ORDER BY 1, 2")
ids = [str(r[0]) for r in con.execute("SELECT old_id FROM redirect USING SAMPLE 100 ROWS").fetchall()]

# One SQL text, shared by the call, its test and its benchmark; {} takes only question marks
SQL = "SELECT old_id, new_id FROM redirect WHERE old_id IN ({})"


def lookup(ids: list[str], prefix: str = "") -> list[tuple]:
    return con.execute(prefix + SQL.format(", ".join("?" * len(ids))), ids).fetchall()


def scan_type(ids: list[str]) -> str:
    # Plain EXPLAIN prints "Sequential Scan" either way: DuckDB picks the index at run time
    plan = lookup(ids, "EXPLAIN ANALYZE ")[0][1]
    return "Index Scan" if "Index Scan" in plan else "Sequential Scan"


# BAD: the benchmark timed SQL + " AND kind = 'a'" and pruned by the sort key; the call has no kind
assert scan_type(ids) == "Sequential Scan"
con.execute("CREATE UNIQUE INDEX idx_redirect_old ON redirect (old_id)")
assert scan_type(ids) == "Index Scan" and len(lookup(ids)) == 100
hostile = ids[0] + "') OR ('1' = '1"
try:
    raise SystemExit(f"{len(lookup([hostile]))} rows for one id")  # between quotes: 300,000
except duckdb.ConversionException:
    print("ok")  # bound it stays one value, and is no UUID
```

## Build a SQLite file on the local disk; ship the finished, checked file to a network share in one sequential copy

**Applies:** general · **Seen on:** Python 3.14.9, SQLite 3.54.1, sshfs · **Recorded cases:** 1

A database file is built by many small random writes, and SQLite's WAL mode needs shared
memory (`-shm`) that network filesystems (NFS, SMB, sshfs) do not support. Opening a database
on a share, even only as a backup target, sends every page write over the network and then
reads the whole file back for any check. `Connection.backup` copies the journal mode too, so a
copy of a WAL database lands with `-wal` and `-shm` beside it. Build the copy on the local disk,
switch it to `journal_mode=DELETE` so it is one file, check it there, then stream the finished
file to the share in one sequential write under a temporary name and rename it. A test that
names the destination asserts no `sqlite3.connect` path is under it.

`sqlite3.connect` and `open` make a file with the umask's mode, so the copy of a 0600 database
is readable by every account: make both copies 0600 when they are created. A share has access
rules of its own (mount options, the server), and the mode may count for nothing there.

```python
import os
import shutil
import sqlite3
import tempfile
from compression import zstd

local = tempfile.mkdtemp()  # the data dir's disk
share = tempfile.mkdtemp()  # stands in for an sshfs, NFS or SMB mount


def private(path, flags):
    """For open(): a new file is 0600 from the start, whatever the umask; one that exists keeps its mode."""
    return os.open(path, flags, 0o600)


live = os.path.join(local, "app.db")
src = sqlite3.connect(live)
src.execute("PRAGMA journal_mode=WAL")
src.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
src.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(1000)])
src.commit()  # the rows sit in app.db-wal; a plain cp of app.db misses them

# BAD: sqlite3.connect(os.path.join(share, "app.db")) as the backup target writes
# page by page over the network, puts -wal and -shm on the share and reads it back.

# GOOD: build and check the copy on the local disk ...
staged = os.path.join(local, "app.db.staged")
open(staged, "wb", opener=private).close()  # sqlite3.connect would make it with the umask's mode
dst = sqlite3.connect(staged)
src.backup(dst)
dst.execute("PRAGMA journal_mode=DELETE")  # one self-contained file, no -wal or -shm
assert dst.execute("PRAGMA quick_check").fetchone()[0] == "ok"
dst.close()
src.close()

# ... then ship the finished file in one sequential write, renamed when complete
final = os.path.join(share, "app.db.zst")
with open(staged, "rb") as f, open(final + ".tmp", "wb", opener=private) as raw:
    with zstd.open(raw, "wb", level=3) as out:
        shutil.copyfileobj(f, out, 1 << 20)
os.replace(final + ".tmp", final)
modes = [oct(os.stat(p).st_mode & 0o777) for p in (staged, final)]
os.remove(staged)

print(sorted(os.listdir(share)), modes)  # ['app.db.zst'] ['0o600', '0o600']
assert modes == ["0o600", "0o600"]
```

## Commit SQLite rows in batches after the files they record, and time file-heavy code on the disk it ships to, never in tmpfs

**Applies:** python · **Caught by:** a timing run on the real disk, compared with the same run in `/tmp` · **Recorded cases:** 1

Every `commit` waits for an fsync, about 4 ms on NVMe and more on a spinning disk, so
a loop that commits one row per file it writes spends most of its time waiting, not
working. Collect the rows and commit them in batches (hundreds) after their files are on
disk; a crash then loses at most one batch of bookkeeping, never a file, and the next run
finds the files and records them again. A benchmark of such code in `/tmp` is worthless
on a machine whose `/tmp` is tmpfs: memory-backed, there fsync costs nothing. Time it in
a scratch directory on the disk the program will run on.

```python
import os
import sqlite3
import tempfile
import time

# Run this in a directory on a real disk; in /tmp (tmpfs) both loops look the same.
with tempfile.TemporaryDirectory(dir=os.getcwd()) as d:
    conn = sqlite3.connect(os.path.join(d, "state.db"))
    conn.execute("CREATE TABLE state (path TEXT PRIMARY KEY, sha TEXT)")
    rows = [(f"file{i}", "0" * 40) for i in range(400)]

    t0 = time.perf_counter()
    for row in rows:                       # BAD: one fsync per row
        with conn:
            conn.execute("INSERT INTO state VALUES (?, ?)", row)
    one_by_one = time.perf_counter() - t0

    conn.execute("DELETE FROM state")
    t0 = time.perf_counter()
    with conn:                             # GOOD: one fsync per batch
        conn.executemany("INSERT INTO state VALUES (?, ?)", rows)
    batched = time.perf_counter() - t0
    conn.close()
    print(f"400 commits {one_by_one:.3f} s, one commit {batched:.4f} s")
```

## An app that never migrates itself checks the schema revision at start and refuses a database behind it

**Applies:** python · **Seen on:** SQLAlchemy 2.0.48 and alembic 1.18.4 · **Recorded cases:** 1

When the package ships the code but not the migrations (they run from a checkout, as a
reviewed write), nothing stops the new code from starting on the old schema. It starts
fine, then fails on every query that names a new column: an ORM lists every mapped column
in its SELECT, so one missing column fails the whole query. Make the code carry its schema
revision as a constant, hold it equal to Alembic's head with a test, read `alembic_version`
at start and refuse to start when the database is behind. A refused start shows in the
service manager at once; failing pages show only when someone opens one. Let a database
*ahead* of the code start with a warning: that is the rollback to the previous package,
which works while migrations only add.

```python
import sqlite3

SCHEMA_REVISION = "011"  # the code's head; a test holds it equal to Alembic's


class SchemaError(RuntimeError):
    """The database is behind this code: stop the start, not each request."""


def database_revision(con: sqlite3.Connection) -> str | None:
    found = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'alembic_version'")
    if found.fetchone() is None:
        return None
    return str(con.execute("SELECT version_num FROM alembic_version").fetchone()[0])


def check_revision(database: str | None, code: str = SCHEMA_REVISION) -> str:
    if database is None:
        raise SchemaError("no alembic_version table: run the migrations first")
    if int(database) < int(code):
        raise SchemaError(f"database at revision {database}, this code needs {code}: "
                          "run the migrations first")
    return "ahead: log a warning and run (a rollback)" if int(database) > int(code) else "ok"


con = sqlite3.connect(":memory:")
try:
    check_revision(database_revision(con))
except SchemaError as e:
    print("refused:", e)
con.execute("CREATE TABLE alembic_version (version_num TEXT NOT NULL)")
for revision in ("010", "011", "012"):
    con.execute("DELETE FROM alembic_version")
    con.execute("INSERT INTO alembic_version VALUES (?)", [revision])
    try:
        print(revision, check_revision(database_revision(con)))
    except SchemaError as e:
        print(revision, "refused:", e)
```

## Drill a restore or run any test on a scratch database, never over production

**Applies:** general · **Recorded cases:** 1

A restore drill exists to prove that a dump comes back on the real server, as the real
database owner. A scratch database on that same server proves exactly that, while the
service keeps running and production stays untouched. A drill restored over the live
database proves nothing more, and it takes the service down. It risks a half-restored
production if the restore fails midway, and it loses anything written after the dump. The
same holds for every test, rehearsal, probe or benchmark: it gets a scratch database or a
copy. Production gets only the real work it needs. When a plan offers a choice that
touches production, offer the option that leaves it alone first, with its cost (one
`createdb`, the disk for a copy). A recovery script for a real loss can stay, guarded:
the target typed out, a refusal while the service still has connections, the password
only in the child's environment.

## Measure DuckDB memory in a file database: a `:memory:` database keeps its index buffers pinned

**Applies:** general · **Seen on:** duckdb 2.0.1 · **Caught by:** a probe's out-of-memory error that the program it modelled would not hit · **Recorded cases:** 1

A `:memory:` database has no file to write an ART index's buffers to, so every index built
there stays pinned against `memory_limit`; a file database writes each autocommitted `CREATE
INDEX` out and its buffers become evictable. A memory probe of a program that writes a file
database runs against a file database too (under a disk directory, never tmpfs), or it
measures memory the program never holds. Read `duckdb_memory()` after each step: a flat total
across indexes means nothing builds up.

## Budget a lookup's tail per query shape, not its median: `ORDER BY id LIMIT n` over a rare match walks the primary key

**Applies:** general · **Caught by:** a spike's diagnosis pass, after its verdict · **Recorded cases:** 1

A lookup that orders by the primary key and stops after a few rows
(`WHERE norm(title) = $1 ORDER BY id LIMIT 5`) lets PostgreSQL walk the primary key in
order, filtering each row, if it believes matches are common. Common values in the
column's statistics inflate that estimate for every value. For a rare title, the walk
reads the whole table: seconds instead of microseconds. A query shape that adds an
indexed bound (a year range) flips the plan back to the title index, so the slow plan
only hits some shapes. Forcing custom plans does not cure it; it is the estimate, not
plan caching. Fetch the matches first and sort them after (a subquery or CTE that the
planner cannot flatten into the ordered walk, or an order by an indexed column of the
match). Budget the p95 and the max for every query shape, not only the median: a median
hides a tail carried by a minority shape.

## Alembic's `env.py` passes `disable_existing_loggers=False` to `fileConfig`: the default mutes every logger made before a migration

**Applies:** python · **Seen on:** alembic 1.18.4, pytest 9.0.2, Python 3.14 · **Caught by:** a test that asserts an error is logged, run in the same process after a test that migrates · **Recorded cases:** 1

The `env.py` that `alembic init` writes calls `fileConfig(config.config_file_name)`.
`logging.config.fileConfig` defaults to `disable_existing_loggers=True`: every logger
that exists when it runs, and is not named in `alembic.ini`, gets `disabled = True`.
A module-level `logger = logging.getLogger(__name__)` made at import is muted from then
on, its `logger.exception(...)` silently dropped. Any process that imports the app and
then migrates in process loses the app's error logs: a test suite, a CLI command that
upgrades before it works. Pass `disable_existing_loggers=False`.

```python
# alembic/env.py
from logging.config import fileConfig

config = context.config
if config.config_file_name is not None:
    # The default disables every logger made before this line
    fileConfig(config.config_file_name, disable_existing_loggers=False)
```

## A write tool's dry run saves the list it would change; the write applies that list, never a second scan

**Applies:** general · **Caught by:** a test that patches the scan to raise and runs the write · **Recorded cases:** 1

A data-fixing tool usually has a dry run that counts and a write flag that
changes. When the write recomputes everything the dry run computed, every
expensive read is paid twice, and the rows written are not the rows the
user approved. Let the dry run save its list (a plan file naming the tool
and the target database), and let the write apply only that list, checking
each row against its current state by id; a row that moved is skipped and
counted. Before reusing an old tool for a new task, read what one run costs
and narrow its query to the rows the task needs.

```python
# BAD
def main(write):
    changes = scan_everything()          # minutes of reads
    if not write:
        print(len(changes)); return      # the list is thrown away
    apply(changes)                       # the write ran the same scan again
```

```python
import json
import sqlite3
import tempfile
from pathlib import Path

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE work (id TEXT PRIMARY KEY, kind TEXT)")
db.executemany("INSERT INTO work VALUES (?, ?)", [("w1", "film"), ("w2", "film")])
scans = []


def dry_run(plan: Path, target: str) -> None:
    scans.append(1)                                   # the expensive part, once
    rows = [[w, "film", "music_video"] for (w,) in db.execute("SELECT id FROM work")]
    plan.write_text(json.dumps({"tool": "retype", "target": target, "rows": rows}))


def apply(plan: Path, target: str) -> tuple[int, int]:
    body = json.loads(plan.read_text())
    if body["tool"] != "retype" or body["target"] != target:
        raise SystemExit("plan refused: another tool or another database")
    done = skipped = 0
    for work_id, old, new in body["rows"]:            # no scan: the listed rows only
        cur = db.execute("UPDATE work SET kind = ? WHERE id = ? AND kind = ?",
                         (new, work_id, old))         # checked by id: still the old value
        done, skipped = done + cur.rowcount, skipped + (1 - cur.rowcount)
    return done, skipped


plan = Path(tempfile.mkdtemp()) / "plan.json"
dry_run(plan, "copy")
db.execute("UPDATE work SET kind = 'concert_film' WHERE id = 'w2'")   # moved meanwhile
assert apply(plan, "copy") == (1, 1) and len(scans) == 1
try:
    apply(plan, "production")
except SystemExit as e:
    assert "refused" in str(e)
```

## Alembic batch mode on SQLite rebuilds a table to drop a column, and the rebuild loses AUTOINCREMENT and its sequence

**Applies:** python · **Seen on:** alembic 1.20.0, SQLAlchemy 2.0.52, SQLite 3.54.1 · **Caught by:** a probe that deleted the last row, downgraded one revision and read `sqlite_master` and `sqlite_sequence` · **Recorded cases:** 1

Autogenerate writes SQLite changes as `batch_alter_table`. With the default
`recreate="auto"` Alembic adds a column in place, but rebuilds the table for a
drop: a new table from what it reflects, the rows copied over, the old table
dropped, the new one renamed. Reflection does not report AUTOINCREMENT, so the
new table has none, and the table's row in `sqlite_sequence` goes with the old
one. SQLite then hands out the highest id again after a delete, which is what
AUTOINCREMENT was there to stop. A migration whose upgrade only adds columns
looks fine; its downgrade is the one that rebuilds.

Since SQLite 3.35 `ALTER TABLE DROP COLUMN` runs in place. `recreate="never"`
makes Alembic emit it, and raise rather than rebuild when an operation cannot
run in place. Putting `table_kwargs={"sqlite_autoincrement": True}` on a
rebuild brings the keyword back but not the sequence: it restarts at the
highest id copied, so a deleted last id still comes back.

```python
import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


def drop_note(**batch: object) -> tuple[bool, int | None]:
    """Ids 1 to 3, the last one deleted, then a batch drop of one column: does the table
    still say AUTOINCREMENT, and where does its sequence stand?"""
    engine = sa.create_engine("sqlite://")
    with engine.begin() as con:
        con.exec_driver_sql(
            "create table film (id integer primary key autoincrement, title text, note text)"
        )
        con.exec_driver_sql("insert into film (title) values ('a'), ('b'), ('c')")
        con.exec_driver_sql("delete from film where id = 3")
        op = Operations(MigrationContext.configure(con))
        with op.batch_alter_table("film", **batch) as batch_op:
            batch_op.drop_column("note")
        ddl = con.exec_driver_sql("select sql from sqlite_master where name = 'film'").scalar()
        seq = con.exec_driver_sql(
            "select seq from sqlite_sequence where name = 'film'"
        ).scalar()
    return "AUTOINCREMENT" in ddl.upper(), seq


# the default rebuilds the table: no AUTOINCREMENT, no sequence, id 3 comes back
assert drop_note() == (False, None)
# the keyword back on the rebuild: the sequence restarts at the highest id copied
assert drop_note(table_kwargs={"sqlite_autoincrement": True}) == (True, 2)
# in place (SQLite 3.35 or newer): both kept
assert drop_note(recreate="never") == (True, 3)
print("ok")
```
