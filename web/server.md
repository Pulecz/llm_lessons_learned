# Web pages: server

## A page never counts a big table in its request: show the last totals with their time, and recount in the background on a connection of its own

**Applies:** sqlite, http · **Caught by:** a test that fails when a count holds the page's connection; a slow-query log on the real data · **Recorded cases:** 1

A count over a big table takes seconds at the real size and milliseconds on test data. Inside a request, the
person waits for it, and with one database connection every other request waits too. A cache with a time to
live does not help the request that finds it empty or expired: that one pays the whole count. Keep the counts
out of the request: store the last totals with the time they were taken, show them ("counts as of 14:02", or
"counting - reload in a minute"), and when they are stale start one recount in the background, on a
read-only connection of its own.

```go
// BAD: the request pays the count; a TTL cache only moves the wait to whoever finds it expired
func jobs(w http.ResponseWriter, r *http.Request) {
	var n int64
	_ = db.QueryRowContext(r.Context(), "SELECT count(*) FROM files WHERE essence IS NOT NULL").Scan(&n)
}
```

```go
// Totals are counted outside any request, on a read-only connection of their own.
type Totals struct {
	Files int64
	AsOf  time.Time // the page says "counts as of ..."; zero means "counting - reload in a minute"
}

type Counts struct {
	mu       sync.Mutex
	last     Totals
	counting bool
	maxAge   time.Duration
	count    func(context.Context) (int64, error) // runs on the read-only connection
}

// Get never counts in the request: it returns the last totals at once and, when they are
// stale, starts one recount in the background.
func (c *Counts) Get() Totals {
	c.mu.Lock()
	defer c.mu.Unlock()
	if !c.counting && time.Since(c.last.AsOf) > c.maxAge {
		c.counting = true
		go c.recount()
	}
	return c.last
}

func (c *Counts) recount() {
	n, err := c.count(context.Background())
	c.mu.Lock()
	defer c.mu.Unlock()
	c.counting = false
	if err == nil {
		c.last = Totals{Files: n, AsOf: time.Now()}
	}
}
```

## With one SQLite connection one slow query blocks every page: give long reads a read-only connection of their own, measure on the real data, and log every hold with its route

**Applies:** sqlite · **Caught by:** a log of every query that held the connection 100 ms or more, with its route and time · **Recorded cases:** 1

A server that opens SQLite with one connection (`SetMaxOpenConns(1)`, a common choice for a single writer)
serves every request through it. One slow query then holds every other page, however small: the person sees
"everything is slow" or a "random" slowdown that does not repeat on demand. Guessing which query is slow from
the code fails: the costs differ on the real data. Give long reads read-only connections of their own (under
WAL a reader reads beside the writer), measure on the real data before changing anything, and log each query
that held the connection with its route, its time and the time other requests waited.

```go
// BAD: one connection for everything; a long count holds every page behind it
db.SetMaxOpenConns(1)
_ = db.QueryRow("SELECT count(*) FROM media_tags").Scan(&n)
```

```go
// openCatalog: one connection for the handlers' short reads and writes, and read-only
// connections of their own for long reads (counts, reports, stats jobs). Under WAL a reader
// reads beside the writer, so a long read never holds the handlers' one connection.
func openCatalog(path string) (catalog, reports *sql.DB, err error) {
	catalog, err = sql.Open("sqlite3", "file:"+path+"?_journal_mode=WAL&_busy_timeout=5000")
	if err != nil {
		return nil, nil, err
	}
	catalog.SetMaxOpenConns(1)
	reports, err = sql.Open("sqlite3", "file:"+path+"?mode=ro&_journal_mode=WAL")
	if err != nil {
		catalog.Close()
		return nil, nil, err
	}
	reports.SetMaxOpenConns(2)
	return catalog, reports, nil
}
```

## A filter through a big junction looks up the small table's ids first and probes per row: without statistics SQLite scans the whole junction, and a test pins each plan

**Applies:** sqlite · **Caught by:** a test that runs `EXPLAIN QUERY PLAN` on each filter and fails on a scan of the junction · **Recorded cases:** 1

A search filter over a many-to-many junction (media to tags) can be written several ways that return the
same rows, and SQLite picks a plan per shape. Two shapes go wrong on a catalog nobody ran `ANALYZE` on:
- **Joined through a name the index cannot serve.** `JOIN tags t ... WHERE t.name LIKE ?` with a contains
  pattern (`%blu%`), or a case-insensitive `LIKE` on a column of the default `BINARY` collation, gives the
  planner no index on the name. It then reads the whole junction and looks each tag up by id. Find the tag
  ids first, `mt.tag_id IN (SELECT id FROM tags WHERE name LIKE ?)`, and the junction is searched by its tag
  index.
- **`IN` or `NOT IN` over the junction with a condition.** `m.id NOT IN (SELECT media_id FROM media_tags WHERE
  ...)` builds the whole list first. `NOT EXISTS (SELECT 1 FROM media_tags mt WHERE mt.media_id = m.id AND ...)`
  probes the junction's key per row.

Pin each filter's plan in a test, so a reworded condition cannot drop the index unseen. A `LIKE` bound to a
parameter is not the cause by itself: with a `NOCASE` column and a pattern that starts with text, SQLite 3.54.1
used the name index for `LIKE ?`, an `ESCAPE` clause included.

```sql
-- BAD: the name cannot use an index; with no statistics the junction is scanned
m.id NOT IN (SELECT mt.media_id FROM media_tags mt JOIN tags t ON t.id = mt.tag_id WHERE t.name LIKE ? ESCAPE '\')
-- BAD: the whole filtered junction is listed first
m.id NOT IN (SELECT mt.media_id FROM media_tags mt WHERE (mt.source = 'manual' OR mt.accepted = 1))
```

```go
const schema = `
CREATE TABLE media(id INTEGER PRIMARY KEY);
CREATE TABLE tags(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE media_tags(media_id INTEGER, tag_id INTEGER, PRIMARY KEY (media_id, tag_id));
CREATE INDEX idx_mt_tag ON media_tags(tag_id, media_id);`

// The filters as the search builds them: the small table's ids first, a per-row probe for "no tag".
var filters = map[string]string{
	"tag~":    `m.id IN (SELECT mt.media_id FROM media_tags mt WHERE mt.tag_id IN (SELECT id FROM tags WHERE name LIKE ? ESCAPE '\'))`,
	"no:tags": `NOT EXISTS (SELECT 1 FROM media_tags mt WHERE mt.media_id = m.id)`,
}

// TestPlansNeverScanTheJunction pins each filter's plan on an empty catalog with no statistics,
// the planner's state on a catalog nobody ran ANALYZE on.
func TestPlansNeverScanTheJunction(t *testing.T) {
	db, err := sql.Open("sqlite3", filepath.Join(t.TempDir(), "c.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	if _, err := db.Exec(schema); err != nil {
		t.Fatal(err)
	}
	for name, cond := range filters {
		rows, err := db.Query("EXPLAIN QUERY PLAN SELECT m.id FROM media m WHERE "+cond, "%x%")
		if err != nil {
			t.Fatal(err)
		}
		var plan []string
		for rows.Next() {
			var id, parent, notused int
			var detail string
			if err := rows.Scan(&id, &parent, &notused, &detail); err != nil {
				t.Fatal(err)
			}
			plan = append(plan, detail)
		}
		rows.Close()
		p := strings.Join(plan, " | ")
		if strings.Contains(p, "SCAN mt") || strings.Contains(p, "SCAN media_tags") {
			t.Errorf("%s scans the junction: %s", name, p)
		}
	}
}
```

## A count per row of a list page passes at test size and scans at the real size: give the column it filters on an index, a partial covering one when few rows carry it

**Applies:** sqlite · **Caught by:** `EXPLAIN QUERY PLAN` of the list page's query, failing on `SCAN` inside a correlated subquery; a fixture of the real size · **Recorded cases:** 1

A list page that shows a count beside each row (media per publisher, per tag) runs one subquery per row. On the
test catalog every count is instant, whatever its plan. On the real one, a count whose filter column has no
index reads the whole big table once per row, and the pager's total runs it for every row of the list. This
is so even when the list and the matching rows are small: two thousand publishers and thirty thousand media with one still
scan all three million media per publisher. Index the filter column; when few rows carry it, a partial index (`WHERE
publisher_id IS NOT NULL`) that also holds the other filtered column answers each count from the index alone.
When the counts are big themselves, they leave the request instead: see "A page never counts a big table in
its request".

```sql
-- BAD: no index on media.publisher_id; each publisher's count reads every media row
SELECT s.id, (SELECT count(*) FROM media m WHERE m.publisher_id = s.id AND m.state = 'ok') FROM publishers s;
```

```sql
-- The count each publisher row runs reads an index range, not the media table.
CREATE INDEX idx_media_publisher ON media(publisher_id, state) WHERE publisher_id IS NOT NULL;
```

## A NULL breaks a page quietly: SQLite's hex(NULL) is '' and passes COALESCE, a NULL scanned into a Go int fails the handler; test the rendered page over a row whose nullable columns are NULL

**Applies:** sqlite, go-template · **Caught by:** a test that seeds a minimal row (only the required columns) and reads the page it renders, its emitted `src` included · **Recorded cases:** 1

Two ways a NULL column breaks a page without an error anyone sees at once:
- **`hex(NULL)` is `''`, not NULL.** `COALESCE(lower(hex(blake3)), oshash)` meant "the hash, else the other
  key", but for a row with no hash the empty string wins, and the page emits `src="/thumb/"`. Wrap it:
  `NULLIF(lower(hex(blake3)), '')`.
- **A NULL scanned into a Go `int` or `string` fails the scan**, and the handler answers 500, skipping
  whatever it would have done after (a view count). Scan nullable columns into `sql.NullInt64` and kin, or
  `COALESCE` them in the query.
- **`printf('%g', NULL)` is `'0'`, not NULL**, and so is `printf('%d', NULL)`. `COALESCE('rated ' ||
  printf('%g', rating / 20.0) || '/5', '')` meant "the stars, else nothing", but every unrated row reads
  "rated 0/5". Test the value itself: `CASE WHEN rating > 0 THEN ... ELSE '' END`.

Fixture rows made by a real import fill every column, so both pass the tests. Seed a minimal row, and test
the page it renders: an endpoint checked with a key picked by hand passes while the page emits an empty one.

```sql
-- BAD: for a row with no blake3 the key is '', and the page emits src="/thumb/"
SELECT COALESCE(lower(hex(blake3)), oshash, '') FROM media;
```

```go
// The serve key: hex(NULL) is '' in SQLite, not NULL, so NULLIF turns it back into NULL
// and COALESCE falls through to the video's own key.
const keySQL = `COALESCE(NULLIF(lower(hex(blake3)), ''), oshash)`

type Detail struct {
	Key           string
	Width, Height sql.NullInt64 // a hand-made or partial row has none
}

func loadDetail(db *sql.DB, id int64) (Detail, error) {
	var d Detail
	err := db.QueryRow(`SELECT `+keySQL+`, width, height FROM media WHERE id = ?`, id).
		Scan(&d.Key, &d.Width, &d.Height)
	return d, err
}
```

## A count cache cleared by every write is no cache: debounce the clear under bulk writes, clear it from the jobs that change the counts, and read what another process writes from the database

**Applies:** sqlite, http · **Caught by:** a test that runs a burst of writes and counts the clears; a test that runs a job and reads the page's total after it · **Recorded cases:** 1

A cache of list totals must drop a total when the data under it changes. Clearing every total on every
write is correct and useless when writes come in runs: a bulk edit, an import or a job writes several times
a second, and each page opened meanwhile recounts on the database connection the other pages wait for. The
opposite fault is a writer that does not clear: a job, or another process, changes the counts and the page
shows the old total. Clear at once when writes are rare and at most once per window during a burst, with one
clear when the burst ends; let every job that changes counts clear them as it applies; read what another
process writes from the database, not from a cache the server loaded at start. Totals that may lag a few
minutes can take a short time-to-live instead of any clearing.

```go
// BAD: every write drops every total; a bulk run makes each page recount
func (c *Cache) OnWrite() { c.totals = map[string]int64{} }
```

```go
// Debounce clears the count cache at once when writes are rare, and at most once per window
// under a bulk run of writes, with one trailing clear when the window ends.
type Debounce struct {
	mu      sync.Mutex
	window  time.Duration
	clear   func() // drops the cached totals
	last    time.Time
	pending bool
}

func (d *Debounce) Invalidate() {
	d.mu.Lock()
	if d.pending {
		d.mu.Unlock()
		return // a trailing clear is already set for the window's end
	}
	if wait := d.window - time.Since(d.last); wait > 0 {
		d.pending = true
		time.AfterFunc(wait, func() {
			d.mu.Lock()
			d.pending, d.last = false, time.Now()
			d.mu.Unlock()
			d.clear()
		})
		d.mu.Unlock()
		return
	}
	d.last = time.Now()
	d.mu.Unlock()
	d.clear()
}
```

## A picture regenerated under an address cached as immutable needs a version in the address: the browser keeps the old bytes, on a reload too

**Applies:** http · **Caught by:** a browser test that loads a page, remakes the picture on the server, opens the page again and reads the picture · **Recorded cases:** 1

An address made from the content's identity (a media hash) can be served `Cache-Control: immutable` with a
year's `max-age`: the browser never asks again. That is a promise the bytes never change. A poster made again
under the same key breaks it: the browser shows the old poster when the page is opened again, and on a normal
reload too, without one request; and an `ETag` equal to the same key could not tell it apart anyway. Put a
version in the address of anything that can be made again (`?v=3`), bump it with each remake, and keep the
bare immutable address for what is truly never remade.

```html
<!-- BAD: remade under the same immutable address; the browser keeps the old poster -->
<img src="/thumb/a1b2" alt="poster">
```

```go
// The poster's address is its media's key, cached immutable for a year. A remake writes new
// bytes under the same key, so the address carries the poster's version, bumped by every remake:
//   UPDATE media SET poster_ver = poster_ver + 1 WHERE id = ?
// The handler ignores ?v=; only the browser's cache sees a new address.
var card = template.Must(template.New("card").Parse(
	`<img src="/thumb/{{.Key}}?v={{.PosterVer}}" alt="{{.Title}}" loading="lazy">`))

type Card struct {
	Key, Title string
	PosterVer  int
}
```

## A page without a Cache-Control header is shown from the browser's copy, unasked, for a tenth of its age: send `no-cache` with every page, and test a changed page from an old file

**Applies:** http, nginx, firefox · **Caught by:** a browser test that opens a ten-day-old page, changes it on the server, comes back over a link and waits for the new text · **Recorded cases:** 1

A static page with `Last-Modified` and no `Cache-Control` is not "uncached". The browser guesses how long its copy is
good, usually a tenth of the page's age, and in that time a link to the page makes no request at all. A page that
changes seldom is the worst case: ten days old, it stays wrong for a day. An `ETag` does not help, since nobody asks.
`Cache-Control: no-cache` keeps the copy and asks each time; the server answers 304 without a body. A `<meta>` in
the page does nothing for this, so the line belongs in the deployment text, and the test server reads its headers
from there instead of holding its own list.

```nginx
# BAD: nothing said, so each browser decides alone
add_header X-Content-Type-Options nosniff always;
```

```nginx
# asks every time, 304 when nothing changed; a location with an add_header of its own repeats it
add_header Cache-Control "no-cache" always;
```

```python
# the test's page is as old as real pages are; without the header this test fails every time
os.utime(page, (page.stat().st_mtime - 10 * 86400,) * 2)
```

## A page is built in a buffer, then written: a template that fails half-way sends half a page with status 200, and Go logs a superfluous WriteHeader without naming the page

**Applies:** go-template, http · **Caught by:** a handler test whose template fails half-way, expecting a 500 with no part of the page · **Recorded cases:** 1

A Go handler that runs `tmpl.Execute(w, data)` straight into the response sends the status and the first
bytes as soon as the template writes them. When the template fails half-way (a method that returns an error,
a nil field) the status is already 200: an `http.Error` after it only appends its text to the half page, and
the server logs "superfluous response.WriteHeader call" naming the handler's line, not the page or the error.
Execute into a `bytes.Buffer`, and write the buffer only when the template succeeded; on failure log the
template's name and answer a clean 500. Stream only a page built to stream: flush on purpose behind an
`http.Flusher` check, and since its 200 is out before the slow part runs, render a failure inline in the page.

```go
// BAD: the 200 and half the page are out before the template fails
if err := tmpl.Execute(w, data); err != nil {
	http.Error(w, "page error", http.StatusInternalServerError)
}
```

```go
// render builds the whole page in memory first: a template that fails half-way gives a clean 500
// that names the template, never half a page and a second header.
func render(w http.ResponseWriter, t *template.Template, name string, data any) {
	var b bytes.Buffer
	if err := t.ExecuteTemplate(&b, name, data); err != nil {
		log.Printf("render %s: %v", name, err)
		http.Error(w, "page error: "+name, http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	_, _ = b.WriteTo(w) // a browser that left fails here; nothing else is written
}
```

## A search index is written as the rows are, or before a cancel is honoured, and the server repairs it at start: rows the index missed are invisible to every search

**Applies:** sqlite · **Caught by:** a start-up check that compares the catalog's row count with the index's · **Recorded cases:** 1

A full-text index kept beside the rows (an FTS5 table) answers every word search. A row missing from it is
missing from every result, while the page, the grid and the counts show it. An import that writes the index
once at the end of its run, and returns early on a cancel or a crash before that line, leaves everything it
added unsearchable, and nothing reports it. Index what was written before honouring a cancel. At start,
compare the two row counts and, only when they differ, add the rows the index lacks and drop index rows whose
row is gone. Count the index through its `_docsize` shadow table: counting the FTS table itself is slower. Equal counts do not prove the sets match: one missing row and one orphan cancel out;
an anti-join each way is the exact check, at the cost of reading both tables.

```go
// BAD: a cancel returns before the index hears of anything this run wrote
for _, f := range files {
	if ctx.Err() != nil {
		return ctx.Err()
	}
	insertMedia(f)
}
reindex(newIDs)
```

```sql
-- On open: two counts, and the repair runs only when they differ. The docsize shadow table holds one
-- row per indexed document and counts fast, faster than the FTS table itself.
SELECT (SELECT count(*) FROM media) - (SELECT count(*) FROM media_fts_docsize) AS drift;

-- Rows the index never heard of (an ingest cancelled or crashed before its reindex).
INSERT INTO media_fts(rowid, path, title)
  SELECT m.id, m.path, m.title FROM media m
  WHERE NOT EXISTS (SELECT 1 FROM media_fts_docsize d WHERE d.id = m.id);

-- Index rows of media that is gone.
DELETE FROM media_fts WHERE rowid IN (
  SELECT d.id FROM media_fts_docsize d WHERE NOT EXISTS (SELECT 1 FROM media m WHERE m.id = d.id));
```

## Send a file offered for printing or saving as an attachment, never as a page: Chromium wraps a bare image in a viewer page styled inline, which the CSP on every answer reports

**Applies:** http, chromium, firefox · **Seen on:** axum 0.8.9, Firefox 161.0.1, Chromium 158.0.8127.107 · **Caught by:** a browser test that serves every answer with a `report-uri` and fails on any report or failed request · **Recorded cases:** 1

When a link opens an image file directly (a label to print, a QR code, a chart), the browser
builds a document of its own around it. The Content-Security-Policy the server sends with the
image applies to that document. Chromium's image viewer puts `style` attributes on it, so every
view sends a `style-src-attr` report. The document links no icon, so both browsers also ask for
`/favicon.ico`, and the server logs a 404 for a page the app never drew. The viewer is not the
app's page, and nothing the app writes can make it conform. Send the file as
`Content-Disposition: attachment` with a file name. If the name holds characters beyond ASCII,
give an ASCII `filename` and the exact name in `filename*` (RFC 6266, RFC 8187).

```rust
/// `Content-Disposition` for a download named `name` (RFC 6266): an ASCII name for old
/// readers, with `_` for anything else, and the exact name percent-encoded as UTF-8 in
/// `filename*` (RFC 8187).
pub fn attachment(name: &str) -> String {
    let plain: String = name
        .chars()
        .map(|c| {
            if (c.is_ascii_graphic() || c == ' ') && c != '"' && c != '\\' {
                c
            } else {
                '_'
            }
        })
        .collect();
    let mut exact = String::new();
    for b in name.bytes() {
        if b.is_ascii_alphanumeric() || b"!#$&+-.^_`|~".contains(&b) {
            exact.push(char::from(b));
        } else {
            exact.push_str(&format!("%{b:02X}"));
        }
    }
    format!("attachment; filename=\"{plain}\"; filename*=UTF-8''{exact}")
}
```

## Ask the core whether a record exists before a handler reads it: a read that runs first fails as an I/O error, and a missing record answers 500 instead of 404

**Applies:** http, axum · **Seen on:** axum 0.8.9 · **Caught by:** a handler test that posts every change to a missing record and expects the 404 · **Recorded cases:** 1

A write handler often needs something from the stored record before it calls the core: the
stored kind of a date, or the label of the row it removes. If it reads first, "no such record"
arrives as a file-not-found I/O error. The handler's error path maps that to 500, and the core's
own existence check, the one that answers 404, never runs. Ask the core whether the record
exists, with the check its write makes, before any read. Then test every write route against a
missing record, not only the first one written.

```rust
// BAD: the read fails first, as an I/O error, and the error path answers 500
let stored = store.read_item(id)?;
```

```rust
use std::collections::HashMap;

#[derive(Debug, PartialEq)]
pub enum Answer {
    /// 404: the page names a record that is not there.
    NotFound(String),
    /// 500: the store failed.
    Broken(String),
}

pub struct Store {
    items: HashMap<String, String>,
}

impl Store {
    /// The core's own existence check, the one its write makes.
    pub fn require_item(&self, id: &str) -> Result<(), Answer> {
        if self.items.contains_key(id) {
            Ok(())
        } else {
            Err(Answer::NotFound(format!("no item '{id}'")))
        }
    }

    /// A read that knows nothing of pages: a missing file is an I/O error to it.
    pub fn read_item(&self, id: &str) -> Result<&str, Answer> {
        self.items
            .get(id)
            .map(String::as_str)
            .ok_or_else(|| Answer::Broken(format!("reading '{id}': No such file or directory")))
    }
}

/// A change that needs the stored record: the existence check first, then the read.
pub fn change_date(store: &Store, id: &str) -> Result<String, Answer> {
    store.require_item(id)?; // a missing item answers 404 here
    let stored = store.read_item(id)?; // an error from here on is a real 500
    Ok(format!("{stored}: date changed"))
}
```

## A page another tool writes gets its own Content-Security-Policy, proved in a browser one source at a time: a server-wide `default-src 'self'` leaves it a bare header

**Applies:** http, firefox · **Seen on:** Firefox 161.0.1 · **Caught by:** a browser test that launches the tool from its own service file behind the real server config, waits for a pushed update, and fails on each policy source removed once · **Recorded cases:** 1

A strict policy set for a whole server also reaches the pages the server only hosts: a report,
a dashboard, a vendored viewer that another program writes. Such a page is often one file of
inline `<script>` and `<style>`, so `default-src 'self'` runs none of its code, and the browser
says so only in its console: the page shows whatever its static HTML holds and looks like a page
without data. `nginx -t` and a status code cannot see it. Give that location its own header set
and a policy read from the tool's own code: prefer the tool's switch for external files over
`'unsafe-inline'` scripts (the page shows text strangers wrote, such as log lines), allow only
what the code needs, and prove each source by removing it once in a browser test. A websocket
the page opens also needs its URL to name the port when the tool would add its own.

```nginx
# BAD: the report inherits the server's policy, which forbids its inline code
server {
    add_header Content-Security-Policy "default-src 'self'" always;
    location /stats/ { root /srv/www; index stats.html; }
}
```

```nginx
# GOOD: the report's location declares its whole header set and the policy its code needs
location /stats/ {
    root /srv/www;
    index stats.html;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:" always;
}
```
