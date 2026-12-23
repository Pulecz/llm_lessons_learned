# Web pages: security

## Refuse another site's POST by Sec-Fetch-Site, then by Origin: plain http on the LAN sends no Sec-Fetch-Site

**Applies:** http · **Seen on:** Firefox 160.0, Chromium 151.0.7922.34 (playwright-go v0.6201.1), Go 1.27 · **Caught by:** a browser test on a LAN-like name mapped to loopback · **Recorded cases:** 1

A server with no login, or one on 127.0.0.1, answers any page the person opens: a hidden form on another site posts
to it, and the browser runs on the same machine. With a login, a `SameSite=Lax` cookie still goes with a POST from
another port of the same host, which is same-site. Refuse every method but GET, HEAD and OPTIONS when
`Sec-Fetch-Site` is `cross-site` or `same-site`; when it is missing, refuse a present `Origin` that names another
host, `null` included; let a request with neither through (curl, hooks, players). Do not rely on `Sec-Fetch-Site`
alone: browsers send it to https and localhost only, so the phone on the LAN over plain http sends only `Origin`.
Never set `Referrer-Policy: no-referrer` on such pages: the browser then sends `Origin: null` on their own POSTs.

Both headers only say whether the two names match, and a stranger can point a name of theirs at 127.0.0.1 or at the
server's LAN address (DNS rebinding): `Origin` and `Host` are then the same foreign name. So before either check, on
every method, answer 421 to a `Host` that is not one of the server's own names, those of the LAN included.

```go
// BAD: login off answers every client on this machine, whatever page sent it
if !authActive() && privateClient(r.RemoteAddr) {
	next.ServeHTTP(w, r)
	return
}
```

```go
// Package guard refuses a request sent to a name that is not the server's own, and one that may
// change something when another site sent it.
package guard

import (
	"net/http"
	"net/url"
	"slices"
)

// CrossSite wraps every route, login on or off. hosts are the server's own names as a browser sends
// them, with the port unless it is the scheme's own: "127.0.0.1:8080", "localhost:8080", on the LAN
// "box.lan:8080" and "192.168.1.20:8080". A proxy in front passes the browser's Host on.
func CrossSite(hosts []string, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// First, reads too: under a stranger's name pointed here both checks below compare
		// that name with itself.
		if !slices.Contains(hosts, r.Host) {
			http.Error(w, "misdirected: not a name of this server", http.StatusMisdirectedRequest)
			return
		}
		if reason := refusal(r); reason != "" {
			http.Error(w, "refused: a page of another site sent this ("+reason+")", http.StatusForbidden)
			return
		}
		next.ServeHTTP(w, r)
	})
}

func refusal(r *http.Request) string {
	switch r.Method {
	case http.MethodGet, http.MethodHead, http.MethodOptions:
		return ""
	}
	if site := r.Header.Get("Sec-Fetch-Site"); site != "" {
		if site == "same-origin" || site == "none" {
			return ""
		}
		return "Sec-Fetch-Site: " + site // cross-site, same-site, or a value not known yet
	}
	origin := r.Header.Get("Origin")
	if origin == "" {
		return "" // not a browser: curl, a hook, a player
	}
	// The host only: a TLS proxy in front sends Origin https to a plain-http server.
	if u, err := url.Parse(origin); err != nil || u.Host == "" || u.Host != r.Host {
		return "Origin: " + origin
	}
	return ""
}
```

```go
package guard

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestCrossSite(t *testing.T) {
	h := CrossSite([]string{"127.0.0.1:8080", "box.lan:8080"}, http.HandlerFunc(func(http.ResponseWriter, *http.Request) {}))
	for _, c := range []struct {
		method, host, site, origin string
		want                       int
	}{
		{"POST", "evil.example:8080", "", "http://evil.example:8080", 421}, // the name points at 127.0.0.1
		{"POST", "evil.example:8080", "same-origin", "http://evil.example:8080", 421},
		{"GET", "evil.example:8080", "", "", 421}, // its page would read the answer
		{"POST", "box.lan:8080", "", "http://box.lan:8080", 200},
		{"POST", "box.lan:8080", "", "http://evil.example", 403},
		{"POST", "127.0.0.1:8080", "cross-site", "http://evil.example", 403},
	} {
		r := httptest.NewRequest(c.method, "/", nil)
		r.Host = c.host
		r.Header.Set("Sec-Fetch-Site", c.site)
		r.Header.Set("Origin", c.origin)
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Code != c.want {
			t.Errorf("%+v: got %d", c, w.Code)
		}
	}
}
```

## A server on 127.0.0.1 answers only its own Host names: under DNS rebinding another site's page is same-origin, and both cross-site checks pass it

**Applies:** http · **Seen on:** not run (read from code); the guard below vetted and tested with Go 1.27 · **Caught by:** handler tests that send a foreign `Host`, and a missing one, on GET and on POST · **Recorded cases:** 2

DNS rebinding: a page at `http://evil.example:<port>` whose name the attacker re-points at 127.0.0.1
sends its requests to the local server as its own origin. They carry no `Sec-Fetch-Site` over plain http, and `Origin`
equals `Host` (both `evil.example:<port>`), so a check of those two headers alone lets writes through, and the page
reads every answer, GETs included. Before any handler, on every method and on the not-found fallback, answer 421 to a
`Host` that is not exactly `127.0.0.1:<port>` or `localhost:<port>`, a missing one included. Compare a present
`Origin` with those same two origins, never with the request's own `Host`, which the attacker names: the lesson
above's `u.Host != r.Host` is safe only behind this check. Browsers' local-network protections are not counted on.

```go
// Package guard answers only the names this server is reached by on loopback.
package guard

import (
	"fmt"
	"net/http"
)

// OwnHost wraps every route, in front of CrossSite: DNS rebinding makes another
// site's page same-origin, so only the Host header still tells the two apart.
// A missing Host is "" and is refused too.
func OwnHost(port int, next http.Handler) http.Handler {
	allowed := map[string]bool{
		fmt.Sprintf("127.0.0.1:%d", port): true,
		fmt.Sprintf("localhost:%d", port): true,
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !allowed[r.Host] {
			msg := fmt.Sprintf("misdirected: open http://127.0.0.1:%d/", port)
			http.Error(w, msg, http.StatusMisdirectedRequest)
			return
		}
		next.ServeHTTP(w, r)
	})
}
```

## A rate limit in front of basic auth counts the 401s: size its burst from a counted first load behind the gate

**Applies:** http, firefox, chromium · **Caught by:** a counted first load behind the gate, with every request's status · **Recorded cases:** 2

After a 401, a browser sends the credentials ahead only to paths at or below the page's own directory
(RFC 7617, section 2.2). A page at `/room/x/` whose scripts and stylesheets sit at `/`
sends each of them once bare, gets a 401, and sends it again with the credentials. So a first load costs
about twice the page's file count. nginx's `limit_req` runs before `auth_basic`, so the 401s spend the
burst too. A burst sized from the page's file count refuses part of the first load with 503, and a page
whose form needs its scripts never shows it. Count a first load behind the gate, request by request,
and size the burst (and `limit_conn`, which counts each HTTP/2 stream) from that count, with room for a
second visitor behind the same address. Put `auth_basic` on the server, never in one `location`: there it guards
that location alone, and every other one answers without a login.

A page with more pictures than any sane burst (a gallery, a long list without `loading="lazy"`) needs the other
kind of limit: `delay=N` in place of `nodelay` serves the first N at once and makes the rest wait, so nothing
is refused below the burst. Size that burst for two HTTP/2 connections, not one: a browser holds up to 128
requests open on a connection, nginx closes a connection after `keepalive_requests` (1000), and the browser opens the
next while the first drains. 2 x 128 + N is the most one browser has waiting. Below that the page does not lose a
few pictures but all the rest: a refusal comes back at once, so the browser sends the next request at once.

**Check here (2026-12-23, nginx 1.30.9):** with `auth_basic` inside `location /` only, a file under `/gallery/`
answered 200 without a login. With the block below, `/` and that file answer 401 without one and 200 with it, and of
100 bare requests at once some still get 503: the 401s spend the burst as before.

```nginx
# BAD: sized for the page's own files; the first load's 401s spend the same burst
limit_req zone=general burst=20 nodelay;
```

```nginx
limit_req_zone $binary_remote_addr zone=general:10m rate=10r/s;
limit_req_zone $binary_remote_addr zone=gallery:10m rate=50r/s;
limit_conn_zone $binary_remote_addr zone=addr:10m;
server {
    # The gate stands on the server: every location inherits it, the next one added too. One meant to
    # be open says so itself: auth_basic off.
    auth_basic "gate";
    auth_basic_user_file htpasswd;
    # limit_req runs before auth_basic: a first load's 401s count toward the burst. The page sits
    # below /, so each of its root-level assets goes out bare (401), then with the credentials.
    # Burst sized from a counted first load behind the gate (33), with room for a second guest.
    location / {
        limit_req zone=general burst=60 nodelay;
        limit_conn addr 60;   # each HTTP/2 stream counts as a connection
    }
    # A gallery: 50 at once, the rest at the zone's rate, refused only past what one browser can have
    # waiting: 2 connections x 128 streams + 50 = 306.
    location /gallery/ {
        limit_req zone=gallery burst=320 delay=50;   # zone=gallery: its own, rate=50r/s
        limit_conn addr 260;
    }
}
```

## A phone that cannot reach a page served on the LAN: check the browser's Android "Nearby devices" permission before the firewall

**Applies:** general · **Recorded cases:** 1

A page served on the LAN can load on the computer and on other machines and still not reach a phone on the
same network. Android gives a browser the local network only with its "Nearby devices" permission;
without it the page does not load, and the firewall looks like the cause. When a phone alone cannot
reach a LAN page, check that permission for the browser before touching the firewall. Put the line in a
page's phone checklist.

## An address that names one record checks the id's shape before anything reads it: a path segment that reaches a query as a filter can act on every record

**Applies:** http, axum · **Caught by:** a test that sends query-shaped ids through the write path and proves the store saw none of them · **Recorded cases:** 1

A route like `/task/<id>/done` takes its id from the path, and the handler passes it on to whatever selects
the record. When that is a query language (a store's filter, a search, a SQL fragment built by hand), any
text in the path is a query too: `/task/status:pending/done` completes every pending task. Parse the path
segment into an id type that only the record id's shape passes (a UUID's 8-4-4-4-12 hex), in the layer that
talks to the store, before it starts, and answer anything else 400. Let every write take that type, never a
string, and keep a test that sends query-shaped ids and proves nothing reached the store.

```rust
// BAD: the path segment goes to the store as its filter
async fn done(Path(id): Path<String>) -> Response {
    run_task(&[&id, "done"]).await
}
```

```rust
/// A task id from the URL path. The store takes a filter where the id goes, so a path segment
/// like `status:pending` would select every pending task: only the 8-4-4-4-12 hex shape passes,
/// checked in the layer that starts the store's process, before it starts.
#[derive(Debug, Clone, PartialEq)]
pub struct TaskId(String);

impl TaskId {
    pub fn parse(s: &str) -> Result<TaskId, String> {
        let groups: Vec<&str> = s.split('-').collect();
        let shape = groups.len() == 5
            && groups.iter().zip([8, 4, 4, 4, 12]).all(|(g, n)| g.len() == n && g.bytes().all(|b| b.is_ascii_hexdigit()));
        if shape { Ok(TaskId(s.to_ascii_lowercase())) } else { Err(format!("not a task id: {s}")) }
    }
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

/// Every write takes a TaskId, never a string, so nothing unchecked reaches the store.
pub fn done(run: &mut impl FnMut(&[&str]), id: &TaskId) {
    run(&[id.as_str(), "done"]);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_query_shaped_id_runs_nothing() {
        let mut calls: Vec<Vec<String>> = Vec::new();
        let mut run = |args: &[&str]| calls.push(args.iter().map(|a| a.to_string()).collect());
        for path in ["status:pending", "+PENDING", "1", "a1b2c3d4-0000-0000-0000-00000000000g", ""] {
            match TaskId::parse(path) {
                Ok(id) => done(&mut run, &id),
                Err(e) => assert!(e.starts_with("not a task id")),
            }
        }
        let id = TaskId::parse("A1B2C3D4-1111-2222-3333-444455556666").unwrap();
        done(&mut run, &id);
        // only the one real id reached the store
        assert_eq!(calls, vec![vec!["a1b2c3d4-1111-2222-3333-444455556666".to_string(), "done".to_string()]]);
    }
}
```

## A form's CSRF field renders the token its response's cookie holds: a test sends the field the page carries, never the cookie jar's value

**Applies:** http, html · **Seen on:** FastAPI + Jinja2 + HTMX · **Recorded cases:** 1

In a double-submit CSRF scheme the form's hidden field and the cookie must hold the same token. When the
template fills the field from the cookie the request *brought*, while the middleware *sets* a token in the
response (a first visit, a rotation after a POST), the page carries a token its cookie no longer holds: a
first visit renders an empty field, and a form shown again with its error (a failed login) carries the
token the rotation just replaced. Pick the token before the route runs, keep it on the request, render
that one, and set the cookie only when it is new. A rotation after every POST also breaks the Back button
and a second tab; one token per cookie, renewed at login and logout, does not. A test reads the token from
the page's field, as a browser sends it: a helper that reads the client's cookie jar proves a path no
browser takes.

```python
# Starlette middleware dispatch: pick the token before the route, render that one.
token = cookie if cookie and valid(cookie) else new_token()
request.state.csrf_token = token          # the template's csrf_token() reads this, not request.cookies
response = await call_next(request)
if token != cookie:
    set_csrf_cookie(response, token)      # only a new token is set; other forms keep it

# The test sends what the page carries, never client.cookies:
token = re.search(r'name="csrf_token" value="([^"]*)"', page.text).group(1)
```

## An auth check that answers htmx apart is tested by the type both answers share: a route that tests for the redirect class runs on for anyone who sends HX-Request

**Applies:** htmx, fastapi, http · **Seen on:** htmx 2.0.4, fastapi 0.135.1, starlette 0.52.1 · **Caught by:** a test that POSTs with `HX-Request: true` and no session to each route that writes, and checks the answer is the login redirect and nothing was written · **Recorded cases:** 1

A login check written as a dependency often answers two ways: a normal request gets a 303 to the login
page, an htmx call gets a 200 with `HX-Redirect`, so htmx loads the login page whole instead of swapping
it into a box. When the two answers are of different classes (a `RedirectResponse` and a plain `Response`)
and each route asks "is this a redirect?", the htmx answer is taken for the user and the route runs on.
`HX-Request` is a header anyone can send, and a double-submit CSRF token is handed out by any page, so a
route that never reads the user does its write for anyone. Test the type both answers share (or return
one marker type), and test the refusal with the htmx header on every route that writes.

```python
# BAD: the htmx answer is a plain Response, so this lets it through
if isinstance(user, RedirectResponse):
    return user
```

```python
from fastapi import Depends, Request
from starlette.responses import RedirectResponse, Response


async def get_web_user(request: Request) -> "User | Response":
    user = await user_from_cookie(request)
    if user is not None:
        return user
    if request.headers.get("HX-Request"):
        answer = Response(status_code=200)
        answer.headers["HX-Redirect"] = "/login"
        return answer
    return RedirectResponse("/login", status_code=303)


async def edit(request: Request, user: "User | Response" = Depends(get_web_user)) -> Response:
    if isinstance(user, Response):  # both answers are a Response; a User never is
        return user
    return await save_edit(request, user)
```

## An escape written for text between tags leaves the quote: escape the quotes too before a value goes into an attribute

**Applies:** dom, html · **Seen on:** Firefox 162.0.2, Chromium 159 · **Caught by:** a test that renders the cell with a quote in the value and reads the attribute back · **Recorded cases:** 1

A helper that turns `&`, `<` and `>` into entities is enough for text between tags. Inside `title="..."` the quote
ends the value, and what follows it is read as more attributes, an event handler among them. A script that
builds HTML as a string has both places in one line, often for the same value, so keep one helper that escapes the
quotes as well and use it for both; it costs nothing between tags. Where a value has a closed list (a job's
kind, a state), refuse anything outside it at the route that stores it too, so no such row exists.

**Check here (2026-12-22):** the value `x" data-added="1`, set through `innerHTML` in a headless Firefox and a headless
Chromium: with the first helper the element has the title `x` and an attribute `data-added`; with the second its title is
the whole value and nothing is added.

```ts
// BAD: right between tags, wrong inside title="..."
const escapeText = (s: string) =>
  s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]!));
row.innerHTML = `<b title="${escapeText(kind)}">${escapeText(label)}</b>`;
```

```ts
const entities: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

/** Escapes a value for text and for an attribute in either kind of quotes. */
export function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => entities[c]);
}

export function kindCell(kind: string, label: string): string {
  return `<b title="${escapeHtml(kind)}">${escapeHtml(label)}</b>`;
}
```
