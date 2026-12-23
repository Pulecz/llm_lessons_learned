# Go: 75 lessons

Written by a script from private notes; never edited here.

## Build

- [Embed a generated asset by a pattern that must match: `//go:embed static` builds without it](build.md#embed-a-generated-asset-by-a-pattern-that-must-match-goembed-static-builds-without-it)
- [Time a clean build with a private `GOCACHE`, never `go clean -cache`: it empties the cache of every project](build.md#time-a-clean-build-with-a-private-gocache-never-go-clean--cache-it-empties-the-cache-of-every-project)
- [Check that a `-trimpath` cgo build is reproducible with an empty `GOCACHE`: a cached C object keeps the dir it was compiled in](build.md#check-that-a--trimpath-cgo-build-is-reproducible-with-an-empty-gocache-a-cached-c-object-keeps-the-dir-it-was-compiled-in)
- [Vendor each commit from its own tree: `go mod vendor` keeps only the packages that tree imports](build.md#vendor-each-commit-from-its-own-tree-go-mod-vendor-keeps-only-the-packages-that-tree-imports)
- [A file name that ends in an OS or architecture is a build constraint: `browser_android_test.go` never builds on linux](build.md#a-file-name-that-ends-in-an-os-or-architecture-is-a-build-constraint-browser_android_testgo-never-builds-on-linux)
- [Read `go mod tidy -diff` before tidying: a module only a dependency's tests need can raise your `go` line](build.md#read-go-mod-tidy--diff-before-tidying-a-module-only-a-dependencys-tests-need-can-raise-your-go-line)
- [Count lint findings with the caps off: golangci-lint prints 3 per identical message and drops the rest from its total](build.md#count-lint-findings-with-the-caps-off-golangci-lint-prints-3-per-identical-message-and-drops-the-rest-from-its-total)
- [A directory inside the module without its own `go.mod` is part of `./...`, git-ignored or not: give clones a module](build.md#a-directory-inside-the-module-without-its-own-gomod-is-part-of--git-ignored-or-not-give-clones-a-module)
- [Never name a make variable after a Go environment variable: make exports it to every `go` command](build.md#never-name-a-make-variable-after-a-go-environment-variable-make-exports-it-to-every-go-command)
- [A test that runs a script stats it first: Go's test cache never sees a file only a child process reads](build.md#a-test-that-runs-a-script-stats-it-first-gos-test-cache-never-sees-a-file-only-a-child-process-reads)

## Cli

- [cobra runs a command with arguments it never declared: set `Args` on every command](cli.md#cobra-runs-a-command-with-arguments-it-never-declared-set-args-on-every-command)
- [Print a typed error's extra fields at the top: `Error()` alone drops them](cli.md#print-a-typed-errors-extra-fields-at-the-top-error-alone-drops-them)
- [Stream a long command's output: a buffered run looks like a freeze](cli.md#stream-a-long-commands-output-a-buffered-run-looks-like-a-freeze)
- [A count someone will act on saves the rows to act on in the same pass](cli.md#a-count-someone-will-act-on-saves-the-rows-to-act-on-in-the-same-pass)
- [A refusal is its own error: returning `err` when `ok` is false returns nil](cli.md#a-refusal-is-its-own-error-returning-err-when-ok-is-false-returns-nil)

## Files

- [A file that holds a secret is created 0600, and a rewrite renames a new 0600 file over it: `os.WriteFile` keeps an old file's mode](files.md#a-file-that-holds-a-secret-is-created-0600-and-a-rewrite-renames-a-new-0600-file-over-it-oswritefile-keeps-an-old-files-mode)
- [Limit what an archive entry unpacks to, and hold a big one's place until its bytes are stored: a limit on the read alone leaves the queue behind it full](files.md#limit-what-an-archive-entry-unpacks-to-and-hold-a-big-ones-place-until-its-bytes-are-stored-a-limit-on-the-read-alone-leaves-the-queue-behind-it-full)

## Formats

- [A file name in a one-entry-per-line file: a line break in it makes a second entry](formats.md#a-file-name-in-a-one-entry-per-line-file-a-line-break-in-it-makes-a-second-entry)
- [A token split at its separator can split into nothing: check the count before reading a part](formats.md#a-token-split-at-its-separator-can-split-into-nothing-check-the-count-before-reading-a-part)
- [A recursive parse of a user's text needs a depth limit: a stack overflow ends the process, recover does not catch it](formats.md#a-recursive-parse-of-a-users-text-needs-a-depth-limit-a-stack-overflow-ends-the-process-recover-does-not-catch-it)

## Http

- [Build the handler your server serves in one function, and test that one](http.md#build-the-handler-your-server-serves-in-one-function-and-test-that-one)
- [Check an outbound fetch's address when it connects: the client follows redirects past a URL check](http.md#check-an-outbound-fetchs-address-when-it-connects-the-client-follows-redirects-past-a-url-check)
- [`html/template`'s `Clone` copies every parse tree: parse a rarely used variant at first use, once](http.md#htmltemplates-clone-copies-every-parse-tree-parse-a-rarely-used-variant-at-first-use-once)
- [A value fixed for the process goes into the template text before the parse, not through a func every page calls](http.md#a-value-fixed-for-the-process-goes-into-the-template-text-before-the-parse-not-through-a-func-every-page-calls)
- [Register routes through a wrapper kept out of line: `ServeMux` looks up its caller's line on every registration](http.md#register-routes-through-a-wrapper-kept-out-of-line-servemux-looks-up-its-callers-line-on-every-registration)

## Measure

- [A measure that splits its unit checks each border too, and is tested on a fault that only a border holds](measure.md#a-measure-that-splits-its-unit-checks-each-border-too-and-is-tested-on-a-fault-that-only-a-border-holds)
- [A test run once per mode reads the mode back first: a setting saved where nothing reads it runs one mode twice](measure.md#a-test-run-once-per-mode-reads-the-mode-back-first-a-setting-saved-where-nothing-reads-it-runs-one-mode-twice)
- [A mutation check compiles the mutated package before it counts a failure: a mutation that leaves a variable unused fails go test too](measure.md#a-mutation-check-compiles-the-mutated-package-before-it-counts-a-failure-a-mutation-that-leaves-a-variable-unused-fails-go-test-too)
- [A benchmark on a copy of a data folder rewrites the copy's config and prints the file it opened: a copied config names the original](measure.md#a-benchmark-on-a-copy-of-a-data-folder-rewrites-the-copys-config-and-prints-the-file-it-opened-a-copied-config-names-the-original)
- [A benchmark of a small function times the copy inlined into its loop: keep the measured body out of line, or the benchmark's concrete types change the code](measure.md#a-benchmark-of-a-small-function-times-the-copy-inlined-into-its-loop-keep-the-measured-body-out-of-line-or-the-benchmarks-concrete-types-change-the-code)
- [A benchmark input that repeats every iteration trains the branch predictor: time a size it cannot learn as well](measure.md#a-benchmark-input-that-repeats-every-iteration-trains-the-branch-predictor-time-a-size-it-cannot-learn-as-well)
- [Time a server with its background jobs off: a job left waiting in the copied data starts with it and holds the database](measure.md#time-a-server-with-its-background-jobs-off-a-job-left-waiting-in-the-copied-data-starts-with-it-and-holds-the-database)
- [A test's made-up path beside real temp files sorts by where TMPDIR is: give it a name that sorts first anywhere](measure.md#a-tests-made-up-path-beside-real-temp-files-sorts-by-where-tmpdir-is-give-it-a-name-that-sorts-first-anywhere)

## Modules

- [One library, different rules per operation: test each call you make on each input class](modules.md#one-library-different-rules-per-operation-test-each-call-you-make-on-each-input-class)
- [Escape the path in an SQLite file URI: a hash or question mark in it opens another file](modules.md#escape-the-path-in-an-sqlite-file-uri-a-hash-or-question-mark-in-it-opens-another-file)
- [Write a pair's anti-join as NOT EXISTS: SQLite answers (a, b) NOT IN (a list) by walking the whole list for each row](modules.md#write-a-pairs-anti-join-as-not-exists-sqlite-answers-a-b-not-in-a-list-by-walking-the-whole-list-for-each-row)
- [Put a plus before a column that only filters: SQLite takes a sparse index on it and walks every row that has a value](modules.md#put-a-plus-before-a-column-that-only-filters-sqlite-takes-a-sparse-index-on-it-and-walks-every-row-that-has-a-value)
- [Write UNION ALL inside an IN list: since SQLite 3.53 a UNION sorts and merges its arms](modules.md#write-union-all-inside-an-in-list-since-sqlite-353-a-union-sorts-and-merges-its-arms)
- [Name the index for a newest-N query: SQLite 3.53 can sort the whole table for ORDER BY id DESC LIMIT ?](modules.md#name-the-index-for-a-newest-n-query-sqlite-353-can-sort-the-whole-table-for-order-by-id-desc-limit-)
- [Fill every index a benchmark copy's real data fills: SQLite 3.53 writes a stat row for an empty partial index, 3.45 none](modules.md#fill-every-index-a-benchmark-copys-real-data-fills-sqlite-353-writes-a-stat-row-for-an-empty-partial-index-345-none)
- [Walk a big-blob SQLite table by its key index alone: selecting any other column reads every row](modules.md#walk-a-big-blob-sqlite-table-by-its-key-index-alone-selecting-any-other-column-reads-every-row)
- [Read a sorted page's ids first when most rows tie: SQLite computes each competing row's whole select list](modules.md#read-a-sorted-pages-ids-first-when-most-rows-tie-sqlite-computes-each-competing-rows-whole-select-list)
- [Add a measured amount into a per-second event row: INSERT OR IGNORE drops the second one](modules.md#add-a-measured-amount-into-a-per-second-event-row-insert-or-ignore-drops-the-second-one)
- [Take a Starlark value by its type, never through `String()`: bytes print as their literal](modules.md#take-a-starlark-value-by-its-type-never-through-string-bytes-print-as-their-literal)
- [Keep a matched row at the write with a fill-only upsert: overwriting it and putting it back after keeps the overwrite when anything stops between](modules.md#keep-a-matched-row-at-the-write-with-a-fill-only-upsert-overwriting-it-and-putting-it-back-after-keeps-the-overwrite-when-anything-stops-between)
- [Read what a handler needs before its row cursor opens: on a pool of one connection a query inside it waits forever](modules.md#read-what-a-handler-needs-before-its-row-cursor-opens-on-a-pool-of-one-connection-a-query-inside-it-waits-forever)
- [Read a batch before its SQLite transaction opens: a writer that reads files with the lock held starves every other process's writes](modules.md#read-a-batch-before-its-sqlite-transaction-opens-a-writer-that-reads-files-with-the-lock-held-starves-every-other-processs-writes)
- [Put a JSON id list first with CROSS JOIN: with statistics SQLite can walk the whole list once per row of the big table](modules.md#put-a-json-id-list-first-with-cross-join-with-statistics-sqlite-can-walk-the-whole-list-once-per-row-of-the-big-table)
- [Triggers that keep rows equal start each other: every insert in them takes OR IGNORE](modules.md#triggers-that-keep-rows-equal-start-each-other-every-insert-in-them-takes-or-ignore)
- [Count from the index alone: ask the column it lacks as a list of the ids that are out](modules.md#count-from-the-index-alone-ask-the-column-it-lacks-as-a-list-of-the-ids-that-are-out)

## Processes

- [A child's peak memory from wait4 carries its parent's: compare it with your own peak](processes.md#a-childs-peak-memory-from-wait4-carries-its-parents-compare-it-with-your-own-peak)
- [A test's background children outlive the process its cleanup kills: kill the process group](processes.md#a-tests-background-children-outlive-the-process-its-cleanup-kills-kill-the-process-group)
- [Mark a test run in the environment and sweep for it afterwards: a leftover process fails the run](processes.md#mark-a-test-run-in-the-environment-and-sweep-for-it-afterwards-a-leftover-process-fails-the-run)
- [A job a restart runs again selects only what is left: mark each item it finished](processes.md#a-job-a-restart-runs-again-selects-only-what-is-left-mark-each-item-it-finished)
- [A test that queues a job waits for the queue's own worker: doing the job by hand races it](processes.md#a-test-that-queues-a-job-waits-for-the-queues-own-worker-doing-the-job-by-hand-races-it)
- [A sleep taken out of a test may also have ordered a goroutine the call started: wait for that one too](processes.md#a-sleep-taken-out-of-a-test-may-also-have-ordered-a-goroutine-the-call-started-wait-for-that-one-too)
- [A mutant of code that starts a program can make it run without end: run each mutant inside a memory cap](processes.md#a-mutant-of-code-that-starts-a-program-can-make-it-run-without-end-run-each-mutant-inside-a-memory-cap)
- [An ffmpeg graph with N inputs holds N decoders at once: batch a many-input encode and measure its peak at N](processes.md#an-ffmpeg-graph-with-n-inputs-holds-n-decoders-at-once-batch-a-many-input-encode-and-measure-its-peak-at-n)
- [A background loop with no stop keeps its owner alive: end it on a context, and wait for it at shutdown](processes.md#a-background-loop-with-no-stop-keeps-its-owner-alive-end-it-on-a-context-and-wait-for-it-at-shutdown)
- [A fake of another program refuses what the real one refuses: put the program's input limits into the fake](processes.md#a-fake-of-another-program-refuses-what-the-real-one-refuses-put-the-programs-input-limits-into-the-fake)
- [A backlog sent into a buffered channel before its reader runs waits at the channel's size: hand it to the worker as a list](processes.md#a-backlog-sent-into-a-buffered-channel-before-its-reader-runs-waits-at-the-channels-size-hand-it-to-the-worker-as-a-list)
- [A leftover check looks at what its own run made: a glob of a shared directory fails on another run's files](processes.md#a-leftover-check-looks-at-what-its-own-run-made-a-glob-of-a-shared-directory-fails-on-another-runs-files)
- [A tool's nothing-to-do answer is a success too: accept every success line it prints](processes.md#a-tools-nothing-to-do-answer-is-a-success-too-accept-every-success-line-it-prints)

## Reconcile

- [A file at the path is yours only when its content matches](reconcile.md#a-file-at-the-path-is-yours-only-when-its-content-matches)
- [Plan, status and verify share one comparison](reconcile.md#plan-status-and-verify-share-one-comparison)
- [Normalize both sides before comparing: `0644` is `644`](reconcile.md#normalize-both-sides-before-comparing-0644-is-644)
- [A map key carries every dimension of identity, the host too](reconcile.md#a-map-key-carries-every-dimension-of-identity-the-host-too)
- [An empty value and a missing key are two declarations: read the map with its second value](reconcile.md#an-empty-value-and-a-missing-key-are-two-declarations-read-the-map-with-its-second-value)

## Remote shell

- [A probe never throws its errors away: denied is not absent](remote-shell.md#a-probe-never-throws-its-errors-away-denied-is-not-absent)
- [Test generated shell by running it under `sh` with a fake command, not with canned replies](remote-shell.md#test-generated-shell-by-running-it-under-sh-with-a-fake-command-not-with-canned-replies)
- [`mkdir -p` through sudo leaves every new parent root-owned: make the directories as the file's user, a root chown follows the user's links](remote-shell.md#mkdir--p-through-sudo-leaves-every-new-parent-root-owned-make-the-directories-as-the-files-user-a-root-chown-follows-the-users-links)
- [`reset-failed` before restarting a unit: past its start limit a restart is refused](remote-shell.md#reset-failed-before-restarting-a-unit-past-its-start-limit-a-restart-is-refused)
- [A step that changes two things does the one that can fail first, and its read checks both](remote-shell.md#a-step-that-changes-two-things-does-the-one-that-can-fail-first-and-its-read-checks-both)
- [A failed command's reason can be on stdout: never report its stderr alone](remote-shell.md#a-failed-commands-reason-can-be-on-stdout-never-report-its-stderr-alone)
- [A batch read must answer as the per-name query does: `pacman -Q <name>` also matches what a package provides](remote-shell.md#a-batch-read-must-answer-as-the-per-name-query-does-pacman--q-name-also-matches-what-a-package-provides)
