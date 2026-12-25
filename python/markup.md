# Python: markup

## Check a link's scheme after `html.unescape`: python-markdown keeps `&#106;avascript:` in `href`

**Applies:** python · **Seen on:** python-markdown 3.10.3, 3.11.0 · **Caught by:** a hostile fixture with an entity-encoded scheme · **Recorded cases:** 1

python-markdown copies a link target's character references into `href`
unchanged. The browser decodes them, so `&#106;avascript:alert(1)` runs as
`javascript:`. A filter that reads the raw value never sees `javascript:`.
Before checking a scheme, run `html.unescape`, strip control characters and
lowercase the value. Then allow a short list of schemes rather than deny one.

```python
# BAD
if href.lower().startswith("javascript:"):
    drop(link)
```

```python
import html
import re

import markdown

SAFE_SCHEMES = ("http:", "https:", "mailto:")
CONTROL = re.compile(r"[\x00-\x20\x7f-\x9f]")


def unsafe_scheme(url):
    """True when the decoded URL names a scheme outside SAFE_SCHEMES; relative URLs pass."""
    cleaned = CONTROL.sub("", html.unescape(url)).lower()
    head = re.split(r"[/?#]", cleaned, maxsplit=1)[0]
    return ":" in head and not head.startswith(SAFE_SCHEMES)


page = markdown.markdown("[x](&#106;avascript:alert(1))")
href = re.search(r'href="([^"]*)"', page).group(1)
assert href == "&#106;avascript:alert(1)"                 # kept verbatim
assert not href.lower().startswith("javascript:")         # what the raw check sees
assert unsafe_scheme(href)
assert unsafe_scheme("JAVA\tSCRIPT:alert(1)")
assert not unsafe_scheme("docs/notes.md")
assert not unsafe_scheme("https://example.org/a:b")
```

## Time a parser's size cap on its worst input shape, not on typical text

**Applies:** general · **Seen on:** python-markdown 3.10.3, 3.11.0 · **Caught by:** a test that renders the worst known shape at two sizes and checks the growth · **Recorded cases:** 1

A size cap bounds time only for the input it was timed on. python-markdown's
inline parser is quadratic per paragraph, and the shape sets the constant.
Prose with links takes 2.86 s at 256 KiB. Nested brackets take 10 s at 20 KB,
which extrapolates to half an hour at 256 KiB. Time the cap on the worst shape
known for the parser (nesting, brackets, unclosed delimiters), or bound the
time itself, for example a subprocess with a timeout.

```python
# BAD
MAX_BYTES = 256 * 1024   # 2.9 s at 256 KiB, timed on prose
```

```python
import time

import markdown

DEADLINE_S = 5.0


def seconds(text):
    start = time.perf_counter()
    markdown.markdown(text)
    return time.perf_counter() - start


def brackets(size):
    return "[" * (size // 2) + "]" * (size // 2)


prose = ("some *emphasis* and [a link](https://example.org/x) in a line\n" * 200)[:10_000]
small, large = seconds(brackets(5_000)), seconds(brackets(10_000))
assert large / small > 3                 # twice the input, about four times the time
assert large > 50 * seconds(prose)       # same size, the worst shape costs far more
cap = int(10_000 * (DEADLINE_S / large) ** 0.5)
assert cap < 256 * 1024                  # the deadline allows far less than the prose-timed cap
```

## Turn off pygments' `stripnl` and `ensurenl`, and remove `\r` first, when the tokens must add up to the file

**Applies:** python · **Seen on:** pygments 2.20.0, 2.21.0 · **Caught by:** a test that joins the token values and compares them with the input · **Recorded cases:** 1

A pygments lexer edits the text before it lexes it:
- `stripnl=True` drops leading and trailing blank lines;
- `ensurenl=True` adds a final newline;
- `\r\n` becomes `\n`.

Joined back, the tokens are not the file. Line numbers drift, and the page
shows text the repository does not hold. The options are lexer constructor
arguments, `get_lexer_for_filename(name, stripnl=False, ensurenl=False)`, not
arguments of `get_tokens()`. Remove `\r` yourself first, so the line count
is the one the rest of the page uses.

```python
# BAD
lexer = get_lexer_for_filename(name)
html_lines = render(lexer.get_tokens(text))   # tokens != text
```

```python
from pygments.lexers import get_lexer_for_filename

text = "\n\nx = 1\r\ny = 2"          # leading blank lines, CRLF, no final newline

default = get_lexer_for_filename("a.py")
assert "".join(v for _, v in default.get_tokens(text)) == "x = 1\ny = 2\n"

lexer = get_lexer_for_filename("a.py", stripnl=False, ensurenl=False)
assert "".join(v for _, v in lexer.get_tokens(text)) != text       # \r still dropped
clean = text.replace("\r", "")
assert "".join(v for _, v in lexer.get_tokens(clean)) == clean
```

## Give pandoc `<pre><code>`, never a bare `<pre>`: pandoc 3.14 reads a bare `<pre>` as a paragraph

**Applies:** general · **Seen on:** pandoc-bin 3.10.2 (a code block), 3.14 (a paragraph); 3.12.1 and 3.13 not run; the `<br>`: python-beautifulsoup4 4.15.0 · **Caught by:** a test that asserts one converted code line exactly, indent included · **Recorded cases:** 2

pandoc 3.14's HTML reader turns `<pre>` without a `<code>` child into a
paragraph: spaces become NBSP, `$` is escaped, and no code block is left.
`<pre><code>` is still a code block. MediaWiki and many other sites emit bare
`<pre>`, often with inline markup inside it. Before calling pandoc, rewrite each
`<pre>` to hold one `<code>` with the block's text. Turn each `<br>` into a
newline first: BeautifulSoup's `get_text()` gives `<br>` no text, which joins
the lines on either side. Assert one converted line exactly, as code: a
substring check passes on prose.

```sh
printf '%s' '<pre>a $x</pre>' | pandoc --from=html --to=gfm
printf '%s' '<pre><code>a $x</code></pre>' | pandoc --from=html --to=gfm
```

```python
from bs4 import BeautifulSoup


def pre_as_code(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for pre in soup.find_all("pre"):
        for br in pre.find_all("br"):
            br.replace_with("\n")  # get_text() gives a <br> no text
        text = pre.get_text()  # inline markup (<i>name</i>) cannot live in a code block
        pre.clear()
        code = soup.new_tag("code")
        code.string = text
        pre.append(code)
    return str(soup)


assert pre_as_code('<pre>install <i>LICENSE</i> "$pkgdir"</pre>') == (
    '<pre><code>install LICENSE "$pkgdir"</code></pre>'
)
assert pre_as_code("<pre>$ git fetch<br/>$ git switch <i>name</i></pre>") == (
    "<pre><code>$ git fetch\n$ git switch name</code></pre>"
)
```

## Escape wiki markup as entities in text placed in `<code>` for pandoc's MediaWiki reader: it reads `[[...]]` there as a link

**Applies:** general · **Seen on:** pandoc-bin 3.14 · **Caught by:** a test that renders a code span holding `[[ -f x ]]` and asserts the `<code>` text · **Recorded cases:** 1

pandoc's MediaWiki reader does not treat `<code>` as literal: `[[ -f x ]]`
inside it becomes a wiki link to a page named `-f x`, and `''x''` or a `|` in
a table cell are read as markup too. `<pre>` is literal. A tool that rewrites
wikitext into HTML for pandoc (ArchWiki's `{{ic|...}}` templates, which pandoc
drops) must HTML-escape the code text and then write `[ ] { } ' |` as numeric
entities; pandoc decodes them back to plain text. Text placed in `<pre>` goes in
as is: there, escaping would show the entities. So a literal `</pre>` in the text
cannot be escaped: it ends the block, and what follows is markup, a
`<b onclick=...>` or a `javascript:` link too. Refuse such a text.

```sh
printf '%s\n' 'Run <code>[[ -f x ]]</code> now.' | pandoc --from=mediawiki --to=html
printf '%s\n' 'Run <code>&#91;&#91; -f x &#93;&#93;</code> now.' | pandoc --from=mediawiki --to=html
```

```python
import html
import re

CODE_ESCAPES = str.maketrans({"[": "&#91;", "]": "&#93;", "{": "&#123;", "}": "&#125;",
                              "'": "&#39;", "|": "&#124;"})


def code(text: str) -> str:
    """Text for pandoc's MediaWiki reader, shown as typed inside <code>."""
    return "<code>" + html.escape(text, quote=False).translate(CODE_ESCAPES) + "</code>"


def pre(text: str) -> str:
    """Text for the same reader as a block, as typed."""
    if re.search(r"</pre\b", text, re.IGNORECASE):  # </PRE>, </pre > and </pre/> end it too
        raise ValueError("the text holds a </pre>, which would end the block")
    return f"<pre>{text}</pre>"


assert code("[[ -f x ]] && a|b") == (
    "<code>&#91;&#91; -f x &#93;&#93; &amp;&amp; a&#124;b</code>")
assert pre("[[ -f x ]] <b>") == "<pre>[[ -f x ]] <b></pre>"
for end in ("</pre>", "</PRE>", "</pre >", "</pre/>"):
    try:
        pre(f'a{end}<b onclick="x">b</b>')
    except ValueError:
        continue
    raise AssertionError(end)
```

## A pandoc PDF of text with Unicode in code needs lualatex, a font fallback and fvextra: pdflatex's listings stops on UTF-8, lualatex's `\lstinline` on any non-ASCII character

**Applies:** general · **Seen on:** pandoc-bin 3.14, texlive 2026.1 (texlive-luatex, texlive-latexextra) · **Caught by:** one PDF build of every real input before shipping, and a test that a glyph no font has stops the run · **Recorded cases:** 1

A PDF of real pages fails on characters a small test never holds. Under
pdflatex, the `listings` package (pandoc's `--syntax-highlighting=idiomatic`,
used so that long code lines wrap) stops on UTF-8 inside a code block ("Invalid
UTF-8 byte sequence"), and the T1 fonts have no box drawing (`tree` output).
Under lualatex, `\lstinline` stops on any non-ASCII character ("Undefined
control sequence", from a `…`). What works: lualatex, `--syntax-highlighting=none`
with fvextra's `Verbatim` standing in for `verbatim` (it wraps long lines), Latin
Modern with DejaVu as the luaotfload fallback (pandoc's `mainfontfallback`,
`monofontfallback`), and pandoc's `[WARNING] Missing character` read as an
error, so a glyph no font has stops the run instead of leaving a gap.

lualatex without `texlive-luatex` installed fails on every page with "Font
\TU/lmr/m/n/10=[lmroman10-regular] ... not loadable: metric data not found or
bad", which points at the font package. The log says what is missing: "module
'luaotfload-main' not found". Check `kpsewhich luaotfload-main.lua` before the
run, and name the package.

pandoc's markdown hands TeX in the page to the engine: `\directlua{...}`, a
`{=latex}` span and what stands in `$...$` all ran Lua in the build, which can
write files. For a page someone else wrote, read it with
`--from=markdown-raw_tex-raw_attribute-tex_math_dollars-yaml_metadata_block`;
`-raw_tex` alone leaves the next two. Math is then plain text. The last one is for
a block of YAML in the page, which sets the template's variables: the class, its
options, `header-includes`. A picture is still read from any path the page names.

```sh
# BAD: stops on the ellipsis in inline code
pandoc in.md -o out.pdf --pdf-engine=lualatex --syntax-highlighting=idiomatic
```

The repro builds without a warning: the inline `…` is in Latin Modern, the box
drawing comes from DejaVu Sans Mono, and the long line wraps. The TeX in the last
line and the YAML in the first three are printed; without the `--from` the one ends
the engine, the other asks for a class that does not exist, and there is no PDF.

```sh
d=$(mktemp -d) && cd "$d" || exit 1
printf '%s\n' '---' 'documentclass: nosuchclass' '---' '' \
  'Inline `usr/src/debug/…` and a tree:' '' '    ├── keys' '    └── PKGBUILD' '' \
  '\directlua{os.exit(3)} `\directlua{os.exit(3)}`{=latex} $\directlua{os.exit(3)}$' > in.md
printf '%s\n' '\usepackage{fvextra}' \
  '\RecustomVerbatimEnvironment{verbatim}{Verbatim}{breaklines,breakanywhere,frame=single}' > h.tex
pandoc in.md -o out.pdf \
  --from=markdown-raw_tex-raw_attribute-tex_math_dollars-yaml_metadata_block \
  --pdf-engine=lualatex --syntax-highlighting=none -H h.tex \
  -V mainfont='Latin Modern Roman' -V monofont='Latin Modern Mono' \
  -V 'mainfontfallback=DejaVu Serif:mode=node;' -V 'monofontfallback=DejaVu Sans Mono:mode=node;'
```

## Before pandoc reads MediaWiki HTML, put a `<th>`-only first row in `<thead>` and join whitespace-separated lists: pandoc writes an empty table header and `<!-- -->` lines

**Applies:** general · **Seen on:** pandoc-bin 3.14, arch-wiki-docs 20261101-1 · **Caught by:** the first program that read the converted pages; now one check per shape on an installed page · **Recorded cases:** 1

MediaWiki writes a table's header row inside `<tbody>` and emits no `<thead>`.
pandoc's HTML reader takes that row as data, and because a GFM table needs a
header, it writes an empty `|  |  |` header above it. Wikitext with blank lines
between list items gives one `<ul>` (or `<ol>`, `<dl>`) per item. pandoc keeps
adjacent lists apart with an empty `<!-- -->` line, and an `<ol>` split this way
numbers every step "1.". Before calling pandoc:
- move a first row made only of `<th>` cells into a new `<thead>` (a row that
  mixes `<th>` and `<td>` is a row header with its data, so it stays);
- join a list to the one of the same kind before it when only whitespace lies
  between them, after unwrapping the layout `<div>`s, which can make two lists
  adjacent.

Do not strip `<!-- -->` from the output instead. pandoc also writes it between a
list and an indented code block, where it is needed: without it, the code would
belong to the last list item. A same-page link (`<a href="#Foo">#Foo</a>`) that
is unwrapped to its text comes out as `\#Foo`. Write it as `§ Foo`, choosing by
`href` and not by the text: a link to another page labelled `#archlinux` names a
channel.

```sh
printf '%s' '<table><tbody><tr><th>A</th></tr><tr><td>1</td></tr></tbody></table>' | pandoc --from=html --to=gfm
printf '%s' '<table><thead><tr><th>A</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>' | pandoc --from=html --to=gfm
printf '%s' '<ul><li>one</li></ul> <ul><li>two</li></ul>' | pandoc --from=html --to=gfm
```

```python
from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString, PageElement


def shape_for_pandoc(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        first = table.find("tr")
        if table.find("thead") is not None or not isinstance(first, Tag):
            continue
        cells = first.find_all(["th", "td"], recursive=False)
        if cells and all(cell.name == "th" for cell in cells):
            head = soup.new_tag("thead")
            first.wrap(head)
            if isinstance(head.parent, Tag) and head.parent.name == "tbody":
                head.parent.insert_before(head.extract())
    for lst in soup.find_all(["ul", "ol", "dl"]):
        if not isinstance(lst, Tag) or lst.parent is None:
            continue  # already moved into the list before it
        gap: list[PageElement] = []
        prev = lst.previous_sibling
        while isinstance(prev, NavigableString) and not prev.strip():
            gap.append(prev)
            prev = prev.previous_sibling
        if isinstance(prev, Tag) and prev.name == lst.name:
            for space in gap:
                space.extract()
            prev.extend(list(lst.contents))
            lst.extract()
    return str(soup)


assert shape_for_pandoc(
    "<table><tbody><tr><th>A</th></tr><tr><td>1</td></tr></tbody></table>"
) == "<table><thead><tr><th>A</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>"
assert shape_for_pandoc("<ul><li>one</li></ul> <ul><li>two</li></ul> <ul><li>three</li></ul>") == (
    "<ul><li>one</li><li>two</li><li>three</li></ul>"
)
```
