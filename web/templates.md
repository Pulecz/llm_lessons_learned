# Web pages: templates

## Text about people names no gender: guard every template and string literal a user reads

**Applies:** go-template, general · **Seen on:** Go 1.27 · **Caught by:** a Go test that walks the syntax tree of every non-test file (`go/ast` string literals), the templates with their comments removed and the islands' strings, and fails on she, her, he, him and their forms · **Recorded cases:** 1

Labels, help, job titles and errors about a person (an artist, an author, a user) say they /
their, or name the role ("this artist"), never her / she or he / him. Wording drifts one string
at a time, so a review never sees it; a test over everything a user reads keeps it. Read string
literals and page text, not comments: a grep cannot tell them apart and drowns in comments. An
allowlist entry carries its reason and fails once it matches nothing.

## Each line of a code box keeps its newline inside its own span: an empty line without one has no height and vanishes

**Applies:** html, css · **Caught by:** a test that counts the rendered lines against the file's line count, not one that asserts the markup · **Recorded cases:** 1

When a code view wraps each line of a `pre` in its own element (`<span id="L5">`, styled as a block so a
line can be linked and marked), the line's newline goes inside that element. An empty line is then still
a line. Without the newline it is an empty block with no height, so it vanishes, and the numbers beside
the code run on past the last line shown. Without the stylesheet, the newlines inside the spans still
show the text line by line. `min-height` on the spans hides the defect and leaves the unstyled page run
together. A test that asserts the generated markup keeps the bug in: assert what renders.

```html
<!-- BAD: the empty line 2 has no newline, so it is a block with no height -->
<pre class="code"><span id="L1">def f():</span><span id="L2"></span><span id="L3">    return 1</span></pre>
```

```html
<style>pre.code span[id] { display: block; }</style>
<pre class="code"><span id="L1">def f():
</span><span id="L2">
</span><span id="L3">    return 1
</span></pre>
```

## A region a script swaps in comes from the page's own template: one named template renders it in the page and as a fragment, never a copy built in JS

**Applies:** go-template, dom · **Caught by:** a test that renders the page and the fragment and finds the fragment inside the page; a browser test that swaps and looks for each piece · **Recorded cases:** 1

A page that replaces a region in place (the next video's sidebar, a row after a save) needs that region's
markup without a reload. Building it in JS from JSON makes a second copy of the template. The copies drift:
a field added to the template and not to the builder is simply missing after a swap, and nothing fails.
Render the region from one named template, both inside the page and alone at a fragment endpoint. The
script fetches the fragment and sets the wrapper's `innerHTML`, so the wrapper and the hooks on it stay,
then starts the region's scripts again.

```ts
// BAD: a second copy of the template; a field added to the template is missing after a swap
aside.innerHTML = metaHTML(await (await fetch(`/api/media/${id}`)).json());
```

```html
{{define "meta"}}<ul class="artists">{{range .Artists}}<li class="pcard">{{.}}</li>{{end}}</ul>
<section class="markers">{{len .Markers}} markers</section>{{end}}
{{define "video"}}<main><video src="/blob/{{.ID}}"></video></main>
<aside class="meta" data-edit="{{.ID}}">{{template "meta" .}}</aside>{{end}}
```

```go
package frag

import (
	"embed"
	"html/template"
	"net/http"
)

//go:embed templates/*.html
var templatesFS embed.FS

// One named template, "meta", renders the sidebar inside the page and alone as a fragment.
var tpl = template.Must(template.ParseFS(templatesFS, "templates/*.html"))

type Video struct {
	ID         int
	Artists []string
	Markers    []int
}

func load(id int) Video { return Video{ID: id, Artists: []string{"a", "b"}, Markers: []int{3, 9}} }

func page(w http.ResponseWriter, r *http.Request) { _ = tpl.ExecuteTemplate(w, "video", load(7)) }

// The in-page swap fetches this and sets the aside's innerHTML: the wrapper and its hooks stay.
func meta(w http.ResponseWriter, r *http.Request) { _ = tpl.ExecuteTemplate(w, "meta", load(7)) }
```
