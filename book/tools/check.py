"""Validate one chapter of the Kubernetes Codex.

Usage:  python tools/check.py 07          (chapter number from spec/book.json)
        python tools/check.py all         (every chapter that has files)

Checks: meta.json shape, HTML tag balance, id rules, figure rules, code-block
rules (incl. YAML parse), banned constructs. Prints ERRORs (must fix) and
WARNs (should fix), then a word count. Exit code 1 if any ERROR.
"""
from __future__ import annotations

import html
import json
import re
import sys
from html.parser import HTMLParser

import yaml

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import PRE_RE, ATTR_RE, chapter_dir, chapter_parts, find_chapter, iter_chapters  # noqa: E402

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SVG_SELF = {"path", "rect", "circle", "line", "polyline", "polygon", "ellipse", "use", "stop", "image"}
ALLOWED_NOTE = {"analogy", "prod", "gotcha", "debug", "lab", "deep", "cloud"}
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-⛿✀-➿\U0001F000-\U0001F2FF]")


class Balance(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int]] = []
        self.errors: list[str] = []
        self.ids: list[tuple[str, int]] = []
        self.offset_line = 0
        self.tags: list[tuple[str, dict, int]] = []

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        a = dict(attrs)
        self.tags.append((tag, a, line))
        if "id" in a:
            self.ids.append((a["id"], line))
        if tag in VOID:
            return
        self.stack.append((tag, line))

    def handle_startendtag(self, tag, attrs):
        line = self.getpos()[0]
        a = dict(attrs)
        self.tags.append((tag, a, line))
        if "id" in a:
            self.ids.append((a["id"], line))

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if tag in VOID:
            return
        if not self.stack:
            self.errors.append(f"line {line}: closing </{tag}> with nothing open")
            return
        if self.stack[-1][0] == tag:
            self.stack.pop()
            return
        # find a match deeper in the stack
        names = [t for t, _ in self.stack]
        if tag in names:
            while self.stack and self.stack[-1][0] != tag:
                t, l = self.stack.pop()
                if t not in ("p", "li", "dt", "dd", "td", "th", "tr"):
                    self.errors.append(f"line {l}: <{t}> not closed before </{tag}> on line {line}")
            if self.stack:
                self.stack.pop()
        else:
            self.errors.append(f"line {line}: stray </{tag}> (open: {names[-3:]})")


def check_part(path, num, errors, warns, all_ids, figs):
    text = path.read_text(encoding="utf-8")
    name = path.name
    p = Balance()
    p.feed(text)
    p.close()
    for e in p.errors:
        errors.append(f"{name} {e}")
    for t, l in p.stack:
        if t not in ("p", "li"):
            errors.append(f"{name} line {l}: <{t}> never closed")
    prefix = f"c{num.lower()}-"
    for i, line in p.ids:
        if not i.startswith(prefix):
            errors.append(f"{name} line {line}: id '{i}' must start with '{prefix}'")
        all_ids.append((i, name, line))
    for tag, a, line in p.tags:
        cls = a.get("class", "") or ""
        if tag in ("script", "style", "iframe", "object", "embed", "foreignobject", "link"):
            errors.append(f"{name} line {line}: <{tag}> is not allowed in chapter content")
        if tag == "h1":
            errors.append(f"{name} line {line}: no <h1> in parts — the chapter header is generated from meta.json")
        if tag in ("h2", "h3") and "id" not in a:
            errors.append(f"{name} line {line}: <{tag}> needs an id (c{num.lower()}-...)")
        if tag == "aside" and "note" in cls.split():
            kinds = [c for c in cls.split() if c != "note"]
            if not kinds or kinds[0] not in ALLOWED_NOTE:
                errors.append(f"{name} line {line}: aside.note needs one of {sorted(ALLOWED_NOTE)} (got '{cls}')")
        if "style" in a and tag not in ("svg",):
            warns.append(f"{name} line {line}: inline style on <{tag}> — prefer the component classes")
        for attr in ("fill", "stroke"):
            v = (a.get(attr) or "").strip().lower()
            if v and v not in ("none", "currentcolor", "transparent") and not v.startswith("url("):
                errors.append(f"{name} line {line}: literal {attr}=\"{a.get(attr)}\" on <{tag}> — use the d-* / t-* classes so both themes work")
        if tag == "a":
            href = a.get("href", "")
            if href.startswith("http://"):
                warns.append(f"{name} line {line}: http:// link — use https")
            if href.startswith("#") and not href.startswith(f"#c{num.lower()}-") and not re.match(r"^#(ch-[0-9a-z]+|c[0-9a-z]+-[\w-]+|part-[\w]+)$", href):
                warns.append(f"{name} line {line}: unusual internal link {href}")
            if href.startswith("http") and "target" not in a:
                pass
        if tag == "img":
            errors.append(f"{name} line {line}: <img> not allowed — draw inline SVG")
    # figures
    for fm in re.finditer(r'<figure class="fig"(.*?)</figure>', text, re.S):
        block = fm.group(0)
        line = text[: fm.start()].count("\n") + 1
        idm = re.search(r'<figure class="fig"[^>]*\bid="([^"]+)"', block)
        fid = idm.group(1) if idm else None
        if not fid:
            errors.append(f"{name} line {line}: figure needs id=\"c{num.lower()}-fig-...\"")
        if "<figcaption>" not in block:
            errors.append(f"{name} line {line}: figure {fid} needs a <figcaption>")
        if 'class="fig-frame"' not in block:
            errors.append(f"{name} line {line}: figure {fid}: wrap the <svg> in <div class=\"fig-frame\">")
        svg = re.search(r"<svg([^>]*)>", block)
        if not svg:
            errors.append(f"{name} line {line}: figure {fid} has no <svg>")
            continue
        sa = dict(ATTR_RE.findall(svg.group(1)))
        if "viewBox" not in sa:
            errors.append(f"{name} line {line}: figure {fid} svg needs viewBox")
        else:
            try:
                _, _, w, h = [float(x) for x in sa["viewBox"].split()]
                if w > 1000 or w < 400:
                    warns.append(f"{name} line {line}: figure {fid} viewBox width {w:g} — use 960 (or 640–960)")
                if h > 900:
                    warns.append(f"{name} line {line}: figure {fid} viewBox height {h:g} is very tall — split it")
            except ValueError:
                errors.append(f"{name} line {line}: figure {fid} bad viewBox")
        if sa.get("role") != "img" or "aria-label" not in sa:
            errors.append(f"{name} line {line}: figure {fid} svg needs role=\"img\" and aria-label")
        if "width" in sa or "height" in sa:
            warns.append(f"{name} line {line}: figure {fid} svg has width/height attributes — remove, viewBox sizes it")
        if re.search(r"<marker\b", block):
            warns.append(f"{name} line {line}: figure {fid} defines its own <marker> — use the global url(#ah), url(#ah-acc), ...")
        figs.append(fid)
    # code blocks
    for m in PRE_RE.finditer(text):
        kind, attrs_raw, body = m.group(1), m.group(2), m.group(3)
        line = text[: m.start()].count("\n") + 1
        attrs = dict(ATTR_RE.findall(attrs_raw))
        if re.search(r"<(?!/?(?:mark)\b)[a-zA-Z/]", body):
            errors.append(f"{name} line {line}: raw tag inside code block — escape < as &lt; and & as &amp;")
        lang = attrs.get("data-lang")
        if kind == "code" and not lang:
            errors.append(f"{name} line {line}: <pre class=\"code\"> needs data-lang")
        if kind == "code" and lang == "yaml" and "data-novalidate" not in attrs_raw:
            raw = html.unescape(body)
            try:
                list(yaml.safe_load_all(raw))
            except yaml.YAMLError as e:
                errors.append(f"{name} line {line}: YAML does not parse ({str(e).splitlines()[0]}) — fix it, or add data-novalidate if it is a deliberate fragment/template")
        if kind == "term":
            raw = html.unescape(body)
            if raw.strip() and not any(l.startswith("$ ") for l in raw.split("\n")):
                warns.append(f"{name} line {line}: terminal block has no '$ ' command line")
    # stray pre blocks that are not in the authored form
    for m in re.finditer(r"<pre(?![^>]*class=\"(code|term)\")[^>]*>", text):
        line = text[: m.start()].count("\n") + 1
        errors.append(f"{name} line {line}: <pre> must be <pre class=\"code\" data-lang=...><code> or <pre class=\"term\"><code>")
    for m in re.finditer(r'<pre class="(code|term)"[^>]*>(?!\s*<code>)', text):
        line = text[: m.start()].count("\n") + 1
        errors.append(f"{name} line {line}: <pre class=...> must be followed directly by <code>")
    if EMOJI.search(text):
        warns.append(f"{name}: contains emoji — remove them")
    return text


def words(text: str) -> int:
    t = re.sub(r"<svg.*?</svg>", " ", text, flags=re.S)
    t = re.sub(r"<pre.*?</pre>", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return len(re.findall(r"[A-Za-z][A-Za-z'’-]*", html.unescape(t)))


def check_chapter(num: str) -> tuple[list[str], list[str], int]:
    part, ch = find_chapter(num)
    d = chapter_dir(ch)
    errors: list[str] = []
    warns: list[str] = []
    if not d.exists():
        return [f"missing directory {d}"], [], 0, 0
    meta_p = d / "meta.json"
    if not meta_p.exists():
        errors.append("meta.json missing")
    else:
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            for k in ("lede", "learn"):
                if k not in meta:
                    errors.append(f"meta.json missing '{k}'")
            if not isinstance(meta.get("learn", []), list) or not (3 <= len(meta.get("learn", [])) <= 8):
                errors.append("meta.json 'learn' must be a list of 3–8 short outcomes")
        except json.JSONDecodeError as e:
            errors.append(f"meta.json invalid JSON: {e}")
    parts = chapter_parts(d)
    if not parts:
        errors.append("no part-NN.html files")
    all_ids: list = []
    figs: list = []
    total = 0
    for p in parts:
        text = check_part(p, ch["num"], errors, warns, all_ids, figs)
        total += words(text)
    seen = {}
    for i, name, line in all_ids:
        if i in seen:
            errors.append(f"duplicate id '{i}' ({seen[i]} and {name} line {line})")
        seen[i] = f"{name} line {line}"
    return errors, warns, total, len(figs)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    nums = [c["num"] for _, c in iter_chapters() if chapter_dir(c).exists()] if argv[1] == "all" else argv[1:]
    bad = 0
    for num in nums:
        errors, warns, total, nfig = check_chapter(num)
        print(f"== chapter {num}: {total} words of prose, {nfig} figures, {len(errors)} errors, {len(warns)} warnings")
        for e in errors:
            print("  ERROR", e)
        for w in warns:
            print("  WARN ", w)
        bad += bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
