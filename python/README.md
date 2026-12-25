# Python: 154 lessons

Written by a script from private notes; never edited here.

## Auth

- [With python-jose, decode with `options={"require_aud": True}`: `audience=` alone accepts a token without `aud`](auth.md#with-python-jose-decode-with-optionsrequire_aud-true-audience-alone-accepts-a-token-without-aud)
- [Redact a secret by key at every depth, and print a config's shape before any value](auth.md#redact-a-secret-by-key-at-every-depth-and-print-a-configs-shape-before-any-value)
- [A client's account reads only: refuse writes in the dependency that resolves the user, not route by route](auth.md#a-clients-account-reads-only-refuse-writes-in-the-dependency-that-resolves-the-user-not-route-by-route)

## Databases

- [A bound parameter is a value, never SQL](databases.md#a-bound-parameter-is-a-value-never-sql)
- [Give each item of a batch its own savepoint, and count it only after the commit](databases.md#give-each-item-of-a-batch-its-own-savepoint-and-count-it-only-after-the-commit)
- [A name is not a key: look up by the source's id first, and never let a name match override a different id](databases.md#a-name-is-not-a-key-look-up-by-the-sources-id-first-and-never-let-a-name-match-override-a-different-id)
- [Give every foreign key a `relationship()`, or flush parents first: SQLAlchemy orders INSERTs by relationships](databases.md#give-every-foreign-key-a-relationship-or-flush-parents-first-sqlalchemy-orders-inserts-by-relationships)
- [Rebuild a search index into a new directory and swap it in: `tantivy.Index(schema, path)` reopens and appends](databases.md#rebuild-a-search-index-into-a-new-directory-and-swap-it-in-tantivyindexschema-path-reopens-and-appends)
- [A tantivy reader writes its index's meta lock: an index copied for a service needs `.tantivy-meta.lock` writable by the service's user](databases.md#a-tantivy-reader-writes-its-indexs-meta-lock-an-index-copied-for-a-service-needs-tantivy-metalock-writable-by-the-services-user)
- [Order a list down to a unique key when two code paths must return it equal](databases.md#order-a-list-down-to-a-unique-key-when-two-code-paths-must-return-it-equal)
- [Time the SQL you ship, not the spike's: one dropped predicate turned a DuckDB IN list into a full scan](databases.md#time-the-sql-you-ship-not-the-spikes-one-dropped-predicate-turned-a-duckdb-in-list-into-a-full-scan)
- [Build a SQLite file on the local disk; ship the finished, checked file to a network share in one sequential copy](databases.md#build-a-sqlite-file-on-the-local-disk-ship-the-finished-checked-file-to-a-network-share-in-one-sequential-copy)
- [Commit SQLite rows in batches after the files they record, and time file-heavy code on the disk it ships to, never in tmpfs](databases.md#commit-sqlite-rows-in-batches-after-the-files-they-record-and-time-file-heavy-code-on-the-disk-it-ships-to-never-in-tmpfs)
- [An app that never migrates itself checks the schema revision at start and refuses a database behind it](databases.md#an-app-that-never-migrates-itself-checks-the-schema-revision-at-start-and-refuses-a-database-behind-it)
- [Drill a restore or run any test on a scratch database, never over production](databases.md#drill-a-restore-or-run-any-test-on-a-scratch-database-never-over-production)
- [Measure DuckDB memory in a file database: a `:memory:` database keeps its index buffers pinned](databases.md#measure-duckdb-memory-in-a-file-database-a-memory-database-keeps-its-index-buffers-pinned)
- [Budget a lookup's tail per query shape, not its median: `ORDER BY id LIMIT n` over a rare match walks the primary key](databases.md#budget-a-lookups-tail-per-query-shape-not-its-median-order-by-id-limit-n-over-a-rare-match-walks-the-primary-key)
- [Alembic's `env.py` passes `disable_existing_loggers=False` to `fileConfig`: the default mutes every logger made before a migration](databases.md#alembics-envpy-passes-disable_existing_loggersfalse-to-fileconfig-the-default-mutes-every-logger-made-before-a-migration)
- [A write tool's dry run saves the list it would change; the write applies that list, never a second scan](databases.md#a-write-tools-dry-run-saves-the-list-it-would-change-the-write-applies-that-list-never-a-second-scan)
- [Alembic batch mode on SQLite rebuilds a table to drop a column, and the rebuild loses AUTOINCREMENT and its sequence](databases.md#alembic-batch-mode-on-sqlite-rebuilds-a-table-to-drop-a-column-and-the-rebuild-loses-autoincrement-and-its-sequence)

## Dates

- [Parse a month and day together with a year](dates.md#parse-a-month-and-day-together-with-a-year)
- [Subtract aware datetimes in UTC, and roll the start, not the difference](dates.md#subtract-aware-datetimes-in-utc-and-roll-the-start-not-the-difference)

## Geometry

- [Triangulate a polygon with constrained Delaunay: plain Delaunay ignores its outline](geometry.md#triangulate-a-polygon-with-constrained-delaunay-plain-delaunay-ignores-its-outline)
- [Give a picture its corners before `gdal_translate -of AAIGrid`: without them the rows come out bottom first](geometry.md#give-a-picture-its-corners-before-gdal_translate--of-aaigrid-without-them-the-rows-come-out-bottom-first)

## Ingest

- [A timestamp computed at fetch time is not a record's key](ingest.md#a-timestamp-computed-at-fetch-time-is-not-a-records-key)
- [Check a download is complete before importing it or marking it done](ingest.md#check-a-download-is-complete-before-importing-it-or-marking-it-done)
- [Catch `RecursionError` too when parsing untrusted TOML or JSON](ingest.md#catch-recursionerror-too-when-parsing-untrusted-toml-or-json)
- [Check the shape of each element an outside API returns: a one-item list may arrive as an object, a separator as a string](ingest.md#check-the-shape-of-each-element-an-outside-api-returns-a-one-item-list-may-arrive-as-an-object-a-separator-as-a-string)
- [A value read from JSON is a `str`: convert it to the type the code compares with, at the parser](ingest.md#a-value-read-from-json-is-a-str-convert-it-to-the-type-the-code-compares-with-at-the-parser)
- [Split a line-oriented file on `\n`: `str.splitlines()` also breaks at 0x1C to 0x1E, 0x85 and the Unicode separators](ingest.md#split-a-line-oriented-file-on-n-strsplitlines-also-breaks-at-0x1c-to-0x1e-0x85-and-the-unicode-separators)
- [An edit script keeps a file's line endings: read and write with `newline=""`](ingest.md#an-edit-script-keeps-a-files-line-endings-read-and-write-with-newline)
- [Check a parsed boolean with a strict `bool` and `is`: `Literal[False]` takes 0 and 0.0, strict or not](ingest.md#check-a-parsed-boolean-with-a-strict-bool-and-is-literalfalse-takes-0-and-00-strict-or-not)
- [A tar member copied with a new size drops its PAX `size` record: the record wins on read, and `tarfile` stops short without an error](ingest.md#a-tar-member-copied-with-a-new-size-drops-its-pax-size-record-the-record-wins-on-read-and-tarfile-stops-short-without-an-error)
- [`tarfile` stops an extract at a FIFO or device member with the members before it already on disk](ingest.md#tarfile-stops-an-extract-at-a-fifo-or-device-member-with-the-members-before-it-already-on-disk)
- [Print every field of an untrusted record through one cleaner: a listing and a detail view drift apart](ingest.md#print-every-field-of-an-untrusted-record-through-one-cleaner-a-listing-and-a-detail-view-drift-apart)
- [An API client's default retries are a choice: turn them off where the failure repeats](ingest.md#an-api-clients-default-retries-are-a-choice-turn-them-off-where-the-failure-repeats)
- [Map an HTTP client's failures below HTTP to your error, not only its status codes](ingest.md#map-an-http-clients-failures-below-http-to-your-error-not-only-its-status-codes)
- [Send your own User-Agent from an HTTP client: bad-bot lists close the library's default](ingest.md#send-your-own-user-agent-from-an-http-client-bad-bot-lists-close-the-librarys-default)
- [Hash a parsed record in a canonical form, never the producer's bytes: an export can write the same record's keys in another order each time](ingest.md#hash-a-parsed-record-in-a-canonical-form-never-the-producers-bytes-an-export-can-write-the-same-records-keys-in-another-order-each-time)
- [A faster JSON parser refuses lines the standard library reads: fall back per line and count it](ingest.md#a-faster-json-parser-refuses-lines-the-standard-library-reads-fall-back-per-line-and-count-it)
- [Read a 4xx by its code, not its range: 401, 403, 408 and 429 say nothing about what was asked for](ingest.md#read-a-4xx-by-its-code-not-its-range-401-403-408-and-429-say-nothing-about-what-was-asked-for)
- [A writer of a line-based file refuses what its reader splits on: flatten free text first (`str.splitlines` breaks on `\x1c` and `\u2028` too)](ingest.md#a-writer-of-a-line-based-file-refuses-what-its-reader-splits-on-flatten-free-text-first-strsplitlines-breaks-on-x1c-and-u2028-too)
- [A title is a search term, never an id: nothing attaches a record found by title without a person's look](ingest.md#a-title-is-a-search-term-never-an-id-nothing-attaches-a-record-found-by-title-without-a-persons-look)
- [A one-character check needs a base character: `\X` also matches combining marks with nothing under them](ingest.md#a-one-character-check-needs-a-base-character-x-also-matches-combining-marks-with-nothing-under-them)
- [Open a CSV that comes from outside with `encoding="utf-8-sig"`: a byte-order mark glues itself to the first column name](ingest.md#open-a-csv-that-comes-from-outside-with-encodingutf-8-sig-a-byte-order-mark-glues-itself-to-the-first-column-name)
- [A log appended to at a power cut can hold zero bytes with a good record behind them: strip them, keep the record, count the line](ingest.md#a-log-appended-to-at-a-power-cut-can-hold-zero-bytes-with-a-good-record-behind-them-strip-them-keep-the-record-count-the-line)
- [Compare a package file's project and version each whole, never `name-version` as a prefix](ingest.md#compare-a-package-files-project-and-version-each-whole-never-name-version-as-a-prefix)
- [Open a file in a tree another party wrote one name at a time, with `dir_fd` and `O_NOFOLLOW`](ingest.md#open-a-file-in-a-tree-another-party-wrote-one-name-at-a-time-with-dir_fd-and-o_nofollow)
- [A pattern `X.*Y` searched in text a stranger wrote is quadratic: find X, then search Y from its end](ingest.md#a-pattern-xy-searched-in-text-a-stranger-wrote-is-quadratic-find-x-then-search-y-from-its-end)
- [Read a staged file as `:0:PATH`: in `:PATH` a name that starts with a digit and a colon picks an index stage](ingest.md#read-a-staged-file-as-0path-in-path-a-name-that-starts-with-a-digit-and-a-colon-picks-an-index-stage)
- [Never `split()` a whole file a stranger wrote: each word or line becomes an object, about 20 bytes for one of input](ingest.md#never-split-a-whole-file-a-stranger-wrote-each-word-or-line-becomes-an-object-about-20-bytes-for-one-of-input)
- [Give a download a limit in bytes and one for its whole time: the `timeout` of urllib counts for one read of the socket](ingest.md#give-a-download-a-limit-in-bytes-and-one-for-its-whole-time-the-timeout-of-urllib-counts-for-one-read-of-the-socket)
- [`re.I` takes four characters out of `[^\x00-\x7f]`: write both cases into the class instead](ingest.md#rei-takes-four-characters-out-of-x00-x7f-write-both-cases-into-the-class-instead)

## Interpreter

- [The interpreter is `python`, never `python3`](interpreter.md#the-interpreter-is-python-never-python3)
- [Say which Python ran only from the process that ran it: print `sys.version`](interpreter.md#say-which-python-ran-only-from-the-process-that-ran-it-print-sysversion)

## Markup

- [Check a link's scheme after `html.unescape`: python-markdown keeps `&#106;avascript:` in `href`](markup.md#check-a-links-scheme-after-htmlunescape-python-markdown-keeps-106avascript-in-href)
- [Time a parser's size cap on its worst input shape, not on typical text](markup.md#time-a-parsers-size-cap-on-its-worst-input-shape-not-on-typical-text)
- [Turn off pygments' `stripnl` and `ensurenl`, and remove `\r` first, when the tokens must add up to the file](markup.md#turn-off-pygments-stripnl-and-ensurenl-and-remove-r-first-when-the-tokens-must-add-up-to-the-file)
- [Give pandoc `<pre><code>`, never a bare `<pre>`: pandoc 3.14 reads a bare `<pre>` as a paragraph](markup.md#give-pandoc-precode-never-a-bare-pre-pandoc-314-reads-a-bare-pre-as-a-paragraph)
- [Escape wiki markup as entities in text placed in `<code>` for pandoc's MediaWiki reader: it reads `[[...]]` there as a link](markup.md#escape-wiki-markup-as-entities-in-text-placed-in-code-for-pandocs-mediawiki-reader-it-reads--there-as-a-link)
- [A pandoc PDF of text with Unicode in code needs lualatex, a font fallback and fvextra: pdflatex's listings stops on UTF-8, lualatex's `\lstinline` on any non-ASCII character](markup.md#a-pandoc-pdf-of-text-with-unicode-in-code-needs-lualatex-a-font-fallback-and-fvextra-pdflatexs-listings-stops-on-utf-8-lualatexs-lstinline-on-any-non-ascii-character)
- [Before pandoc reads MediaWiki HTML, put a `<th>`-only first row in `<thead>` and join whitespace-separated lists: pandoc writes an empty table header and `<!-- -->` lines](markup.md#before-pandoc-reads-mediawiki-html-put-a-th-only-first-row-in-thead-and-join-whitespace-separated-lists-pandoc-writes-an-empty-table-header-and-------lines)

## Packages

- [A run line other repos copy never carries `uv run --no-sync`: the venv outlives a Python update](packages.md#a-run-line-other-repos-copy-never-carries-uv-run---no-sync-the-venv-outlives-a-python-update)
- [Import a dependency on the system Python before adopting it](packages.md#import-a-dependency-on-the-system-python-before-adopting-it)
- [After pacman bumps a library's major version, run every program built on it: a stdio server that dies at import shows only a closed connection](packages.md#after-pacman-bumps-a-librarys-major-version-run-every-program-built-on-it-a-stdio-server-that-dies-at-import-shows-only-a-closed-connection)
- [A package build targets the system Python only: `maturin build -i python`, never `--find-interpreter`](packages.md#a-package-build-targets-the-system-python-only-maturin-build--i-python-never---find-interpreter)
- [Entry points come from every directory on `sys.path`: isolate a test run from an installed copy with a venv, not `PYTHONPATH`](packages.md#entry-points-come-from-every-directory-on-syspath-isolate-a-test-run-from-an-installed-copy-with-a-venv-not-pythonpath)
- [Build the wheel you ship and list it: an editable install puts the whole tree on `sys.path`](packages.md#build-the-wheel-you-ship-and-list-it-an-editable-install-puts-the-whole-tree-on-syspath)
- [uv locks every extra together: an extra no code imports can hold a shared dependency back for every install](packages.md#uv-locks-every-extra-together-an-extra-no-code-imports-can-hold-a-shared-dependency-back-for-every-install)

## Ports

- [A loop whose cost grows faster than its input goes to the compiled language the project already builds, not to PyPy](ports.md#a-loop-whose-cost-grows-faster-than-its-input-goes-to-the-compiled-language-the-project-already-builds-not-to-pypy)
- [A float result another program must reproduce names its interpreter and its order: CPython 3.12+ compensates `sum()`, PyPy does not](ports.md#a-float-result-another-program-must-reproduce-names-its-interpreter-and-its-order-cpython-312-compensates-sum-pypy-does-not)

## Processes

- [A subprocess that writes files gets an explicit `cwd=`](processes.md#a-subprocess-that-writes-files-gets-an-explicit-cwd)
- [Never let an error look like an empty result](processes.md#never-let-an-error-look-like-an-empty-result)
- [A batch run caps its own memory](processes.md#a-batch-run-caps-its-own-memory)
- [A long batch is timed on one unit first, carries its own deadline, and flushes its progress](processes.md#a-long-batch-is-timed-on-one-unit-first-carries-its-own-deadline-and-flushes-its-progress)
- [Give a child process `stdin=subprocess.DEVNULL` unless it reads input](processes.md#give-a-child-process-stdinsubprocessdevnull-unless-it-reads-input)
- [A wait for a server to come up also watches the server](processes.md#a-wait-for-a-server-to-come-up-also-watches-the-server)
- [A check on a new child's /proc entry waits for its exec: `Popen` returns before the new arguments show](processes.md#a-check-on-a-new-childs-proc-entry-waits-for-its-exec-popen-returns-before-the-new-arguments-show)
- [Write a measurement to disk before formatting it, and test the formatting with fabricated rows](processes.md#write-a-measurement-to-disk-before-formatting-it-and-test-the-formatting-with-fabricated-rows)
- [A thread that reports changes starts from what was last reported](processes.md#a-thread-that-reports-changes-starts-from-what-was-last-reported)
- [A thread that stamps arrival times shares the GIL: other threads hold it only briefly, then block](processes.md#a-thread-that-stamps-arrival-times-shares-the-gil-other-threads-hold-it-only-briefly-then-block)
- [In Playwright's sync API, poll with `page.wait_for_timeout`, never `time.sleep`](processes.md#in-playwrights-sync-api-poll-with-pagewait_for_timeout-never-timesleep)
- [Never `source` a dotenv file; let the settings reader read it, selected by a variable](processes.md#never-source-a-dotenv-file-let-the-settings-reader-read-it-selected-by-a-variable)
- [A unix socket's path is at most 107 bytes: a server's sockets go in a short directory](processes.md#a-unix-sockets-path-is-at-most-107-bytes-a-servers-sockets-go-in-a-short-directory)
- [Unmount a FUSE mount before closing fusermount3's control socket: `auto_unmount` skips a mount whose server still answers](processes.md#unmount-a-fuse-mount-before-closing-fusermount3s-control-socket-auto_unmount-skips-a-mount-whose-server-still-answers)
- [A child process gets `LC_ALL=C.UTF-8`, never `LC_ALL=C`: under C, libarchive refuses every UTF-8 file name](processes.md#a-child-process-gets-lc_allcutf-8-never-lc_allc-under-c-libarchive-refuses-every-utf-8-file-name)
- [A program started inside `uv run` gets uv's venv first on PATH: start another project's script without it](processes.md#a-program-started-inside-uv-run-gets-uvs-venv-first-on-path-start-another-projects-script-without-it)
- [A switch that turns off a check turns it off in the wrapped tool too: assert what the built command lacks](processes.md#a-switch-that-turns-off-a-check-turns-it-off-in-the-wrapped-tool-too-assert-what-the-built-command-lacks)
- [A child's `ru_maxrss` starts at its parent's size: take a child's peak memory from GNU time, not from `os.wait4`](processes.md#a-childs-ru_maxrss-starts-at-its-parents-size-take-a-childs-peak-memory-from-gnu-time-not-from-oswait4)
- [A preflight checks only what the run will use, and a tool it cannot run is a FAIL line](processes.md#a-preflight-checks-only-what-the-run-will-use-and-a-tool-it-cannot-run-is-a-fail-line)
- [Until the imports are done, Ctrl-C ends the process at once](processes.md#until-the-imports-are-done-ctrl-c-ends-the-process-at-once)
- [Two processes that replace one file each write their own temp file](processes.md#two-processes-that-replace-one-file-each-write-their-own-temp-file)
- [A backup of private files is made private: `mkdir` and `tarfile` follow the umask, not the source's mode](processes.md#a-backup-of-private-files-is-made-private-mkdir-and-tarfile-follow-the-umask-not-the-sources-mode)
- [Edit a file another program owns as text, proved by a parse-compare: `json.dumps` rewrites its floats and separators](processes.md#edit-a-file-another-program-owns-as-text-proved-by-a-parse-compare-jsondumps-rewrites-its-floats-and-separators)
- [A size walk stays on one filesystem even when it counts each inode once: overlayfs shows a mount's files with the inodes below it](processes.md#a-size-walk-stays-on-one-filesystem-even-when-it-counts-each-inode-once-overlayfs-shows-a-mounts-files-with-the-inodes-below-it)
- [Make a scratch tree's directories writable before removing it, and never pass `ignore_errors=True`](processes.md#make-a-scratch-trees-directories-writable-before-removing-it-and-never-pass-ignore_errorstrue)
- [Remove only the directory your program owns: never rmtree a directory the caller passed](processes.md#remove-only-the-directory-your-program-owns-never-rmtree-a-directory-the-caller-passed)
- [A background job's `$!` is what `&` forked: a shell function backgrounds a subshell, and a non-interactive shell's `&` job ignores SIGINT](processes.md#a-background-jobs--is-what--forked-a-shell-function-backgrounds-a-subshell-and-a-non-interactive-shells--job-ignores-sigint)
- [A stand-in for a systemd `.socket` unit passes the environment with `--setenv` and sets the socket's mode itself](processes.md#a-stand-in-for-a-systemd-socket-unit-passes-the-environment-with---setenv-and-sets-the-sockets-mode-itself)
- [A program inside `python -c '...'` loses its single quotes: a program that holds one goes in a file](processes.md#a-program-inside-python--c--loses-its-single-quotes-a-program-that-holds-one-goes-in-a-file)
- [A sample's time is taken when its counter is read, not before the search for what to read](processes.md#a-samples-time-is-taken-when-its-counter-is-read-not-before-the-search-for-what-to-read)
- [CPU used between two samples of a process tree: a child that ended brings its whole life into its parent's `cutime`](processes.md#cpu-used-between-two-samples-of-a-process-tree-a-child-that-ended-brings-its-whole-life-into-its-parents-cutime)
- [Closing a child's pipe or pty after its exit: let the reader thread finish first, or the last output is lost](processes.md#closing-a-childs-pipe-or-pty-after-its-exit-let-the-reader-thread-finish-first-or-the-last-output-is-lost)
- [A reader of a pty that also writes to it never waits in the write](processes.md#a-reader-of-a-pty-that-also-writes-to-it-never-waits-in-the-write)
- [Closing a socket another thread reads: `shutdown()` first, then join the reader, then `close()`](processes.md#closing-a-socket-another-thread-reads-shutdown-first-then-join-the-reader-then-close)
- [Who holds a file open, from `/proc/<pid>/fd`: resolve the path first, and read each link on its own](processes.md#who-holds-a-file-open-from-procpidfd-resolve-the-path-first-and-read-each-link-on-its-own)
- [A build that writes a set of files also removes what left the set](processes.md#a-build-that-writes-a-set-of-files-also-removes-what-left-the-set)
- [To stop a blocking httpx request from another thread, shut its socket down: the `trace` extension hands it over](processes.md#to-stop-a-blocking-httpx-request-from-another-thread-shut-its-socket-down-the-trace-extension-hands-it-over)
- [A Limnoria command that waits freezes the whole bot, `threaded = True` or not: the plugin's lock covers its messages too](processes.md#a-limnoria-command-that-waits-freezes-the-whole-bot-threaded--true-or-not-the-plugins-lock-covers-its-messages-too)

## Source

- [Lint a script before running it: an undefined name fails only when its line runs](source.md#lint-a-script-before-running-it-an-undefined-name-fails-only-when-its-line-runs)
- [Keep ruff and mypy at zero: a backlog hides the error that matters](source.md#keep-ruff-and-mypy-at-zero-a-backlog-hides-the-error-that-matters)
- [A module does nothing consequential at import: no `sys.exit`, no work at module scope](source.md#a-module-does-nothing-consequential-at-import-no-sysexit-no-work-at-module-scope)
- [A script's exit code is `sys.exit(main())`: a bare `main()` drops every `return 3`](source.md#a-scripts-exit-code-is-sysexitmain-a-bare-main-drops-every-return-3)
- [A Typer app called with `standalone_mode=False` returns its exit status: read the return value, and catch Typer's own errors, not Click's](source.md#a-typer-app-called-with-standalone_modefalse-returns-its-exit-status-read-the-return-value-and-catch-typers-own-errors-not-clicks)
- [A system package's broken stub fails mypy in a project that never imports it: skip that module, stubs included](source.md#a-system-packages-broken-stub-fails-mypy-in-a-project-that-never-imports-it-skip-that-module-stubs-included)
- [A star import can shadow a builtin: Limnoria's `from supybot.commands import *` replaces `any`, and the call fails with a bare `AssertionError`](source.md#a-star-import-can-shadow-a-builtin-limnorias-from-supybotcommands-import--replaces-any-and-the-call-fails-with-a-bare-assertionerror)
- [Take flags from both ends of a chat command: `getopt.getopt` and Limnoria's `getopts` stop at the first plain word](source.md#take-flags-from-both-ends-of-a-chat-command-getoptgetopt-and-limnorias-getopts-stop-at-the-first-plain-word)
- [Make a path from the command line absolute before using its name: `Path(".").name` is empty](source.md#make-a-path-from-the-command-line-absolute-before-using-its-name-pathname-is-empty)

## Testing

- [Assert an instance: a function that returns the class passes a test that compares with the class](testing.md#assert-an-instance-a-function-that-returns-the-class-passes-a-test-that-compares-with-the-class)
- [Read a check's exit status and its whole output; a pipe into `tail` or `head` hides both](testing.md#read-a-checks-exit-status-and-its-whole-output-a-pipe-into-tail-or-head-hides-both)
- [Watch a check fail before trusting it: restore the broken form, or feed the guard what it exists to catch](testing.md#watch-a-check-fail-before-trusting-it-restore-the-broken-form-or-feed-the-guard-what-it-exists-to-catch)
- [A read-back right after a write reads the page cache: evict each file before hashing it, and compare the run time with the device's speed](testing.md#a-read-back-right-after-a-write-reads-the-page-cache-evict-each-file-before-hashing-it-and-compare-the-run-time-with-the-devices-speed)
- [Match the family a service emits, not the one value a sample showed](testing.md#match-the-family-a-service-emits-not-the-one-value-a-sample-showed)
- [Test a word match with a phrase the day the input can hold one: `term in title.split()` is never true for two words](testing.md#test-a-word-match-with-a-phrase-the-day-the-input-can-hold-one-term-in-titlesplit-is-never-true-for-two-words)
- [Make a report refuse to be written when its counts do not add up](testing.md#make-a-report-refuse-to-be-written-when-its-counts-do-not-add-up)
- [When the state gains a layer, every sum over the old range drops it: give the grid one range of all its cells](testing.md#when-the-state-gains-a-layer-every-sum-over-the-old-range-drops-it-give-the-grid-one-range-of-all-its-cells)
- [Patch every side path a request flag turns on, and assert the patch ran](testing.md#patch-every-side-path-a-request-flag-turns-on-and-assert-the-patch-ran)
- [Count the tests after adding some: a method that lands outside its class is never collected, and the suite stays green](testing.md#count-the-tests-after-adding-some-a-method-that-lands-outside-its-class-is-never-collected-and-the-suite-stays-green)
- [A best-of search returns a candidate when every candidate scores zero: refuse a plan that gains nothing](testing.md#a-best-of-search-returns-a-candidate-when-every-candidate-scores-zero-refuse-a-plan-that-gains-nothing)
- [Code that paces its requests sleeps in its tests too: pass it the clock and the sleep, and find hidden sleeps with cProfile](testing.md#code-that-paces-its-requests-sleeps-in-its-tests-too-pass-it-the-clock-and-the-sleep-and-find-hidden-sleeps-with-cprofile)
- [An override is proven by its effect in the reader: find when the reader loads the file, not only that the override wins](testing.md#an-override-is-proven-by-its-effect-in-the-reader-find-when-the-reader-loads-the-file-not-only-that-the-override-wins)
- [Two changes in one clock tick share an mtime: a test that expects a time to move sets the old one back first](testing.md#two-changes-in-one-clock-tick-share-an-mtime-a-test-that-expects-a-time-to-move-sets-the-old-one-back-first)
- [A test driver that no gate runs goes red unseen: one command runs every driver and its self-test within a time budget](testing.md#a-test-driver-that-no-gate-runs-goes-red-unseen-one-command-runs-every-driver-and-its-self-test-within-a-time-budget)
- [A check that times how often a program asks runs alone when the program also reacts to system-wide events](testing.md#a-check-that-times-how-often-a-program-asks-runs-alone-when-the-program-also-reacts-to-system-wide-events)
- [A stand-in for a network share is named to the program as one, and the test counts what the program must not do there](testing.md#a-stand-in-for-a-network-share-is-named-to-the-program-as-one-and-the-test-counts-what-the-program-must-not-do-there)
- [A latency rig that answers one request at a time measures a queue: answer each request late on its own timer](testing.md#a-latency-rig-that-answers-one-request-at-a-time-measures-a-queue-answer-each-request-late-on-its-own-timer)
- [A rule of the program that is counted in seconds is waited out by name in its test: a pause that happens to cover it hides it](testing.md#a-rule-of-the-program-that-is-counted-in-seconds-is-waited-out-by-name-in-its-test-a-pause-that-happens-to-cover-it-hides-it)
- [An end-to-end driver runs the binary that was just built: the recipe that runs it builds it first](testing.md#an-end-to-end-driver-runs-the-binary-that-was-just-built-the-recipe-that-runs-it-builds-it-first)
- [A duration taken at the sight of a polled file is the file's tick: read the time the program recorded](testing.md#a-duration-taken-at-the-sight-of-a-polled-file-is-the-files-tick-read-the-time-the-program-recorded)
- [A run's work dir goes in the commit that records its result: a plan that makes one ends by removing it](testing.md#a-runs-work-dir-goes-in-the-commit-that-records-its-result-a-plan-that-makes-one-ends-by-removing-it)
- [A count read from an appended log belongs to the run that wrote it: wait for the new run's own start line first](testing.md#a-count-read-from-an-appended-log-belongs-to-the-run-that-wrote-it-wait-for-the-new-runs-own-start-line-first)
- [A test suite leaves its temp files in /tmp until a check fails on them: pytest keeps three runs, and `--basetemp` is never cleared at the end](testing.md#a-test-suite-leaves-its-temp-files-in-tmp-until-a-check-fails-on-them-pytest-keeps-three-runs-and---basetemp-is-never-cleared-at-the-end)
- [A wait on another program's state word compares with a word copied from that program's own output](testing.md#a-wait-on-another-programs-state-word-compares-with-a-word-copied-from-that-programs-own-output)
- [Pin COLUMNS for the test suite: Rich and argparse wrap at the run's width, and a package's check() runs at another](testing.md#pin-columns-for-the-test-suite-rich-and-argparse-wrap-at-the-runs-width-and-a-packages-check-runs-at-another)
- [A test file imports an optional test tool inside the test: pytest imports every collected file before `-m` deselects it](testing.md#a-test-file-imports-an-optional-test-tool-inside-the-test-pytest-imports-every-collected-file-before--m-deselects-it)
- [A threaded Limnoria plugin's tests sleep 0.1 s per command: return from the feed when the command thread ends](testing.md#a-threaded-limnoria-plugins-tests-sleep-01-s-per-command-return-from-the-feed-when-the-command-thread-ends)
- [Under supybot-test every capability is granted: a test that a command is refused uses a host with `__no_testcap__`](testing.md#under-supybot-test-every-capability-is-granted-a-test-that-a-command-is-refused-uses-a-host-with-__no_testcap__)
- [A Limnoria plugin's log has no `%d`: Limnoria's own `format` prints the letters and drops the value, so the test reads the whole line](testing.md#a-limnoria-plugins-log-has-no-d-limnorias-own-format-prints-the-letters-and-drops-the-value-so-the-test-reads-the-whole-line)
- [A test that needs a migrated SQLite database copies one migrated once per run: every commit of a migration pays an fsync](testing.md#a-test-that-needs-a-migrated-sqlite-database-copies-one-migrated-once-per-run-every-commit-of-a-migration-pays-an-fsync)
- [A device's counter holds its last value while the device is off: test every state the device reports, and check a sum against the device's own total](testing.md#a-devices-counter-holds-its-last-value-while-the-device-is-off-test-every-state-the-device-reports-and-check-a-sum-against-the-devices-own-total)
- [A synthetic load is measured at two sizes before the test that uses it counts: a driver or compiler drops work whose result nobody reads](testing.md#a-synthetic-load-is-measured-at-two-sizes-before-the-test-that-uses-it-counts-a-driver-or-compiler-drops-work-whose-result-nobody-reads)
- [A check run before a commit reads the tree that commit will make, not HEAD: a new file is missing from HEAD until the commit the check was meant to stop](testing.md#a-check-run-before-a-commit-reads-the-tree-that-commit-will-make-not-head-a-new-file-is-missing-from-head-until-the-commit-the-check-was-meant-to-stop)
- [A Bus error in a test that maps a file means a full disk or quota, often `/tmp`: look at the free space before the code, and reserve a mapped file with `posix_fallocate`](testing.md#a-bus-error-in-a-test-that-maps-a-file-means-a-full-disk-or-quota-often-tmp-look-at-the-free-space-before-the-code-and-reserve-a-mapped-file-with-posix_fallocate)
- [A reference read through the reader under test agrees with its bug: read the expected values another way](testing.md#a-reference-read-through-the-reader-under-test-agrees-with-its-bug-read-the-expected-values-another-way)
