# Go: modules

## One library, different rules per operation: test each call you make on each input class

**Applies:** go · **Seen on:** github.com/pdfcpu/pdfcpu v0.13.0 · **Recorded cases:** 1

A library that accepts an input in one call may refuse it in another: the checks live per
operation, not per library. An "add file" step that only counts pages proves nothing about
the merge that comes later. List the input classes your users will feed (plain, encrypted,
damaged), generate a fixture for each in the test, and run every library call the program
makes on every fixture; probe up front and say what will happen before the long operation.

```go
// BAD: page count opened the file when it was added; the merge refuses it
if err := api.MergeCreateFile(paths, out, false, nil); err != nil {
	return err // "this file is encrypted", for the whole merge
}
```

```go
package merge

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/pdfcpu/pdfcpu/pkg/api"
	"github.com/pdfcpu/pdfcpu/pkg/pdfcpu"
	"github.com/pdfcpu/pdfcpu/pkg/pdfcpu/model"
)

// Info is what a file will do in a merge, known before the merge starts.
type Info struct {
	Encrypted     bool // has an /Encrypt dictionary
	NeedsPassword bool // cannot be opened without a user password
}

// Probe reads the file once, the way the merge will, and says which class it is in.
func Probe(path string) (Info, error) {
	ctx, err := api.ReadContextFile(path)
	if err != nil {
		// pdfcpu does not wrap ErrWrongPassword on every path; the text is the fallback.
		if errors.Is(err, pdfcpu.ErrWrongPassword) || strings.Contains(strings.ToLower(err.Error()), "password") {
			return Info{Encrypted: true, NeedsPassword: true}, nil
		}
		return Info{}, err
	}
	return Info{Encrypted: ctx.Encrypt != nil}, nil
}

// Merge decrypts owner-only inputs to temp copies, because MERGECREATE refuses any
// encrypted input, and refuses by name a file that needs a password.
func Merge(inPaths []string, outPath string) error {
	tmp, err := os.MkdirTemp("", "merge-")
	if err != nil {
		return err
	}
	defer func() { _ = os.RemoveAll(tmp) }()
	conf := model.NewDefaultConfiguration() // empty passwords: opens owner-only files
	resolved := make([]string, 0, len(inPaths))
	for i, p := range inPaths {
		info, err := Probe(p)
		switch {
		case err != nil:
			return fmt.Errorf("%s: %w", filepath.Base(p), err)
		case info.NeedsPassword:
			return fmt.Errorf("%s is password-protected and cannot be merged", filepath.Base(p))
		case info.Encrypted:
			plain := filepath.Join(tmp, fmt.Sprintf("%d.pdf", i))
			if err := api.DecryptFile(p, plain, conf); err != nil {
				return fmt.Errorf("could not unlock %s: %w", filepath.Base(p), err)
			}
			resolved = append(resolved, plain)
		default:
			resolved = append(resolved, p)
		}
	}
	return api.MergeCreateFile(resolved, outPath, false, nil)
}
```

## Escape the path in an SQLite file URI: a hash or question mark in it opens another file

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.22 · **Caught by:** a test's second run · **Recorded cases:** 1

A DSN that starts with `file:` is a URI, and three bytes of a path mean something else in it:
go-sqlite3 splits the DSN at the first `?` to read its own parameters, SQLite drops everything
from a `#` (a fragment), and it decodes `%HH`. So `"file:" + path + "?mode=ro"` opens a
different file when the path holds one of them, with no error. Two slashes at the path's start
name a host: `//localhost/t/c.db` opens `/t/c.db`. Write every DSN through one helper that
escapes the three (`%` first) and gives an absolute path an empty host (`file://` before it),
and test it with a directory named with all three.

```go
// BAD: a "#" in path drops the rest of the URI; a "?" splits it in the driver
db, err := sql.Open("sqlite3", "file:"+path+"?mode=ro")
```

```go
// Package sqlfile writes the "file:" URI an SQLite file is opened with.
package sqlfile

import "strings"

// escape writes the bytes a path cannot hold as they are in a "file:" URI:
// "?" starts the query (go-sqlite3 splits the DSN at the first one), "#" a
// fragment, which SQLite drops, and "%" an escape, which SQLite decodes.
var escape = strings.NewReplacer("%", "%25", "?", "%3F", "#", "%23").Replace

// URI is the DSN for the file at path, with query ("" for none). An absolute
// path gets the empty host of "file://", so one that starts with "//" is still
// a path. filepath.Clean is no cure: it opens another file for "link/../x".
func URI(path, query string) string {
	uri := "file:" + escape(path)
	if strings.HasPrefix(path, "/") {
		uri = "file://" + escape(path)
	}
	if query == "" {
		return uri
	}
	return uri + "?" + query
}
```

```go
// file: sqlfile_test.go
package sqlfile

import "testing"

func TestURIEscapesTheURIBytes(t *testing.T) {
	for _, c := range []struct{ path, query, want string }{
		{"a/b.db", "", "file:a/b.db"},
		{"/a/b.db", "mode=ro", "file:///a/b.db?mode=ro"},
		{"/t/x #y ?z %41/c.db", "mode=ro", "file:///t/x %23y %3Fz %2541/c.db?mode=ro"},
		{"//localhost/t/c.db", "", "file:////localhost/t/c.db"}, // not /t/c.db
	} {
		if got := URI(c.path, c.query); got != c.want {
			t.Errorf("URI(%q, %q) = %q, want %q", c.path, c.query, got, c.want)
		}
	}
}
```

## Write a pair's anti-join as NOT EXISTS: SQLite answers (a, b) NOT IN (a list) by walking the whole list for each row

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4), the sqlite3 module on SQLite 3.55.0 · **Caught by:** timing whole pages on a generated catalog of the real size, with the new table filled first · **Recorded cases:** 1

`x NOT IN (SELECT ...)` and `(a, b) IN (SELECT ...)` are one lookup a row in SQLite. `(a, b) NOT IN (SELECT ...)` is not:
for a row that is not in the list SQLite must also know that no listed pair holds a NULL that could match, and it finds
out by reading the list from end to end, NOT NULL columns or not. EXPLAIN QUERY PLAN looks the same as for the quick
forms (LIST SUBQUERY, a bloom filter), so a plan test says nothing. Write the anti-join of a pair as a correlated NOT
EXISTS on an index that starts with the pair, and time a new condition with its table full: on an empty one it is free.

```go
// BAD: for each row that is not in the list, SQLite reads the list to its end
q := "SELECT f.id FROM file_tags f WHERE (f.file_id, f.tag_id) NOT IN" +
	" (SELECT b.file_id, b.tag_id FROM bound b)"
```

```go
// Package unbound lists the file tags that are about nobody.
package unbound

// SQL is the file tags without a row in bound, whose key starts with (file_id,
// tag_id): one probe a row. As a row-value NOT IN it would read the whole of
// bound for each.
const SQL = "SELECT f.id FROM file_tags f WHERE NOT EXISTS" +
	" (SELECT 1 FROM bound b WHERE b.file_id = f.file_id AND b.tag_id = f.tag_id)"
```

## Put a plus before a column that only filters: SQLite takes a sparse index on it and walks every row that has a value

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4), the sqlite3 module on SQLite 3.55.0 · **Caught by:** a golden file of every statement's EXPLAIN QUERY PLAN, read when a new statement joined it · **Recorded cases:** 1

`WHERE parent_id = ? AND noted_at IS NOT NULL` means "this parent's rows that have a date". With an index on `noted_at` SQLite
may start there and walk every dated row of the table for one parent, though the key starts with `parent_id`. It is free while
no row has a date, which is how a new column begins, and grows with every row that gets one; its statistics (ANALYZE) were
taken when the column was empty, so they do not help. A unary plus (`+noted_at IS NOT NULL`) makes the term a filter that no
index can serve. Read the plan of a statement over a column that starts out empty, and time it with the column filled.

```go
// BAD: with an index on noted_at this walks every dated row of the table
q := "SELECT t.name FROM links t WHERE t.parent_id = ? AND t.noted_at IS NOT NULL"
```

```go
// Package dated lists the dated links of one parent.
package dated

// SQL reads the parent's own rows by the key on parent_id; the plus keeps
// SQLite off the index on noted_at, which has the whole table's dates.
const SQL = "SELECT t.name FROM links t WHERE t.parent_id = ? AND +t.noted_at IS NOT NULL"
```

## Write UNION ALL inside an IN list: since SQLite 3.53 a UNION sorts and merges its arms

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.22 (SQLite 3.45.1) to v1.14.52 (SQLite 3.53.4) · **Caught by:** a plan-pin test (EXPLAIN QUERY PLAN of every page's statements against a golden file) · **Recorded cases:** 1

go-sqlite3 carries its own SQLite, so a module bump is a new query planner. SQLite 3.53 runs every UNION, EXCEPT
and INTERSECT as a sort and merge (`MERGE (UNION)` in EXPLAIN QUERY PLAN), where 3.45 dropped duplicates through a
temporary b-tree as the rows came. Each arm now has to hand its rows over in the merge's order: it sorts them, or
the planner trades the arm's selective index for one that reads in that order. Inside `x IN (... UNION ...)` the
dedupe buys nothing, because IN keeps each value once anyway. Write UNION ALL there, keep UNION only where it is the
point (a recursive CTE that stops on a loop of parents), and re-read the pinned plans on every go-sqlite3 bump.

```go
// BAD: under SQLite 3.53 the UNION sorts both arms to merge them
q := "SELECT id FROM media WHERE id IN (SELECT media_id FROM links WHERE artist_id = ?" +
	" UNION SELECT media_id FROM links WHERE credited = ?)"
```

```go
// Package credits lists the files an artist name matches.
package credits

// FilesSQL is the files a name matches: the artist's own links plus the
// links credited as that name. IN keeps each id once, so the halves are joined
// with UNION ALL; a UNION would sort and merge them (SQLite 3.53).
const FilesSQL = "SELECT id FROM media WHERE id IN (" +
	"SELECT media_id FROM links WHERE artist_id = ?" +
	" UNION ALL SELECT media_id FROM links WHERE credited = ?)"
```

```go
// file: credits_test.go
package credits

import (
	"database/sql"
	"path/filepath"
	"strings"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

func TestFilesSQLKeepsBothIndexes(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "c.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	for _, s := range []string{
		"CREATE TABLE media(id INTEGER PRIMARY KEY)",
		"CREATE TABLE links(media_id INTEGER, artist_id INTEGER, credited INTEGER, PRIMARY KEY(media_id, artist_id))",
		"CREATE INDEX idx_artist ON links(artist_id)",
		"CREATE INDEX idx_credited ON links(credited) WHERE credited IS NOT NULL",
	} {
		if _, err := db.Exec(s); err != nil {
			t.Fatal(err)
		}
	}
	rows, err := db.Query("EXPLAIN QUERY PLAN "+FilesSQL, 1, 1)
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := rows.Close(); err != nil {
			t.Error(err)
		}
	}()
	var steps []string
	for rows.Next() {
		var id, parent, unused int
		var detail string
		if err := rows.Scan(&id, &parent, &unused, &detail); err != nil {
			t.Fatal(err)
		}
		steps = append(steps, detail)
	}
	if err := rows.Err(); err != nil {
		t.Fatal(err)
	}
	plan := strings.Join(steps, "\n")
	if strings.Contains(plan, "MERGE") || strings.Contains(plan, "TEMP B-TREE") ||
		!strings.Contains(plan, "idx_artist") || !strings.Contains(plan, "idx_credited") {
		t.Errorf("plan:\n%s", plan)
	}
}
```

## Name the index for a newest-N query: SQLite 3.53 can sort the whole table for ORDER BY id DESC LIMIT ?

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.22 (SQLite 3.45.1) to v1.14.52 (SQLite 3.53.4) · **Caught by:** a benchmark on a copy of a real catalog (the plan pins and the live catalog both looked fine) · **Recorded cases:** 2

`SELECT ... FROM t WHERE state = 'x' ORDER BY id DESC LIMIT ?` has a cheap plan: walk the table newest first and
stop at the limit. Whether SQLite picks it depends on the row counts in `sqlite_stat1`, and sampled statistics
(`PRAGMA analysis_limit`) give each index a different guess at the table's size. Under SQLite 3.53 some of those
guesses make the planner scan another index end to end and sort the whole table for twelve rows, where 3.45 walked
the row id. When a query must stay cheap whatever the statistics say, name the access path: a partial index on the
filter with the order column second, read through `INDEXED BY` with the condition that index needs, or
`NOT INDEXED` to leave only the row id. Probe plans with the arguments bound as the code binds them: with the limit
written in as `LIMIT 12`, both versions picked the sort, so the probe showed no difference between them. The same
sampling misleads a lookup: with `analysis_limit` at 1000, ANALYZE reads about 1,000 entries of an index whose first
column holds a few values, sees one, and writes about 1,001 rows a value. A filter on that column beside a range on
a selective column then walks the few-valued index. Write the few-valued column as `+kind = 'image'`: the unary plus
makes it an expression no index serves, so only the range can lead, and a rename of the index never breaks the
statement as `INDEXED BY` would.

```go
// BAD: the plan depends on the statistics; under SQLite 3.53 it can sort the table
q := "SELECT id, hash FROM media WHERE state = 'library' ORDER BY id DESC LIMIT ?"
```

```go
// Package newest lists the newest files of the library.
package newest

// Schema is the table and the partial index the query reads: the library's
// files in id order.
const Schema = "CREATE TABLE media (id INTEGER PRIMARY KEY, state TEXT, bytes INTEGER, path TEXT, hash BLOB);" +
	"CREATE INDEX idx_media_bytes ON media(bytes, id);" +
	"CREATE INDEX idx_media_path ON media(path, id);" +
	"CREATE INDEX idx_media_library ON media(state || '', id) WHERE state = 'library'"

// NewestSQL names the library index and repeats its expression, so the walk
// stops at the limit whatever sqlite_stat1 says about the table's size.
const NewestSQL = "SELECT id, hash FROM media INDEXED BY idx_media_library" +
	" WHERE state || '' = 'library' AND state = 'library' ORDER BY id DESC LIMIT ?"
```

```go
// file: newest_test.go
package newest

import (
	"database/sql"
	"path/filepath"
	"strings"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

// TestNewestSQLWalksTheIndex plans NewestSQL under sampled statistics whose
// per-index row counts disagree, as analysis_limit leaves them.
func TestNewestSQLWalksTheIndex(t *testing.T) {
	path := filepath.Join(t.TempDir(), "n.db")
	db, err := sql.Open("sqlite3", path)
	if err != nil {
		t.Fatal(err)
	}
	for _, s := range append(strings.Split(Schema, ";"),
		"ANALYZE",
		"DELETE FROM sqlite_stat1",
		"INSERT INTO sqlite_stat1 VALUES ('media', 'idx_media_bytes', '3000000 1 1')",
		"INSERT INTO sqlite_stat1 VALUES ('media', 'idx_media_path', '14000000 1 1')",
	) {
		if _, err := db.Exec(s); err != nil {
			t.Fatal(s, err)
		}
	}
	if err := db.Close(); err != nil { // statistics load when a connection opens
		t.Fatal(err)
	}
	db, err = sql.Open("sqlite3", path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	rows, err := db.Query("EXPLAIN QUERY PLAN "+NewestSQL, 12) // bound, as the code binds it
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := rows.Close(); err != nil {
			t.Error(err)
		}
	}()
	var steps []string
	for rows.Next() {
		var id, parent, unused int
		var detail string
		if err := rows.Scan(&id, &parent, &unused, &detail); err != nil {
			t.Fatal(err)
		}
		steps = append(steps, detail)
	}
	if err := rows.Err(); err != nil {
		t.Fatal(err)
	}
	plan := strings.Join(steps, "\n")
	if strings.Contains(plan, "TEMP B-TREE") || !strings.Contains(plan, "idx_media_library") {
		t.Errorf("plan:\n%s", plan)
	}
}
```

## Fill every index a benchmark copy's real data fills: SQLite 3.53 writes a stat row for an empty partial index, 3.45 none

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.22 (SQLite 3.45.1) to v1.14.52 (SQLite 3.53.4) · **Caught by:** a benchmark that two machines agreed on and a third did not reproduce · **Recorded cases:** 1

A partial index holds only the rows its `WHERE` admits. In a generated benchmark database that leaves a column
empty, the index is empty too, and a count through it costs nothing, a plan the real data never offers. Whether
the planner takes it depends on who ran `ANALYZE`: SQLite 3.53 writes `0 0` for the empty index, so the planner
knows and takes it; SQLite 3.45 writes no row at all, so the planner guesses and goes elsewhere. The same
database, analysed by two versions, times the same query two ways. Generate every column a partial index reads at
the real data's share, and check after `ANALYZE` that no index is empty that the real database fills.

```go
// BAD: the generator leaves the column a partial index reads empty
_, err := db.Exec("INSERT INTO media(id, kind) VALUES(?, 'video')", id) // video_phash stays NULL for every row
```

```go
// Package benchshape checks a generated benchmark database against the real one's shape.
package benchshape

import "database/sql"

// EmptyIndexes runs ANALYZE and lists the indexes it found empty: SQLite 3.53
// writes their stat as "0 ...", SQLite 3.45 writes no row for them.
func EmptyIndexes(db *sql.DB) (names []string, err error) {
	if _, err := db.Exec("ANALYZE"); err != nil {
		return nil, err
	}
	rows, err := db.Query(`SELECT m.name FROM sqlite_master m
		LEFT JOIN sqlite_stat1 s ON s.idx = m.name
		WHERE m.type = 'index' AND m.name NOT LIKE 'sqlite_autoindex%'
		AND (s.stat IS NULL OR s.stat = '0' OR s.stat LIKE '0 %') ORDER BY m.name`)
	if err != nil {
		return nil, err
	}
	defer func() {
		if cerr := rows.Close(); err == nil {
			err = cerr
		}
	}()
	for rows.Next() {
		var n string
		if err := rows.Scan(&n); err != nil {
			return nil, err
		}
		names = append(names, n)
	}
	return names, rows.Err()
}
```

```go
// file: benchshape_test.go
package benchshape

import (
	"database/sql"
	"path/filepath"
	"slices"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

// TestEmptyIndexes finds the empty partial index, and no longer once one row fills it.
func TestEmptyIndexes(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "b.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	for _, s := range []string{
		"CREATE TABLE media (id INTEGER PRIMARY KEY, kind TEXT, video_phash TEXT)",
		"CREATE INDEX idx_media_kind ON media(kind, id)",
		"CREATE INDEX idx_media_video_phash ON media(video_phash) WHERE video_phash IS NOT NULL",
		"WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 1000) INSERT INTO media SELECT i, 'video', NULL FROM n",
	} {
		if _, err := db.Exec(s); err != nil {
			t.Fatal(s, err)
		}
	}
	got, err := EmptyIndexes(db)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(got, []string{"idx_media_video_phash"}) {
		t.Errorf("empty: %v", got)
	}
	if _, err := db.Exec("UPDATE media SET video_phash = 'ab' WHERE id = 1"); err != nil {
		t.Fatal(err)
	}
	if got, err = EmptyIndexes(db); err != nil || len(got) != 0 {
		t.Errorf("empty after a row: %v, %v", got, err)
	}
}
```

## Walk a big-blob SQLite table by its key index alone: selecting any other column reads every row

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4) · **Recorded cases:** 1

A table such as `thumbs (hash BLOB PRIMARY KEY, webp BLOB)` is a rowid table: the key sits in an automatic index,
sorted and small, and each picture in its table row, spread over the whole file. `SELECT hash, length(webp) FROM
thumbs ORDER BY hash` walks the index and then looks up the table row of every key for the length: one random
read a row. `length()` skips a blob's overflow pages, not its row. Select the key alone, with `rowid` if the rows
are needed later (every index entry holds it), so the walk never leaves the index; decide which rows to keep; then
read the other column for those rows only, sorted by rowid, the order of the file. A test store of a few thousand
small rows fits in the page cache and shows nothing: assert the walk's plan says `COVERING INDEX`. And when the
pool has one connection (`SetMaxOpenConns(1)`), an open cursor holds it: a long walk gets a read-only connection
of its own.

```go
// BAD: webp is in the table row, so every key costs a random read
rows, err := db.Query("SELECT hash, length(webp) FROM thumbs ORDER BY hash")
```

```go
// Package thumbwalk lists the thumbnails no file owns, in a store whose rows
// each hold a large picture.
package thumbwalk

import (
	"database/sql"
	"fmt"
	"sort"
)

// Schema is the store: a rowid table, so the key lives in an automatic index
// and the picture in the table row.
const Schema = "CREATE TABLE thumbs (hash BLOB PRIMARY KEY, webp BLOB NOT NULL)"

// WalkSQL reads the key index alone: each index entry holds the key and the
// rowid, so no table row is read.
const WalkSQL = "SELECT rowid, hash FROM thumbs ORDER BY hash"

// Orphan is a thumbnail no file owns, and its size.
type Orphan struct {
	Hash  []byte
	Rowid int64
	Bytes int64
}

// Orphans walks the keys, keeps those owned says no to, then reads the sizes
// of the kept ones only, in rowid order. owned must not query db: on a pool
// of one connection it would wait for the open walk.
func Orphans(db *sql.DB, owned func(hash []byte) bool) ([]Orphan, error) {
	out, err := walk(db, owned)
	if err != nil {
		return nil, err
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Rowid < out[j].Rowid })
	for i := range out {
		q := "SELECT length(webp) FROM thumbs WHERE rowid = ?"
		if err := db.QueryRow(q, out[i].Rowid).Scan(&out[i].Bytes); err != nil {
			return nil, fmt.Errorf("the size of a thumbnail: %w", err)
		}
	}
	return out, nil
}

// walk is the keys no file owns; the cursor is closed when it returns.
func walk(db *sql.DB, owned func(hash []byte) bool) (out []Orphan, err error) {
	rows, err := db.Query(WalkSQL)
	if err != nil {
		return nil, err
	}
	defer func() {
		if cerr := rows.Close(); cerr != nil && err == nil {
			err = cerr
		}
	}()
	for rows.Next() {
		var o Orphan
		if err := rows.Scan(&o.Rowid, &o.Hash); err != nil {
			return nil, err
		}
		if !owned(o.Hash) {
			out = append(out, o)
		}
	}
	return out, rows.Err()
}
```

```go
// file: thumbwalk_test.go
package thumbwalk

import (
	"database/sql"
	"path/filepath"
	"strings"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

// plan is a statement's query plan, one step a line.
func plan(t *testing.T, db *sql.DB, query string) string {
	t.Helper()
	rows, err := db.Query("EXPLAIN QUERY PLAN " + query)
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := rows.Close(); err != nil {
			t.Error(err)
		}
	}()
	var steps []string
	for rows.Next() {
		var id, parent, unused int
		var detail string
		if err := rows.Scan(&id, &parent, &unused, &detail); err != nil {
			t.Fatal(err)
		}
		steps = append(steps, detail)
	}
	if err := rows.Err(); err != nil {
		t.Fatal(err)
	}
	return strings.Join(steps, "\n")
}

// TestOrphansWalkTheKeyIndex: the walk stays in the key index (with the
// length in it, it would not), and the sizes are those of the orphans.
func TestOrphansWalkTheKeyIndex(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "thumbs.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	if _, err := db.Exec(Schema); err != nil {
		t.Fatal(err)
	}
	for _, k := range []string{"owned", "gone-1", "gone-2"} {
		if _, err := db.Exec("INSERT INTO thumbs VALUES (?, ?)", []byte(k), make([]byte, 100+len(k))); err != nil {
			t.Fatal(err)
		}
	}
	if p := plan(t, db, WalkSQL); !strings.Contains(p, "COVERING INDEX") {
		t.Errorf("the walk leaves the key index:\n%s", p)
	}
	if p := plan(t, db, "SELECT hash, length(webp) FROM thumbs ORDER BY hash"); strings.Contains(p, "COVERING INDEX") {
		t.Errorf("the length stays in the index (a cheaper SQLite?):\n%s", p)
	}
	got, err := Orphans(db, func(h []byte) bool { return string(h) == "owned" })
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 2 || got[0].Bytes != 106 || got[1].Bytes != 106 {
		t.Errorf("orphans %+v, want the two gone keys of 106 bytes", got)
	}
}
```

## Read a sorted page's ids first when most rows tie: SQLite computes each competing row's whole select list

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4) · **Caught by:** a timing of the page against its bar (608 ms where 500 was the bar) · **Recorded cases:** 1

`SELECT <columns> FROM t ORDER BY key DESC, id DESC LIMIT 48` keeps the best 48 rows while it reads, and it computes
a row's whole select list, correlated subqueries included, before it knows whether the row stays. When most rows tie
on the key and the tie-break runs against the order the rows are read in (the highest ids wanted, the table read
from the lowest), every new row beats the worst one held: every row's select list is computed and thrown away. Sort
the ids alone in a subquery, then join the page's rows and order those again: the key is asked again for the page's
rows only. A test table with distinct keys never shows it; time the page on data with the ties the real data has.
The parts of such a statement are the program's own constants: a request names a sort key, and a switch picks its
ORDER BY.

```go
// BAD: with the key tied, every row's columns are computed while it sorts
q := "SELECT " + cardColumns + " FROM media m WHERE m.kind = 'video' ORDER BY " + key + " DESC, m.id DESC LIMIT ?"
```

```go
// Package idsfirst reads one page of a list sorted by a key most rows tie on.
package idsfirst

import "fmt"

// sqlText goes into a statement as it is. Another package can pass only a
// constant for it: a string variable, a request's text, does not compile.
type sqlText string

// Order is the ORDER BY of a sort key that a request named.
func Order(key string) (sqlText, error) {
	switch key {
	case "newest":
		return "t.id DESC", nil
	case "value":
		return "COALESCE(t.v, -1) DESC, t.id DESC", nil
	}
	return "", fmt.Errorf("no sort key %q", key)
}

// PageSQL is the page's statement: the ids sorted alone in a subquery, then
// the page's rows joined and ordered again, so cols is computed for the
// page's rows only. cols, where and order name the table's columns through t;
// a value in where is a "?". The statement takes where's values, the limit and
// the offset.
func PageSQL(cols, table, where, order sqlText) string {
	inner := fmt.Sprintf("SELECT t.id AS pid FROM %s t WHERE %s ORDER BY %s LIMIT ? OFFSET ?", table, where, order)
	return fmt.Sprintf("SELECT %s FROM (%s) pg CROSS JOIN %s t ON t.id = pg.pid ORDER BY %s", cols, inner, table, order)
}
```

```go
// file: idsfirst_test.go
package idsfirst

import (
	"database/sql"
	"fmt"
	"path/filepath"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

// page is the first column of each row of a page.
func page(t *testing.T, db *sql.DB, query string, limit, offset int) []int64 {
	t.Helper()
	rows, err := db.Query(query, limit, offset)
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := rows.Close(); err != nil {
			t.Error(err)
		}
	}()
	var out []int64
	for rows.Next() {
		var id, n int64
		if err := rows.Scan(&id, &n); err != nil {
			t.Fatal(err)
		}
		out = append(out, id)
	}
	if err := rows.Err(); err != nil {
		t.Fatal(err)
	}
	return out
}

// TestPageSQLKeepsTheOrder: on a list where most rows tie, every page read
// ids first is the single statement's page.
func TestPageSQLKeepsTheOrder(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "items.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	if _, err := db.Exec("CREATE TABLE items (id INTEGER PRIMARY KEY, v INTEGER)"); err != nil {
		t.Fatal(err)
	}
	for i := 1; i <= 200; i++ {
		var v any // most rows have no value and tie
		if i%17 == 0 {
			v = i % 5
		}
		if _, err := db.Exec("INSERT INTO items(id, v) VALUES(?, ?)", i, v); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := Order("t.id; DROP TABLE items"); err == nil {
		t.Error("a request's text was taken as a sort key")
	}
	order, err := Order("value")
	if err != nil {
		t.Fatal(err)
	}
	const cols = "t.id, (SELECT COUNT(*) FROM items x WHERE x.v = t.v)"
	single := "SELECT " + cols + " FROM items t WHERE 1=1 ORDER BY " + string(order) + " LIMIT ? OFFSET ?"
	for offset := 0; offset < 200; offset += 7 {
		want := page(t, db, single, 10, offset)
		got := page(t, db, PageSQL(cols, "items", "1=1", order), 10, offset)
		if fmt.Sprint(got) != fmt.Sprint(want) || len(want) == 0 {
			t.Fatalf("offset %d: %v, the single statement's %v", offset, got, want)
		}
	}
}
```

## Add a measured amount into a per-second event row: INSERT OR IGNORE drops the second one

**Applies:** go · **Caught by:** a test that records two amounts in the same second and reads the sum · **Recorded cases:** 1

An event table keyed on a whole-second timestamp (`UNIQUE (item, user, kind, ts)`) is right for a count: a second
view in the same second is a double click, and `INSERT OR IGNORE` keeps one. It is wrong for an amount (seconds
watched, bytes read): two amounts in one second are both real, and OR IGNORE throws the second away, together with
whatever the code updates only "when a row went in". Write the amount with `ON CONFLICT (...) DO UPDATE SET amount
= amount + excluded.amount` and update the running total every time.

```go
// BAD: the second dwell of the same second is dropped, and the total with it
res, err := db.Exec("INSERT OR IGNORE INTO events(item, kind, ts, secs) VALUES(?, 'dwell', ?, ?)", item, ts, secs)
if n, _ := res.RowsAffected(); err == nil && n > 0 {
	_, err = db.Exec("UPDATE totals SET secs = secs + ? WHERE item = ?", secs, item)
}
```

```go
// Package dwell records seconds watched as events of whole seconds.
package dwell

import "database/sql"

// Add records secs watched of item at second ts. A second amount in the same
// second adds to that second's row; the total grows every time.
func Add(db *sql.DB, item, ts, secs int64) error {
	if _, err := db.Exec(`INSERT INTO events(item, kind, ts, secs) VALUES(?, 'dwell', ?, ?)
		ON CONFLICT(item, kind, ts) DO UPDATE SET secs = secs + excluded.secs`, item, ts, secs); err != nil {
		return err
	}
	_, err := db.Exec(`INSERT INTO totals(item, secs) VALUES(?, ?)
		ON CONFLICT(item) DO UPDATE SET secs = secs + excluded.secs`, item, secs)
	return err
}
```

```go
// file: dwell_test.go
package dwell

import (
	"database/sql"
	"path/filepath"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

func TestTwoDwellsInOneSecondAdd(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "d.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	for _, s := range []string{
		"CREATE TABLE events(item INTEGER, kind TEXT, ts INTEGER, secs INTEGER, UNIQUE(item, kind, ts))",
		"CREATE TABLE totals(item INTEGER PRIMARY KEY, secs INTEGER NOT NULL)",
	} {
		if _, err := db.Exec(s); err != nil {
			t.Fatal(err)
		}
	}
	for _, secs := range []int64{7, 2} {
		if err := Add(db, 1, 1700000000, secs); err != nil {
			t.Fatal(err)
		}
	}
	var rows, inRows, total int64
	if err := db.QueryRow("SELECT COUNT(*), SUM(secs) FROM events").Scan(&rows, &inRows); err != nil {
		t.Fatal(err)
	}
	if err := db.QueryRow("SELECT secs FROM totals WHERE item = 1").Scan(&total); err != nil {
		t.Fatal(err)
	}
	if rows != 1 || inRows != 9 || total != 9 {
		t.Fatalf("%d rows holding %d s, total %d s; want 1 row, 9 s, 9 s", rows, inRows, total)
	}
}
```

## Take a Starlark value by its type, never through `String()`: bytes print as their literal

**Applies:** go · **Seen on:** go.starlark.net v0.0.0-20260326113308-fadfc96def35 · **Recorded cases:** 1

`Value.String()` in go.starlark.net is the value's Starlark spelling, not its content: a
string comes back quoted, a `Bytes` as `b"\x80\xff"`, an int as its digits. A helper that
trims the quotes off `String()` reads right for every string a test passes and writes the
literal for anything else. Take each type a builtin accepts in a type switch (`string(c)`
for `String` and `Bytes`), and return an error for every other type.

```go
// BAD: the text for a string, the b"..." spelling for bytes, "42" for an int
props[k] = strings.Trim(v.String(), `"`)
```

```go
package policy

import (
	"fmt"

	"go.starlark.net/starlark"
)

// Text returns a builtin argument's content: a string's text or a bytes
// value's bytes, never their spelling. Any other type is an error.
func Text(name string, v starlark.Value) (string, error) {
	switch c := v.(type) {
	case starlark.String:
		return string(c), nil
	case starlark.Bytes:
		return string(c), nil
	default:
		return "", fmt.Errorf("%s must be a string or bytes, not %s", name, v.Type())
	}
}
```

```go
// file: text_test.go
package policy

import (
	"testing"

	"go.starlark.net/starlark"
)

func TestText(t *testing.T) {
	got, err := Text("content", starlark.Bytes("\x00\x80\xff"))
	if err != nil || got != "\x00\x80\xff" {
		t.Fatalf("bytes: %q, %v", got, err)
	}
	if s := starlark.Bytes("\x80").String(); s == "\x80" {
		t.Fatalf("String() of bytes is its content now; the lesson no longer holds: %q", s)
	}
	if _, err := Text("content", starlark.MakeInt(42)); err == nil {
		t.Fatal("an int was taken as text")
	}
}
```

## Keep a matched row at the write with a fill-only upsert: overwriting it and putting it back after keeps the overwrite when anything stops between

**Applies:** general · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 · **Recorded cases:** 1

When an import may meet rows that already exist and must not change them (a second source joined onto the
first), decide that in the statement that writes. An upsert can keep a filled value and take the new one only
where the row has none: `col = COALESCE(NULLIF(t.col, ''), excluded.col)`. The tempting other shape, read the
rows, let the import overwrite them, write the saved values back at the end, is two writes with a gap: a crash,
a failed later step or Ctrl+C in that gap keeps the overwrite, and the write back also reverts any edit made to
those rows meanwhile. A copy-back also has to know which columns it may write: `SELECT *` returns generated
columns, and an UPDATE of one fails (`cannot UPDATE generated column`). A test seeds the fields the restore
would carry: a row whose generated column is NULL passes the copy-back that fails on real data.

```go
// BAD: the import overwrites, a later step is meant to put the old values back
_, err := db.Exec(`INSERT INTO artists(id, name, country) VALUES(?, ?, ?)
	ON CONFLICT(id) DO UPDATE SET name = excluded.name, country = excluded.country`, id, name, country)
```

```go
// Package fillrow writes a second source's rows onto existing ones without
// changing a filled value.
package fillrow

import (
	"database/sql"
	"strings"
)

// Columns an import writes; the key is id. They go into the statement as they
// are: names written here, never an import file's header.
var Columns = []string{"name", "country", "details"}

// UpsertSQL is the statement for one row: on a new id it inserts; on an
// existing one it fills only the columns that are NULL or empty there.
func UpsertSQL() string {
	set := make([]string, len(Columns))
	for i, c := range Columns {
		set[i] = c + " = COALESCE(NULLIF(artists." + c + ", ''), excluded." + c + ")"
	}
	return "INSERT INTO artists(id, " + strings.Join(Columns, ", ") + ") VALUES(?, ?, ?, ?) " +
		"ON CONFLICT(id) DO UPDATE SET " + strings.Join(set, ", ")
}

// Upsert writes one row of the second source.
func Upsert(db *sql.DB, id int64, name, country, details sql.NullString) error {
	_, err := db.Exec(UpsertSQL(), id, name, country, details)
	return err
}
```

```go
// file: fillrow_test.go
package fillrow

import (
	"database/sql"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

func TestUpsertKeepsFilledValues(t *testing.T) {
	db, err := sql.Open("sqlite3", ":memory:")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	db.SetMaxOpenConns(1)
	if _, err := db.Exec(`CREATE TABLE artists(id INTEGER PRIMARY KEY, name TEXT, country TEXT, details TEXT)`); err != nil {
		t.Fatal(err)
	}
	if _, err := db.Exec(`INSERT INTO artists VALUES(1, 'Ada', 'US', '')`); err != nil {
		t.Fatal(err)
	}
	str := func(s string) sql.NullString { return sql.NullString{String: s, Valid: true} }
	// The second source: another name, no country, details the first lacks.
	if err := Upsert(db, 1, str("Ada Two"), sql.NullString{}, str("from the second source")); err != nil {
		t.Fatal(err)
	}
	var name, country, details string
	if err := db.QueryRow(`SELECT name, country, details FROM artists WHERE id = 1`).Scan(&name, &country, &details); err != nil {
		t.Fatal(err)
	}
	if name != "Ada" || country != "US" || details != "from the second source" {
		t.Errorf("row = %q %q %q, want the filled name and country kept, the empty details filled", name, country, details)
	}
	// A new id is a plain insert.
	if err := Upsert(db, 2, str("Grace"), str("DE"), sql.NullString{}); err != nil {
		t.Fatal(err)
	}
	if err := db.QueryRow(`SELECT name FROM artists WHERE id = 2`).Scan(&name); err != nil || name != "Grace" {
		t.Errorf("new row: %q, %v", name, err)
	}
}
```

## Read what a handler needs before its row cursor opens: on a pool of one connection a query inside it waits forever

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4), go 1.27.4 · **Caught by:** a real-browser test (the page never loaded) · **Recorded cases:** 2

`db.SetMaxOpenConns(1)` is the usual pool for an SQLite file written by one process: one writer, no `SQLITE_BUSY`.
An open `*sql.Rows` holds its connection until `Close`. Any other query through the same `*sql.DB` while it is open
(a helper that reads a setting, a count, a lookup per row) asks the pool for a connection, and the only one is held
by the cursor, which the caller closes only after the helper returns. `database/sql` waits for a free connection for
as long as the context allows; a request context has no deadline, so the request waits forever: no error, no log
line, the page never answers. Read every value the handler needs before the cursor opens (or after it closes), or
collect the rows into a slice first. An open `*sql.Tx` holds its connection the same way: a callback that writes
through the `*sql.DB` while the transaction is open (a job's progress report, an audit line) waits for it too, so
call it before `Begin` or after `Commit`. A test that asks the handler under a deadline turns the hang into a
failure.
The same pool rule makes a long walk take a connection of its own: see
[Walk a big-blob SQLite table by its key index alone](#walk-a-big-blob-sqlite-table-by-its-key-index-alone-selecting-any-other-column-reads-every-row).

```go
// BAD: settingOff asks the pool for the connection the open cursor holds
rows, err := db.QueryContext(ctx, "SELECT title FROM markers ORDER BY id")
for rows.Next() {
	// ...
}
off, err := settingOff(ctx, db, user)
```

```go
// Package wallpage builds a page from a row cursor and a per-user setting, on
// a catalog whose pool holds one connection.
package wallpage

import (
	"context"
	"database/sql"
	"errors"
)

// Page is the wall's titles and the user's switch.
type Page struct {
	Titles []string
	Off    bool
}

// Load reads the setting first, then walks the rows: on a pool of one
// connection a query while the cursor is open waits for the cursor's own
// connection.
func Load(ctx context.Context, db *sql.DB, user int64) (p Page, err error) {
	if p.Off, err = settingOff(ctx, db, user); err != nil {
		return p, err
	}
	rows, err := db.QueryContext(ctx, "SELECT title FROM markers ORDER BY id")
	if err != nil {
		return p, err
	}
	defer func() {
		if cerr := rows.Close(); cerr != nil && err == nil {
			err = cerr
		}
	}()
	for rows.Next() {
		var t string
		if err := rows.Scan(&t); err != nil {
			return p, err
		}
		p.Titles = append(p.Titles, t)
	}
	return p, rows.Err()
}

func settingOff(ctx context.Context, db *sql.DB, user int64) (bool, error) {
	var v string
	q := "SELECT value FROM settings WHERE user = ? AND key = 'sweep'"
	err := db.QueryRowContext(ctx, q, user).Scan(&v)
	if errors.Is(err, sql.ErrNoRows) {
		return false, nil
	}
	return v == "off", err
}
```

```go
// file: wallpage_test.go
package wallpage

import (
	"context"
	"database/sql"
	"errors"
	"path/filepath"
	"testing"
	"time"

	_ "github.com/mattn/go-sqlite3"
)

func open(t *testing.T) *sql.DB {
	t.Helper()
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "c.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = db.Close() })
	db.SetMaxOpenConns(1)
	for _, q := range []string{
		"CREATE TABLE markers (id INTEGER PRIMARY KEY, title TEXT NOT NULL)",
		"CREATE TABLE settings (user INTEGER, key TEXT, value TEXT)",
		"INSERT INTO markers (title) VALUES ('one'), ('two')",
		"INSERT INTO settings VALUES (1, 'sweep', 'off')",
	} {
		if _, err := db.Exec(q); err != nil {
			t.Fatal(err)
		}
	}
	return db
}

// The hang itself: a query while a cursor is open gets no connection; the
// deadline ends a wait a request without one would never end.
func TestQueryInsideCursorWaits(t *testing.T) {
	db := open(t)
	rows, err := db.Query("SELECT title FROM markers")
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = rows.Close() }()
	ctx, cancel := context.WithTimeout(context.Background(), 200*time.Millisecond)
	defer cancel()
	if _, err := settingOff(ctx, db, 1); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("a query inside an open cursor: %v, want a wait past the deadline", err)
	}
}

func TestLoadAnswers(t *testing.T) {
	db := open(t)
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	p, err := Load(ctx, db, 1)
	if err != nil {
		t.Fatal(err)
	}
	if !p.Off || len(p.Titles) != 2 {
		t.Fatalf("got %+v, want the switch off and two titles", p)
	}
}
```

## Read a batch before its SQLite transaction opens: a writer that reads files with the lock held starves every other process's writes

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4), go 1.27.4 · **Recorded cases:** 1

SQLite lets one connection write at a time, and a writer holds the lock from its first write to its commit. A batch
job that opens its transaction at the first write and then reads files, calls a process or the network before its
next write holds the lock for the whole batch, and takes it again the moment it commits. Another process's writers
sleep between their busy retries, almost never catch it free, and fail at their busy timeout. Read the batch with
nothing open, then write it in one short transaction. And never drop a state write's error: under such a lock it turns
a timeout into a row that says something false for good.

```go
// BAD: the transaction opens at the first write and stays open while the next 199 files are read
for _, it := range items {
	m := readPicture(it) // file I/O with the write lock held
	if tx == nil {
		tx, _ = db.Begin()
	}
	tx.Exec("UPDATE media SET title = ? WHERE id = ? AND title = ''", m.Title, it.ID)
	if pending++; pending >= 200 {
		tx.Commit()
		tx, pending = nil, 0
	}
}
```

```go
// Package backfill writes what a slow read finds, in batches, on a database
// another process writes too.
package backfill

import (
	"context"
	"database/sql"
)

// found is one item's result, read before any transaction opens.
type found struct {
	id    int64
	title string
}

// Run reads each batch with no transaction open, then writes it in one short
// transaction: the write lock is free while the next batch is read.
func Run(ctx context.Context, db *sql.DB, ids []int64, read func(int64) (string, error), batch int) error {
	pending := make([]found, 0, batch)
	flush := func() error {
		if len(pending) == 0 {
			return nil
		}
		tx, err := db.BeginTx(ctx, nil)
		if err != nil {
			return err
		}
		for _, f := range pending {
			if _, err := tx.ExecContext(ctx, "UPDATE media SET title = ? WHERE id = ? AND title = ''", f.title, f.id); err != nil {
				_ = tx.Rollback()
				return err
			}
		}
		pending = pending[:0]
		return tx.Commit()
	}
	for _, id := range ids {
		title, err := read(id) // seconds of file reads, no lock held
		if err != nil {
			continue
		}
		if pending = append(pending, found{id: id, title: title}); len(pending) >= batch {
			if err := flush(); err != nil {
				return err
			}
		}
	}
	return flush()
}
```

## Put a JSON id list first with CROSS JOIN: with statistics SQLite can walk the whole list once per row of the big table

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4) · **Recorded cases:** 1

Passing ids as one JSON parameter (`FROM json_each(?) j JOIN members ON members.group_id = j.value`) reads as "for each
id". The planner is free to turn it round, and it does so when the statistics say the id finds many rows and a GROUP BY
or ORDER BY starts with the joined column: it walks the big table in that order and, for each row, the whole list, since
a virtual table has no index on its value. Rows times ids. `CROSS JOIN` keeps the written order in SQLite and changes
nothing else. The plan names the fault: `SCAN j VIRTUAL TABLE` stands under another loop.

```go
// BAD: once ANALYZE has seen large groups, the list is walked for every member
q := "SELECT gm.group_id, m.width, COUNT(*) FROM json_each(?) j JOIN members gm ON gm.group_id = j.value" +
	" JOIN media m ON m.id = gm.media_id GROUP BY gm.group_id, m.width"
```

```go
// Package sizes reads how the files of some groups are sized.
package sizes

// SizesSQL counts the files of each listed group by width. CROSS JOIN keeps the
// list outermost; with JOIN the planner may walk it once per member.
const SizesSQL = "SELECT gm.group_id, m.width, COUNT(*) FROM json_each(?) j CROSS JOIN members gm ON gm.group_id = j.value" +
	" JOIN media m ON m.id = gm.media_id GROUP BY gm.group_id, m.width"
```

```go
// file: sizes_test.go
package sizes

import (
	"database/sql"
	"path/filepath"
	"strings"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

func TestSizesWalksTheListFirst(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "s.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	for _, s := range []string{
		"CREATE TABLE media(id INTEGER PRIMARY KEY, width INTEGER)",
		"CREATE TABLE members(group_id INTEGER, media_id INTEGER, PRIMARY KEY(group_id, media_id))",
		"WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i < 7500) INSERT INTO media SELECT i, i%7 FROM n",
		"INSERT INTO members SELECT id/150, id FROM media",
		"ANALYZE", // the statistics that turn the plain JOIN round
	} {
		if _, err := db.Exec(s); err != nil {
			t.Fatal(err)
		}
	}
	var id, parent, unused int
	var first string
	if err := db.QueryRow("EXPLAIN QUERY PLAN "+SizesSQL, "[1,2,3]").Scan(&id, &parent, &unused, &first); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(first, "VIRTUAL TABLE") {
		t.Errorf("the first loop is %q, want the list", first)
	}
}
```

## Triggers that keep rows equal start each other: every insert in them takes OR IGNORE

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4) · **Caught by:** a test with three rows in the set, then a few hundred random changes compared after each one · **Recorded cases:** 1

A trigger that copies a row to the others of its set is itself a change. SQLite does not let a trigger start itself
(`recursive_triggers` is off), but the UPDATE trigger starts the INSERT trigger, and both try to write the same row: the
second one fails on the primary key and takes the person's statement down with it. `INSERT OR IGNORE` in every trigger
body makes "already there" an answer. A set of two never shows it: the third row is where two paths meet.

```go
// BAD: with three files in a set the second trigger meets a row the first one made
trigger := "CREATE TRIGGER share AFTER INSERT ON file_tags BEGIN INSERT INTO file_tags SELECT ... ; END"
```

```go
// Package share keeps the tags of the files of one set equal.
package share

// Schema puts a tag that one file of a set gets on all of them, for an insert and for a changed row.
var Schema = []string{
	"CREATE TABLE sets(file INTEGER PRIMARY KEY, id INTEGER)",
	"CREATE TABLE file_tags(file INTEGER, tag INTEGER, PRIMARY KEY(file, tag))",
	"CREATE TRIGGER share_new AFTER INSERT ON file_tags BEGIN " + toTheOthers + " END",
	"CREATE TRIGGER share_changed AFTER UPDATE ON file_tags BEGIN " + toTheOthers + " END",
}

const toTheOthers = "INSERT OR IGNORE INTO file_tags(file, tag) SELECT o.file, NEW.tag FROM sets s" +
	" JOIN sets o ON o.id = s.id AND o.file <> s.file WHERE s.file = NEW.file;"
```

```go
// file: share_test.go
package share

import (
	"database/sql"
	"path/filepath"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

func TestThreeFilesShare(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "s.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if err := db.Close(); err != nil {
			t.Error(err)
		}
	})
	steps := append([]string{}, Schema...)
	steps = append(steps, "INSERT INTO sets VALUES(1, 1), (2, 1), (3, 1)",
		"INSERT INTO file_tags VALUES(1, 7)", "UPDATE file_tags SET tag = 8 WHERE file = 1")
	for _, s := range steps {
		if _, err := db.Exec(s); err != nil {
			t.Fatalf("%s: %v", s, err)
		}
	}
	var n int
	if err := db.QueryRow("SELECT COUNT(*) FROM file_tags WHERE tag = 8").Scan(&n); err != nil {
		t.Fatal(err)
	}
	if n != 3 {
		t.Errorf("tag 8 is on %d files, want all three", n)
	}
}
```

## Count from the index alone: ask the column it lacks as a list of the ids that are out

**Applies:** go · **Seen on:** github.com/mattn/go-sqlite3 v1.14.52 (SQLite 3.53.4) · **Caught by:** a timing with the database dropped from the page cache; a plan test that wants `COVERING INDEX` in every line · **Recorded cases:** 1

A count over an index is fast until its WHERE names a column that the index does not hold. Then SQLite reads the row of
every entry, in the index's order, so one random read per row: nothing on a warm cache, seconds on a cold disk. Where few
rows are out, turn the clause round: `id NOT IN (SELECT id FROM ... WHERE kind <> wanted)` is one short list from the other
column's index, and the count never opens a row. `<>` does not use an index, `< x OR > x` does. The column has to be NOT
NULL: a row with NULL in it is in neither list, so it would be counted.

```go
// BAD: ratings_by_stars has no kind, so the row of every rated file is read
q := "SELECT r.stars, COUNT(*) FROM ratings r JOIN media m ON m.id = r.media_id WHERE m.kind = 'picture' GROUP BY r.stars"
```

```go
// Package stars counts pictures by their stars.
package stars

// CountSQL reads two indexes and no row of media: the rated files by stars,
// less the ids of every other kind.
const CountSQL = "SELECT stars, COUNT(*) FROM ratings INDEXED BY ratings_by_stars WHERE media_id NOT IN" +
	" (SELECT id FROM media INDEXED BY media_by_kind WHERE kind < 'picture' OR kind > 'picture') GROUP BY stars"
```

```go
// file: stars_test.go
package stars

import (
	"database/sql"
	"fmt"
	"strings"
	"testing"

	_ "github.com/mattn/go-sqlite3"
)

func TestCountReadsNoRow(t *testing.T) {
	db, err := sql.Open("sqlite3", ":memory:")
	if err != nil {
		t.Fatal(err)
	}
	db.SetMaxOpenConns(1)
	t.Cleanup(func() { _ = db.Close() })
	for _, q := range []string{
		"CREATE TABLE media(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, path TEXT)",
		"CREATE INDEX media_by_kind ON media(kind)",
		"CREATE TABLE ratings(media_id INTEGER, stars INTEGER)",
		"CREATE INDEX ratings_by_stars ON ratings(stars, media_id)",
		"INSERT INTO media VALUES(1, 'picture', 'a'), (2, 'video', 'b'), (3, 'picture', 'c'), (4, 'audio', 'd')",
		"INSERT INTO ratings VALUES(1, 5), (2, 5), (3, 4), (4, 1)",
	} {
		if _, err := db.Exec(q); err != nil {
			t.Fatal(err)
		}
	}
	read := func(q string, n int) string {
		t.Helper()
		rows, err := db.Query(q)
		if err != nil {
			t.Fatal(err)
		}
		defer func() { _ = rows.Close() }()
		var out []string
		for rows.Next() {
			v := make([]any, n)
			for i := range v {
				v[i] = new(sql.NullString)
			}
			if err := rows.Scan(v...); err != nil {
				t.Fatal(err)
			}
			out = append(out, fmt.Sprint(v[n-2].(*sql.NullString).String, "=", v[n-1].(*sql.NullString).String))
		}
		if err := rows.Err(); err != nil {
			t.Fatal(err)
		}
		return strings.Join(out, "\n")
	}
	if got := read(CountSQL, 2); got != "4=1\n5=1" {
		t.Errorf("counted %q", got)
	}
	for _, line := range strings.Split(read("EXPLAIN QUERY PLAN "+CountSQL, 4), "\n") {
		if (strings.Contains(line, "SCAN") || strings.Contains(line, "SEARCH")) && !strings.Contains(line, "COVERING INDEX") {
			t.Errorf("a row is read: %s", line)
		}
	}
}
```
