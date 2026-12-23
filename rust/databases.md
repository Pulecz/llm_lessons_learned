# Rust: databases

## The first WAL switch of a new SQLite file skips the busy timeout: retry it, and race first opens in a test

**Applies:** general · **Caught by:** none (a test that opens one new file from 8 threads at once) · **Recorded cases:** 1

`PRAGMA journal_mode = WAL` on a file still in rollback mode needs the exclusive lock. Two
connections that switch a new file together each hold a shared lock and wait for the other.
SQLite sees the deadlock and answers `SQLITE_BUSY` ("database is locked") at once, without
calling the busy handler, whatever `busy_timeout` says. Once the file is in WAL the switch
is a no-op, so this bites only first starts: two services of a fresh deploy, or a test
suite. Retry the switch on `SQLITE_BUSY` with a short pause until the busy timeout has
passed, read the mode back, and test the first open with several openers released together
on fresh files, for many rounds.

```rust
use rusqlite::{Connection, ErrorCode};
use std::thread;
use std::time::{Duration, Instant};

/// Switches the file to WAL; `Ok(false)` if SQLite kept another mode. A new file
/// switched by two connections at once answers SQLITE_BUSY without waiting the busy
/// timeout (a lock deadlock skips the busy handler), so the switch is tried again
/// until `wait` has passed.
pub fn switch_to_wal(conn: &Connection, wait: Duration) -> rusqlite::Result<bool> {
    let deadline = Instant::now() + wait;
    loop {
        match conn.query_row("PRAGMA journal_mode = WAL", [], |r| r.get::<_, String>(0)) {
            Ok(mode) => return Ok(mode.eq_ignore_ascii_case("wal")),
            Err(e)
                if e.sqlite_error_code() == Some(ErrorCode::DatabaseBusy)
                    && Instant::now() < deadline =>
            {
                thread::sleep(Duration::from_millis(10));
            }
            Err(e) => return Err(e),
        }
    }
}
```

## A migration reads the schema version inside the write transaction that applies it

**Applies:** general · **Caught by:** none (the race test of the lesson above) · **Recorded cases:** 1

A migrate that reads `PRAGMA user_version` and then opens `BEGIN IMMEDIATE` for each step
lets two programs that start together both read the old version. The second one waits for
the lock, then applies the same step again: "table ... already exists", or worse, an
`ALTER` run twice. Read the version again inside each write transaction. Only one program
holds that lock, so the second finds the step done and stops.

```rust
// BAD: two openers both read 0, and the second applies step 1 again
let found: i64 = conn.query_row("PRAGMA user_version", [], |r| r.get(0))?;
for (i, sql) in STEPS.iter().enumerate().skip(found as usize) {
    let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
```

```rust
use rusqlite::{Connection, TransactionBehavior};

#[derive(Debug)]
pub enum MigrateError {
    Sqlite(rusqlite::Error),
    /// The file was written by a newer program.
    Newer { found: i64, known: usize },
}

impl From<rusqlite::Error> for MigrateError {
    fn from(e: rusqlite::Error) -> Self {
        MigrateError::Sqlite(e)
    }
}

/// Applies the missing steps, one `BEGIN IMMEDIATE` each. The version is read inside
/// the transaction, so a second opener waits for the lock, then finds the step done.
pub fn migrate(conn: &mut Connection, steps: &[&str]) -> Result<(), MigrateError> {
    loop {
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let at: i64 = tx.query_row("PRAGMA user_version", [], |r| r.get(0))?;
        let done = usize::try_from(at).map_err(|_| MigrateError::Newer {
            found: at,
            known: steps.len(),
        })?;
        if done > steps.len() {
            return Err(MigrateError::Newer { found: at, known: steps.len() });
        }
        let Some(sql) = steps.get(done) else {
            return Ok(()); // up to date; dropping `tx` ends the empty transaction
        };
        tx.execute_batch(sql)?;
        tx.pragma_update(None, "user_version", at + 1)?;
        tx.commit()?;
    }
}

#[test]
fn a_second_migrate_finds_the_work_done() {
    let mut conn = Connection::open_in_memory().unwrap();
    let steps = ["CREATE TABLE t (x INTEGER) STRICT;"];
    migrate(&mut conn, &steps).unwrap();
    migrate(&mut conn, &steps).unwrap();
    let version: i64 = conn.query_row("PRAGMA user_version", [], |r| r.get(0)).unwrap();
    assert_eq!(version, 1);
}
```

## An emptied SQLite table gives its ids again: AUTOINCREMENT when they are recorded elsewhere

**Applies:** general · **Caught by:** none (a test that writes again after the table emptied) · **Recorded cases:** 1

`INTEGER PRIMARY KEY` without `AUTOINCREMENT` gives a new row the highest id in the table
plus one. An empty table has no highest id, so the next row gets 1 again. That is fine
until another table keeps those ids: a queue whose consumer records each row's id as a
unique key (so a re-run adds nothing) and then deletes the row. After the first full drain
the next row repeats an id the consumer already holds, is taken for a duplicate and is
dropped without an error. `AUTOINCREMENT` keeps the highest id ever given in
`sqlite_sequence` and never goes below it. On a table that already holds data, rebuild it
with `AUTOINCREMENT` and start its sequence past every id recorded elsewhere;
`sqlite_sequence` takes plain `INSERT` and `UPDATE`.

```rust
// BAD: once the inbox is empty, the next row is id 1 again, an id a post already holds
conn.execute_batch("CREATE TABLE inbox (id INTEGER PRIMARY KEY, url TEXT NOT NULL)")?;
```

```rust
use rusqlite::Connection;

/// The queue a writer fills and the consumer empties. The consumer keeps each row's id as
/// `post.inbox_id`, so an id must never come back: AUTOINCREMENT, with the sequence
/// started past every id a post already holds.
pub fn create_inbox(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS post (id INTEGER PRIMARY KEY, inbox_id INTEGER UNIQUE);
         CREATE TABLE inbox (id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL);
         INSERT INTO sqlite_sequence (name, seq)
         SELECT 'inbox', coalesce(max(inbox_id), 0) FROM post;",
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_emptied_inbox_never_repeats_an_id() {
        let conn = Connection::open_in_memory().unwrap();
        conn.execute_batch(
            "CREATE TABLE post (id INTEGER PRIMARY KEY, inbox_id INTEGER UNIQUE);
             INSERT INTO post (inbox_id) VALUES (41);",
        )
        .unwrap();
        create_inbox(&conn).unwrap();
        conn.execute("INSERT INTO inbox (url) VALUES ('a')", []).unwrap();
        conn.execute("DELETE FROM inbox", []).unwrap();
        conn.execute("INSERT INTO inbox (url) VALUES ('b')", []).unwrap();
        let id: i64 = conn.query_row("SELECT id FROM inbox", [], |r| r.get(0)).unwrap();
        assert_eq!(id, 43);
    }
}
```

## Rows keyed by a file's path are moved where the program logs its file operations, not at each operation

**Applies:** a program that keeps a list about files and also moves them · **Caught by:** counting the places a file manager renames a file · **Recorded cases:** 1

A file manager renames a file in a dozen places: the move, the multi-rename, keep-both, the trash, the restore, each
undo. A call added at each one is forgotten at the thirteenth. If the program keeps a journal for its undo, every one
of them already writes a line with the old and the new path: the update hangs there, and an operation without a line
has no undo either, which is found sooner.

Two rows that trade names are read together before one is written: with the first written over the second, both end up
with the same data. A row under a moved folder is matched by the folder plus a slash, never by a plain prefix (`/a/b`
is not above `/a/bc`).
