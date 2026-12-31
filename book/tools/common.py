"""Shared helpers for the Kubernetes Codex build: paths, book spec, code highlighting."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spec"
SHELL = ROOT / "shell"
CHAPTERS = ROOT / "chapters"
DIST = ROOT / "dist"

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
]

FONTS_LINK = ""  # A fully offline reader uses the local font stacks.

# Global arrowhead markers. Chapters reference them as marker-end="url(#ah)" etc.
MARKERS = """<svg class="markers" width="0" height="0" style="position:absolute;width:0;height:0;overflow:hidden" aria-hidden="true" focusable="false"><defs>
<marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="ah" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="ah-acc" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path class="ah acc" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="ah-bad" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path class="ah bad" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="ah-sig" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path class="ah sig" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="ah-brass" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path class="ah brass" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="ah-plum" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path class="ah plum" d="M0,0 L10,5 L0,10 z"/></marker>
</defs></svg>"""


EDGE_CANDIDATES += [
    Path("/usr/bin/google-chrome"), Path("/usr/bin/google-chrome-stable"), Path("/usr/bin/chromium"),
    Path("/usr/bin/chromium-browser"), Path("/usr/bin/microsoft-edge"), Path("/snap/bin/chromium"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
]


def edge_path() -> Path:
    """Chromium-based browser used for figure screenshots and the PDF. Override with CODEX_BROWSER."""
    import os
    env = os.environ.get("CODEX_BROWSER")
    if env:
        return Path(env)
    for p in EDGE_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("No Chrome/Edge/Chromium found; set CODEX_BROWSER to its path. Tried: " + ", ".join(map(str, EDGE_CANDIDATES)))


def load_book() -> dict:
    return json.loads((SPEC / "book.json").read_text(encoding="utf-8"))


def iter_chapters(book: dict | None = None):
    book = book or load_book()
    for part in book["parts"]:
        for ch in part["chapters"]:
            yield part, ch


def chapter_dir(ch: dict) -> Path:
    return CHAPTERS / f"{ch['num']}-{ch['slug']}"


def find_chapter(num: str) -> tuple[dict, dict]:
    num = num.upper().zfill(2) if num.isdigit() else num.upper()
    for part, ch in iter_chapters():
        if ch["num"] == num:
            return part, ch
    raise KeyError(f"No chapter numbered {num!r} in spec/book.json")


def chapter_parts(d: Path) -> list[Path]:
    return sorted(p for p in d.glob("part-*.html") if p.is_file())


def read_chapter_html(d: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in chapter_parts(d))


def css_text() -> str:
    return (SHELL / "book.css").read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# Syntax highlighting (build-time, no dependencies)
# --------------------------------------------------------------------------
E = html.escape


def _span(cls: str, text: str) -> str:
    return f'<span class="{cls}">{E(text, quote=False)}</span>' if text else ""


def _split_comment(line: str, marker: str = "#") -> tuple[str, str]:
    """Split a line at the first comment marker that is not inside quotes."""
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif line.startswith(marker, i) and (i == 0 or line[i - 1] in " \t"):
            return line[:i], line[i:]
    return line, ""


_NUM = re.compile(r"^-?(\d+(\.\d+)?([eE][-+]?\d+)?|0x[0-9a-fA-F]+)(m|Mi|Gi|Ki|Ti|M|G|K|k|s|ms|h|%)?$")
_BOOL = {"true", "false", "null", "~", "yes", "no", "True", "False", "on", "off"}


def _yaml_value(v: str) -> str:
    stripped = v.strip()
    lead = v[: len(v) - len(v.lstrip())]
    trail = v[len(v.rstrip()):]
    if not stripped:
        return E(v, quote=False)
    if stripped[0] in "\"'":
        cls = "tk-s"
    elif stripped in ("|", ">", "|-", ">-", "|+", ">+", "{}", "[]"):
        cls = "tk-p"
    elif _NUM.match(stripped) or stripped in _BOOL:
        cls = "tk-n"
    elif stripped.startswith(("&", "*", "!!")) or "{{" in stripped:
        cls = "tk-kw"
    else:
        cls = ""
    body = _span(cls, stripped) if cls else E(stripped, quote=False)
    return E(lead, quote=False) + body + E(trail, quote=False)


_YAML_KEY = re.compile(r"""^(\s*)((?:-\s+)*)((?:"[^"]*"|'[^']*'|[^\s:#'"{}\[\],][^:#]*?))(:)(\s+|$)(.*)$""")


def hl_yaml(text: str) -> str:
    out = []
    for line in text.split("\n"):
        code, comment = _split_comment(line)
        if code.strip() in ("---", "..."):
            out.append(_span("tk-p", code) + _span("tk-c", comment))
            continue
        m = _YAML_KEY.match(code)
        if m:
            indent, dashes, key, colon, sp, rest = m.groups()
            seg = E(indent, quote=False) + _span("tk-p", dashes) + _span("tk-k", key) + _span("tk-p", colon) + E(sp, quote=False) + _yaml_value(rest)
        else:
            m2 = re.match(r"^(\s*)((?:-\s+)+|-$)(.*)$", code)
            if m2:
                seg = E(m2.group(1), quote=False) + _span("tk-p", m2.group(2)) + _yaml_value(m2.group(3))
            else:
                seg = _yaml_value(code) if code.strip() else E(code, quote=False)
        out.append(seg + _span("tk-c", comment))
    return "\n".join(out)


_SH_TOKEN = re.compile(
    r"""(?P<str>"(?:\\.|[^"\\])*"|'[^']*')"""
    r"""|(?P<var>\$\{[^}]*\}|\$[A-Za-z_][A-Za-z0-9_]*|\$\(|\$[0-9?#@*!$])"""
    r"""|(?P<op>\|\||&&|\||;|>>|2>&1|>|<)"""
    r"""|(?P<flag>(?<![\w/.-])--?[A-Za-z][\w.-]*=?)"""
    r"""|(?P<ws>\s+)"""
    r"""|(?P<word>[^\s"'|;&<>$]+|.)"""
)


def hl_shell_cmd(cmd: str, first_is_cmd: bool = True) -> str:
    code, comment = _split_comment(cmd)
    out = []
    expect_cmd = first_is_cmd
    for m in _SH_TOKEN.finditer(code):
        kind = m.lastgroup
        tok = m.group()
        if kind == "ws":
            out.append(E(tok, quote=False))
            continue
        if kind == "str":
            out.append(_span("tk-s", tok))
        elif kind == "var":
            out.append(_span("tk-v", tok))
        elif kind == "op":
            out.append(_span("tk-p", tok))
            expect_cmd = tok in ("|", "||", "&&", ";")
            continue
        elif kind == "flag":
            out.append(_span("tk-f", tok))
        else:
            if expect_cmd and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
                out.append(_span("tk-v", tok))
                continue
            out.append(_span("tk-cmd", tok) if expect_cmd and tok not in ("\\",) else E(tok, quote=False))
        expect_cmd = False
    return "".join(out) + _span("tk-c", comment)


def hl_term(text: str) -> str:
    """Terminal transcript: lines starting with '$ ' are commands, the rest is output."""
    out = []
    continuing = False
    for line in text.split("\n"):
        if line.startswith("$ ") or line == "$":
            body = line[2:]
            out.append(_span("tk-pr", "$ ") + hl_shell_cmd(body))
            continuing = body.rstrip().endswith("\\")
        elif continuing:
            out.append(hl_shell_cmd(line, first_is_cmd=False))
            continuing = line.rstrip().endswith("\\")
        elif line.lstrip().startswith("#") and not line.startswith("#!"):
            out.append(_span("tk-c", line))
        else:
            low = line.lower()
            cls = "tk-o"
            if re.search(r"\b(error|failed|crashloopbackoff|oomkilled|imagepullbackoff|errimagepull|forbidden|evicted|notready|backoff|unhealthy|refused|timeout|timed out|denied)\b", low):
                cls = "tk-err"
            out.append(_span(cls, line))
    return "\n".join(out)


def hl_bash(text: str) -> str:
    out = []
    continuing = False
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            out.append(_span("tk-c", line))
            continuing = False
            continue
        out.append(hl_shell_cmd(line, first_is_cmd=not continuing))
        continuing = line.rstrip().endswith("\\")
    return "\n".join(out)


_KEYWORDS = {
    "go": "break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var nil true false err error string int int32 int64 bool byte",
    "python": "and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield self",
    "json": "true false null",
    "promql": "sum avg min max count rate irate increase histogram_quantile by without on ignoring group_left group_right topk bottomk absent label_replace clamp_min clamp_max avg_over_time max_over_time sum_over_time offset and or unless quantile_over_time predict_linear delta deriv count_over_time changes resets",
    "dockerfile": "FROM RUN COPY ADD WORKDIR ENV ARG USER EXPOSE ENTRYPOINT CMD LABEL VOLUME HEALTHCHECK SHELL AS ONBUILD STOPSIGNAL",
    "hcl": "resource data variable output module provider locals terraform true false null for in if",
    "rego": "package import default not some every in if contains else with as input data true false",
    "cel": "has all exists exists_one map filter size matches startsWith endsWith contains true false null in self object oldSelf",
    "ini": "true false",
    "toml": "true false",
    "sql": "SELECT FROM WHERE INSERT INTO VALUES UPDATE SET DELETE CREATE TABLE INDEX JOIN ON AND OR NOT NULL AS ORDER BY GROUP LIMIT",
}
_COMMENT = {"go": "//", "python": "#", "promql": "#", "dockerfile": "#", "hcl": "#", "rego": "#", "cel": "//", "ini": ";", "toml": "#", "sql": "--", "json": None}
_GEN_TOKEN = re.compile(
    r"""(?P<str>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`)"""
    r"""|(?P<num>\b\d+(\.\d+)?([eE][-+]?\d+)?[a-zA-Z%]*\b)"""
    r"""|(?P<ident>[A-Za-z_][A-Za-z0-9_.]*)"""
    r"""|(?P<ws>\s+)"""
    r"""|(?P<other>.)""",
    re.S,
)


def hl_generic(text: str, lang: str) -> str:
    kws = set(_KEYWORDS.get(lang, "").split())
    cm = _COMMENT.get(lang, "#")
    out = []
    for line in text.split("\n"):
        code, comment = (_split_comment(line, cm) if cm else (line, ""))
        if lang == "json":
            code_html = []
            for m in _GEN_TOKEN.finditer(code):
                tok, kind = m.group(), m.lastgroup
                if kind == "str":
                    after = code[m.end():].lstrip()
                    code_html.append(_span("tk-k" if after.startswith(":") else "tk-s", tok))
                elif kind == "num" or tok in kws:
                    code_html.append(_span("tk-n", tok))
                elif kind == "other" and tok in "{}[],:":
                    code_html.append(_span("tk-p", tok))
                else:
                    code_html.append(E(tok, quote=False))
            out.append("".join(code_html))
            continue
        parts = []
        for m in _GEN_TOKEN.finditer(code):
            tok, kind = m.group(), m.lastgroup
            if kind == "str":
                parts.append(_span("tk-s", tok))
            elif kind == "num":
                parts.append(_span("tk-n", tok))
            elif kind == "ident":
                if tok in kws or (lang == "dockerfile" and tok.upper() in kws and tok.isupper()):
                    parts.append(_span("tk-kw", tok))
                elif code[m.end():m.end() + 1] == "(":
                    parts.append(_span("tk-fn", tok))
                else:
                    parts.append(E(tok, quote=False))
            else:
                parts.append(E(tok, quote=False))
        out.append("".join(parts) + _span("tk-c", comment))
    return "\n".join(out)


LANG_LABEL = {
    "yaml": "YAML", "helm": "Helm template", "bash": "Shell", "sh": "Shell", "term": "Terminal", "json": "JSON",
    "go": "Go", "python": "Python", "promql": "PromQL", "dockerfile": "Dockerfile", "hcl": "HCL",
    "rego": "Rego", "cel": "CEL", "text": "Text", "ini": "Config", "toml": "TOML", "sql": "SQL",
    "corefile": "Corefile", "diff": "Diff", "log": "Log",
}


def highlight(lang: str, text: str) -> str:
    lang = (lang or "text").lower()
    if lang in ("yaml", "helm"):
        return hl_yaml(text)
    if lang in ("bash", "sh", "shell", "zsh", "powershell"):
        return hl_bash(text)
    if lang == "term":
        return hl_term(text)
    if lang == "diff":
        out = []
        for line in text.split("\n"):
            cls = "tk-ok" if line.startswith("+") else "tk-err" if line.startswith("-") else "tk-c" if line.startswith("@@") else ""
            out.append(_span(cls, line) if cls else E(line, quote=False))
        return "\n".join(out)
    if lang == "corefile":
        return hl_generic(text, "hcl")
    if lang in _KEYWORDS:
        return hl_generic(text, lang)
    return E(text, quote=False)


_HL_RANGE = re.compile(r"^\s*\d+(\s*-\s*\d+)?(\s*,\s*\d+(\s*-\s*\d+)?)*\s*$")


def parse_hl(spec: str | None) -> set[int]:
    lines: set[int] = set()
    if not spec or not _HL_RANGE.match(spec):
        return lines
    for chunk in spec.split(","):
        if "-" in chunk:
            a, b = chunk.split("-")
            lines.update(range(int(a), int(b) + 1))
        else:
            lines.add(int(chunk))
    return lines


PRE_RE = re.compile(r'<pre class="(code|term)"([^>]*)>\s*<code>(.*?)</code>\s*</pre>', re.S)
ATTR_RE = re.compile(r'([a-zA-Z-]+)="([^"]*)"')


def render_code_blocks(fragment: str) -> str:
    """Turn authored <pre class="code|term"> blocks into highlighted, labelled code blocks."""

    def repl(m: re.Match) -> str:
        kind, attrs_raw, body = m.group(1), m.group(2), m.group(3)
        attrs = dict(ATTR_RE.findall(attrs_raw))
        lang = "term" if kind == "term" else attrs.get("data-lang", "text")
        raw = html.unescape(body)
        raw = raw.strip("\n")
        hi = highlight(lang, raw)
        hl = parse_hl(attrs.get("data-hl"))
        if hl:
            hi = "\n".join(f'<span class="hl-line">{ln}</span>' if i + 1 in hl else ln for i, ln in enumerate(hi.split("\n")))
        label = LANG_LABEL.get(lang, lang.upper())
        title = attrs.get("data-title", "")
        left = f'<span class="lang">{E(label)}</span>' + (f'<span class="ttl">{E(title)}</span>' if title else "")
        return (
            f'<div class="codeblock" data-lang="{E(lang)}"><div class="code-bar"><span class="left">{left}</span>'
            f'<button class="copy" type="button">Copy</button></div>'
            f'<pre class="{kind}"><code>{hi}</code></pre></div>'
        )

    return PRE_RE.sub(repl, fragment)
