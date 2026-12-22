# Go: http

## Build the handler your server serves in one function, and test that one

**Applies:** general · **Recorded cases:** 1

Middleware wraps a mux: a page policy header, a login check, a feature switch, a version header. When `main`
builds its chain by hand and the tests drive another builder, a wrapper added to the tested one is green in every
test and absent in production, and nothing fails. Write one function that returns the served handler, call it
from `main` and from the tests that check the wrappers, and keep the chain's pieces (the inner guards, the outer
headers) in named functions both builders call. A list of public paths is data the login check reads, not a
second copy of the route table's public rows.

```go
// BAD: main builds its own chain; the tests drive routes(), which has more
func (s *Server) Run() error {
	return http.ListenAndServe(s.addr, s.requireAuth(s.guard(s.mux())))
}

func (s *Server) routes() http.Handler {
	return withPolicy(s.guard(s.mux())) // "Run wraps the mux the same way"
}
```

```go
// Package site builds the one handler its program serves and its tests drive.
package site

import "net/http"

// Policy is the page policy every answer carries.
const Policy = "default-src 'self'"

// Handler is what main serves: the routes behind the login check, the page
// policy outside both, so the login page carries it too.
func Handler(loggedIn func(*http.Request) bool) http.Handler {
	return withPolicy(requireLogin(loggedIn, routes()))
}

func routes() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /login", func(w http.ResponseWriter, _ *http.Request) { _, _ = w.Write([]byte("login")) })
	mux.HandleFunc("GET /", func(w http.ResponseWriter, _ *http.Request) { _, _ = w.Write([]byte("home")) })
	return mux
}

func withPolicy(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Security-Policy", Policy)
		next.ServeHTTP(w, r)
	})
}

func requireLogin(loggedIn func(*http.Request) bool, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/login" && !loggedIn(r) {
			http.Redirect(w, r, "/login", http.StatusFound)
			return
		}
		next.ServeHTTP(w, r)
	})
}
```

```go
// file: site_test.go
package site

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

// TestHandlerCarriesPolicy drives Handler, the chain main serves, with no
// login: the login page and the redirect both carry the policy.
func TestHandlerCarriesPolicy(t *testing.T) {
	h := Handler(func(*http.Request) bool { return false })
	for _, p := range []string{"/login", "/"} {
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, p, nil))
		if got := rec.Header().Get("Content-Security-Policy"); got != Policy {
			t.Errorf("%s: policy %q (status %d)", p, got, rec.Code)
		}
	}
}
```

## Check an outbound fetch's address when it connects: the client follows redirects past a URL check

**Applies:** go · **Caught by:** an outside review (another model reading the commits) · **Recorded cases:** 1

A handler that fetches a URL it was given (an image proxy, a webhook, an import) usually checks that URL first:
https only, and the host must not resolve to loopback, a private range or link-local. `http.Client` then follows
up to ten redirects on its own, and none of them passes that check, so one 302 from any public server sends the
next request to `http://127.0.0.1:<port>/` or to `169.254.169.254`. A name that resolves to a public address at the
check and to a private one at the fetch (DNS rebinding) gets past it too. Put the address check where the
connection is made: a `net.Dialer` whose `Control` function sees the resolved `ip:port` after DNS and before
`connect(2)`, and refuses an inward one. Add `CheckRedirect` for what only a URL shows (the scheme, a hop cap).
Set the transport's `Proxy` to nil, or the dialer only ever sees the proxy's address.

```go
// BAD: the check covers the first URL; the client follows redirects unchecked
if err := validateURL(raw); err != nil {
	return err
}
resp, err := (&http.Client{Timeout: 20 * time.Second}).Get(raw)
```

```go
// Package fetch gets a URL from the public internet only.
package fetch

import (
	"errors"
	"net"
	"net/http"
	"net/netip"
	"syscall"
	"time"
)

// ErrInward is a fetch refused because it would reach this machine or a
// private network.
var ErrInward = errors.New("fetch: an inward address")

var inward = []netip.Prefix{
	netip.MustParsePrefix("0.0.0.0/8"),
	netip.MustParsePrefix("100.64.0.0/10"),
	netip.MustParsePrefix("240.0.0.0/4"),
}

// Public says whether a fetch may connect to ip.
func Public(ip netip.Addr) bool {
	ip = ip.Unmap() // ::ffff:127.0.0.1 is 127.0.0.1
	if !ip.IsValid() || ip.IsLoopback() || ip.IsPrivate() || ip.IsUnspecified() ||
		ip.IsLinkLocalUnicast() || ip.IsLinkLocalMulticast() || ip.IsMulticast() {
		return false
	}
	for _, p := range inward {
		if p.Contains(ip) {
			return false
		}
	}
	return true
}

// control runs after DNS and before connect(2), with the resolved "ip:port".
func control(_, address string, _ syscall.RawConn) error {
	ap, err := netip.ParseAddrPort(address)
	if err != nil || !Public(ap.Addr()) {
		return ErrInward
	}
	return nil
}

// NewClient is the only client that fetches a given URL: every connection it
// makes, the first, a redirect's or a changed DNS answer's, is checked.
func NewClient() *http.Client {
	return &http.Client{
		Timeout: 20 * time.Second,
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			if len(via) >= 5 || req.URL.Scheme != "https" {
				return ErrInward
			}
			return nil
		},
		Transport: &http.Transport{
			Proxy:       nil, // through a proxy the dialer sees only the proxy
			DialContext: (&net.Dialer{Timeout: 10 * time.Second, Control: control}).DialContext,
		},
	}
}
```

```go
// file: fetch_test.go
package fetch

import (
	"errors"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
)

// TestNewClientNeverReachesLoopback drives the client alone, with no URL check
// in front: the loopback server sees no request.
func TestNewClientNeverReachesLoopback(t *testing.T) {
	var hits atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) { hits.Add(1) }))
	defer srv.Close()
	resp, err := NewClient().Get(srv.URL)
	if err == nil {
		_ = resp.Body.Close()
		t.Fatal("the client reached a loopback server")
	}
	if !errors.Is(err, ErrInward) {
		t.Errorf("err = %v, want ErrInward", err)
	}
	if n := hits.Load(); n != 0 {
		t.Errorf("the server saw %d requests", n)
	}
}
```

## `html/template`'s `Clone` copies every parse tree: parse a rarely used variant at first use, once

**Applies:** go · **Seen on:** go 1.27 · **Recorded cases:** 2

`(*template.Template).Clone` returns a set you can add to or override without touching the original, and it pays
for that by copying every template's parse tree. A server that clones its whole page set once a variant at start
(a theme, a role, a mode) holds one more copy of every page a variant, whether or not anyone asks for it. A set that
has executed cannot be cloned at all (`html/template: cannot Clone ... after it has executed`), so "clone when the
first request needs it" does not work either. Keep a function that parses the variant from the sources, and run it
behind a `sync.Once` at the first request that needs the variant. Or keep one parse that nothing ever executes, and
clone that at first use: a clone of a set that has never run works, and costs about half a parse.

```go
// BAD: three more copies of every page's parse tree, in every server, used or not
for i, role := range roles {
	s.modePages[i] = template.Must(template.Must(s.pages[i].Clone()).Parse(modeOverrides(role)))
}
```

```go
// Package pages serves a page set and one variant of it that few requests ask for.
package pages

import (
	"html/template"
	"sync"
)

const (
	base    = `{{define "page"}}<main>{{template "body" .}}</main>{{end}}{{define "body"}}plain{{end}}`
	variant = `{{define "body"}}variant{{end}}`
)

// Set holds the pages every request uses, and the variant once one asked for it.
type Set struct {
	pages *template.Template

	once    sync.Once
	variant *template.Template
	err     error
}

// New parses the pages every request uses.
func New() (*Set, error) {
	t, err := template.New("pages").Parse(base)
	if err != nil {
		return nil, err
	}
	return &Set{pages: t}, nil
}

// Pages is the set for a request: the variant's, parsed from the sources at the
// first call that asks for it, or the plain one.
func (s *Set) Pages(wantVariant bool) (*template.Template, error) {
	if !wantVariant {
		return s.pages, nil
	}
	s.once.Do(func() {
		t, err := template.New("pages").Parse(base)
		if err == nil {
			t, err = t.Parse(variant)
		}
		s.variant, s.err = t, err
	})
	return s.variant, s.err
}
```

## A value fixed for the process goes into the template text before the parse, not through a func every page calls

**Applies:** go · **Recorded cases:** 1

In `html/template` a `{{f}}` inside an attribute runs `f` through reflection, and then the two or three escaper funcs
the attribute's context adds, on every render. A value that never changes while the process runs (a path prefix, a
base URL, a build id) written as a func is paid on every address of every page, whether the value is set or empty.
Write it into the template text before `Parse` (`strings.ReplaceAll` on each file), parse once per value, and keep
the func under the same name for a spelling the replace misses. Text written in this way skips the escaper, so check
the value at start: only characters that are safe in HTML and in a URL.

```go
// BAD: a reflective call, plus the URL escaper's, on every address of every page
t := template.Must(template.New("").Funcs(template.FuncMap{
	"pfx": func() string { return prefix },
}).ParseFS(files, "templates/*.html"))
```

```go
// Package pages parses its templates with a value fixed for the process, a
// path prefix, written into their text.
package pages

import (
	"fmt"
	"html/template"
	"io/fs"
	"path"
	"strings"
)

// Parse parses the files of fsys that match glob, each {{pfx}} in their text
// replaced by prefix first. The func pfx stays, for a spelling such as
// {{ pfx }} that the replace misses.
func Parse(fsys fs.FS, glob, prefix string) (*template.Template, error) {
	if strings.ContainsAny(prefix, "<>\"'& ") {
		return nil, fmt.Errorf("prefix %q: it is written into the pages unescaped", prefix)
	}
	t := template.New("").Funcs(template.FuncMap{"pfx": func() string { return prefix }})
	names, err := fs.Glob(fsys, glob)
	if err != nil {
		return nil, err
	}
	if len(names) == 0 {
		return nil, fmt.Errorf("no file matches %s", glob)
	}
	for _, n := range names {
		b, err := fs.ReadFile(fsys, n)
		if err != nil {
			return nil, err
		}
		src := strings.ReplaceAll(string(b), "{{pfx}}", prefix)
		if _, err := t.New(path.Base(n)).Parse(src); err != nil {
			return nil, err
		}
	}
	return t, nil
}
```

```go
// file: pages_test.go
package pages

import (
	"strings"
	"testing"
	"testing/fstest"
)

func TestParse(t *testing.T) {
	files := fstest.MapFS{"p/a.html": {Data: []byte(`<a href="{{pfx}}/x">x</a><a href="{{ pfx }}/y">y</a>`)}}
	tm, err := Parse(files, "p/*.html", "/app")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(tm.Lookup("a.html").Tree.Root.String(), `<a href="/app/x">`) {
		t.Errorf("the prefix is not in the text: %s", tm.Lookup("a.html").Tree.Root)
	}
	var b strings.Builder
	if err := tm.ExecuteTemplate(&b, "a.html", nil); err != nil {
		t.Fatal(err)
	}
	if want := `<a href="/app/x">x</a><a href="/app/y">y</a>`; b.String() != want {
		t.Errorf("got %s, want %s", b.String(), want)
	}
	if _, err := Parse(files, "p/*.html", `/a"b`); err == nil {
		t.Error("a prefix with a quote was taken")
	}
}
```

## Register routes through a wrapper kept out of line: `ServeMux` looks up its caller's line on every registration

**Applies:** go · **Seen on:** go 1.27.5 (`net/http` since 1.22's patterns) · **Recorded cases:** 1

`http.ServeMux` notes, for every pattern you register, the file and line that registered it, so a conflict can
name both places: `registerErr` calls `runtime.Caller(3)`. Finding a frame's line walks its function's encoded
line table from the function's start to the frame's instruction. If that frame is a small wrapper the compiler
inlined into one long function that registers hundreds of routes, every lookup walks the long function, further
for each later route: quadratic in its length. Mark the wrapper `//go:noinline`, so the frame is its own small
body. A conflict's panic still names both patterns; the line it gives is the wrapper's.

```go
// BAD: inlined into a 470-line route function; ServeMux's caller lookup walks that function each time
func (m *routeMux) HandleFunc(pattern string, h func(http.ResponseWriter, *http.Request)) {
	m.patterns = append(m.patterns, pattern)
	m.ServeMux.HandleFunc(pattern, h)
}
```

```go
// Package routes registers a server's routes on a mux that remembers them.
package routes

import "net/http"

// Mux is a ServeMux that remembers its patterns, so a test can walk them.
type Mux struct {
	*http.ServeMux
	Patterns []string
}

// NewMux returns an empty Mux.
func NewMux() *Mux { return &Mux{ServeMux: http.NewServeMux()} }

// HandleFunc registers h for pattern. It is never inlined: ServeMux looks up
// the line of the frame that called it on every registration, and that frame
// is this one; inlined into a long function, the lookup would walk all of it.
//
//go:noinline
func (m *Mux) HandleFunc(pattern string, h func(http.ResponseWriter, *http.Request)) {
	m.Patterns = append(m.Patterns, pattern)
	m.ServeMux.HandleFunc(pattern, h)
}
```
