"""Assemble the Kubernetes Codex.

Usage:  python tools/build.py            build dist/ (web, artifact, print)
        python tools/build.py --chapter 07   build a single-chapter preview at dist/preview-07.html

Outputs:
  dist/kubernetes-codex.html   standalone web edition
  dist/codex-artifact.html     same page without <html>/<head>/<body> (for publishing)
  dist/kubernetes-codex.print.html  light theme, answers open, for PDF
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    ROOT, DIST, FONTS_LINK, MARKERS, SHELL, chapter_dir, chapter_parts, css_text, iter_chapters, load_book, render_code_blocks,
)

E = html.escape
LEVELS = ["Foundation", "Core", "Advanced", "Expert"]

BRAND_SVG = """<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="none" stroke="var(--harbor)" stroke-width="2"/>
<circle cx="20" cy="20" r="11" fill="none" stroke="var(--harbor)" stroke-width="1" stroke-dasharray="2 3"/>
<path d="M20 3 V9 M20 31 V37 M3 20 H9 M31 20 H37" stroke="var(--harbor)" stroke-width="2"/>
<circle cx="20" cy="9" r="3" fill="var(--harbor)"/><circle cx="29.5" cy="25.5" r="3" fill="var(--harbor)"/><circle cx="10.5" cy="25.5" r="3" fill="var(--brass)"/></svg>"""


def cover_art() -> str:
    """A pilot's bearing card: rings, degree ticks and pods in orbit (one evicted, drawn hollow)."""
    import math
    cx = cy = 340
    parts = [f'<svg class="cover-art" viewBox="-36 -36 752 752" aria-hidden="true">']
    for r in (300, 236, 172, 108):
        parts.append(f'<circle class="ring" cx="{cx}" cy="{cy}" r="{r}" stroke-width="{1.2 if r != 300 else 1.6}"/>')
    for deg in range(0, 360, 5):
        a = math.radians(deg - 90)
        r1, r2 = (300, 314) if deg % 30 else (296, 326)
        parts.append(f'<line class="tick" x1="{cx + r1 * math.cos(a):.1f}" y1="{cy + r1 * math.sin(a):.1f}" x2="{cx + r2 * math.cos(a):.1f}" y2="{cy + r2 * math.sin(a):.1f}" stroke-width="{1.6 if deg % 30 == 0 else 1}"/>')
        if deg % 30 == 0:
            parts.append(f'<text class="deg" x="{cx + 340 * math.cos(a):.1f}" y="{cy + 340 * math.sin(a) + 4:.1f}" text-anchor="middle">{deg:03d}</text>')
    pods = [(236, 20, ""), (236, 95, "alt"), (236, 170, ""), (236, 245, ""), (236, 300, "off"),
            (172, 60, ""), (172, 140, "alt"), (172, 220, ""), (172, 330, ""), (108, 0, ""), (108, 120, ""), (108, 240, "alt")]
    for r, deg, cls in pods:
        a = math.radians(deg - 90)
        parts.append(f'<circle class="pod {cls}" cx="{cx + r * math.cos(a):.1f}" cy="{cy + r * math.sin(a):.1f}" r="{9 if r == 236 else 7}"/>')
    parts.append(f'<circle class="pod" cx="{cx}" cy="{cy}" r="14"/>')
    parts.append("</svg>")
    return "".join(parts)


def level_dots(level: str) -> str:
    n = LEVELS.index(level) + 1 if level in LEVELS else 1
    return '<span class="lvl-dots" title="' + E(level) + '">' + "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(4)) + "</span>"


def ch_label(num: str) -> str:
    return str(int(num)) if num.isdigit() else num


def process_chapter(part: dict, ch: dict, registry: dict) -> dict:
    d = chapter_dir(ch)
    num = ch["num"]
    lab = ch_label(num)
    parts = chapter_parts(d) if d.exists() else []
    meta = {}
    if (d / "meta.json").exists():
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    body = "\n".join(p.read_text(encoding="utf-8") for p in parts)
    missing = not body.strip()
    if missing:
        body = '<p><em>This chapter is being written.</em></p>'
    sections = []
    counter = {"h2": 0, "fig": 0}

    def h2_repl(m):
        counter["h2"] += 1
        attrs, inner = m.group(1), m.group(2)
        idm = re.search(r'id="([^"]+)"', attrs)
        sid = idm.group(1) if idm else f"c{num.lower()}-s{counter['h2']}"
        sn = f"{lab}.{counter['h2']}"
        title_txt = re.sub(r"<[^>]+>", "", inner).strip()
        sections.append((sid, sn, title_txt))
        registry[sid] = f"Section {sn}"
        return f'<h2{attrs}><span class="sn">{sn}</span>{inner}</h2>'

    body = re.sub(r"<h2([^>]*)>(.*?)</h2>", h2_repl, body, flags=re.S)

    def fig_repl(m):
        counter["fig"] += 1
        block = m.group(0)
        idm = re.search(r'id="([^"]+)"', block)
        fn = f"Figure {lab}.{counter['fig']}"
        if idm:
            registry[idm.group(1)] = fn
        return block.replace("<figcaption>", f'<figcaption><span class="fn">{fn}</span>', 1)

    body = re.sub(r'<figure class="fig".*?</figure>', fig_repl, body, flags=re.S)
    for m in re.finditer(r'<(h3|div|aside|table)[^>]*\bid="([^"]+)"', body):
        registry.setdefault(m.group(2), "this section" if m.group(1) == "h3" else "")
    body = render_code_blocks(body)
    title = ch["title"]
    lede = meta.get("lede", "")
    learn = meta.get("learn", [])
    stats = f"{len(sections)} section" + ("s" if len(sections) != 1 else "")
    if counter["fig"]:
        stats += f" · {counter['fig']} figure" + ("s" if counter["fig"] != 1 else "")
    head = [f'<header class="ch-head flow">',
            f'<p class="ch-num"><b>{E(lab)}</b>{"Appendix" if not num.isdigit() else "Chapter"} · Part {E(part["num"])} · {E(part["title"])}</p>',
            f'<h1>{E(title)}</h1>']
    if lede:
        head.append(f'<p class="ch-lede">{lede}</p>')
    head.append(f'<div class="ch-meta"><span class="chip lvl-{E(ch["level"])}">{level_dots(ch["level"])} {E(ch["level"])}</span>'
                + (f'<span class="chip">{stats}</span>' if not missing else '<span class="chip">In preparation</span>')
                + "</div>")
    if learn:
        head.append('<div class="ch-learn"><p>In this chapter you will</p><ul>' + "".join(f"<li>{x}</li>" for x in learn) + "</ul></div>")
    head.append("</header>")
    cid = f"ch-{num.lower()}"
    registry[cid] = f"{'Appendix' if not num.isdigit() else 'Chapter'} {lab}"
    html_out = f'<article class="chapter" id="{cid}" data-title="{E(title)}">' + "".join(head) + f'<div class="flow ch-body">{body}</div></article>'
    return {"id": cid, "num": num, "lab": lab, "title": title, "level": ch["level"], "sections": sections, "html": html_out, "missing": missing, "figs": counter["fig"]}


def fill_xrefs(doc: str, registry: dict) -> tuple[str, list[str]]:
    def repl(m):
        attrs, target, inner = m.group(1), m.group(2), m.group(3)
        if inner.strip():
            return m.group(0)
        label = registry.get(target) or "this section"
        return f'<a{attrs}>{E(label)}</a>'

    doc = re.sub(r'<a([^>]*href="#([^"]+)"[^>]*)>(.*?)</a>', lambda m: repl(m) if 'class="xref"' in m.group(1) else m.group(0), doc, flags=re.S)
    ids = set(re.findall(r'\bid="([^"]+)"', doc))
    broken = sorted({t for t in re.findall(r'href="#([^"]+)"', doc) if t not in ids and t not in ("top",)})
    return doc, broken


def rail(book: dict, chapters: dict) -> str:
    out = ['<nav class="rail" id="rail" aria-label="Contents"><div class="rail-head">',
           f'<a class="rail-brand" href="#top">{BRAND_SVG}<span><b>{E(book["title"])}</b><small>{E(book["baseline"])}</small></span></a>',
           '<div class="rail-tools"><input class="rail-filter" id="rail-filter" type="search" placeholder="Filter chapters and sections" aria-label="Filter chapters and sections">'
           '<button class="btn rail-close" id="rail-close" type="button" aria-label="Close contents">Close</button></div></div><div class="rail-nav">',
           '<div class="rail-part"><ol><li class="rail-ch"><a href="#preface"><span class="n">·</span><span>How to read this book</span></a></li>'
           '<li class="rail-ch"><a href="#contents"><span class="n">·</span><span>Contents</span></a></li></ol></div>']
    for part in book["parts"]:
        out.append(f'<div class="rail-part"><p>Part {E(part["num"])} · {E(part["title"])}</p><ol>')
        for ch in part["chapters"]:
            c = chapters[ch["num"]]
            secs = "".join(f'<a href="#{s[0]}">{E(s[1])} {E(s[2])}</a>' for s in c["sections"])
            out.append(f'<li class="rail-ch" data-target="{c["id"]}"><a href="#{c["id"]}"><span class="n">{E(c["lab"])}</span><span>{E(c["title"])}</span>{level_dots(c["level"])}</a>'
                       f'<div class="rail-secs">{secs}</div></li>')
        out.append("</ol></div>")
    out.append("</div></nav>")
    return "".join(out)


def contents_page(book: dict, chapters: dict) -> str:
    out = ['<section class="toc-page flow" id="contents"><h2 class="front-t" id="contents-h">Contents</h2>']
    for part in book["parts"]:
        out.append(f'<div class="toc-part wide"><h3>Part {E(part["num"])} · {E(part["title"])}</h3><ol>')
        for ch in part["chapters"]:
            c = chapters[ch["num"]]
            out.append(f'<li><a href="#{c["id"]}"><span class="n">{E(c["lab"])}</span><span>{E(c["title"])}</span><span class="lv">{E(c["level"])}</span></a></li>')
        out.append("</ol></div>")
    out.append("</section>")
    return "".join(out)


def part_opener(part: dict, chapters: dict) -> str:
    pid = "part-" + re.sub(r"[^a-z0-9]", "", part["num"].lower())
    items = "".join(f'<li><a href="#{chapters[c["num"]]["id"]}"><span>{E(chapters[c["num"]]["lab"])}</span>{E(c["title"])}</a></li>' for c in part["chapters"])
    label = "Part " + part["num"] if part["num"] != "App." else "Back matter"
    return (f'<section class="part-open flow" id="{pid}"><p class="pn">{E(label)}</p><h2>{E(part["title"])}</h2>'
            f'<p class="blurb">{E(part["blurb"])}</p><ol>{items}</ol></section>')


def cover(book: dict) -> str:
    return (f'<section class="cover" id="top">{cover_art()}<div class="cover-inner">'
            f'<p class="cover-kicker">A complete field guide for DevOps, platform and SRE engineers</p>'
            f'<h1>The <em>Kubernetes</em> Codex</h1>'
            f'<p class="cover-sub">{E(book["subtitle"])}</p>'
            f'<p class="cover-greek">κυβερνήτης (kybernētēs): the helmsman, the one who steers the ship. This book teaches you to steer.</p>'
            f'<ul class="cover-meta"><li><b>{E(book["edition"])}</b></li><li>Written against <b>{E(book["baseline"])}</b></li>'
            f'<li><b>34</b> chapters · <b>10</b> parts · 2 appendices</li></ul></div></section>')


def build(single: str | None = None):
    book = load_book()
    registry: dict = {}
    chapters = {}
    for part, ch in iter_chapters(book):
        if single and ch["num"] != single:
            chapters[ch["num"]] = {"id": f"ch-{ch['num'].lower()}", "num": ch["num"], "lab": ch_label(ch["num"]), "title": ch["title"], "level": ch["level"], "sections": [], "html": "", "missing": True, "figs": 0}
            continue
        chapters[ch["num"]] = process_chapter(part, ch, registry)
    css = css_text()
    js = (SHELL / "book.js").read_text(encoding="utf-8")
    front = (SHELL / "front.html").read_text(encoding="utf-8") if (SHELL / "front.html").exists() else ""
    front = render_code_blocks(front)
    main_parts = [cover(book), front, contents_page(book, chapters)] if not single else []
    for part in book["parts"]:
        if not single:
            main_parts.append(part_opener(part, chapters))
        for ch in part["chapters"]:
            if not single or ch["num"] == single:
                main_parts.append(chapters[ch["num"]]["html"])
    main_parts.append(f'<footer class="colophon flow"><p>{E(book["title"])} · {E(book["edition"])} · Offline reading edition. '
                      f'The diagrams use scalable vector graphics.</p></footer>')
    body_main = "".join(main_parts)
    body_main, broken = fill_xrefs(body_main, registry)
    shell_top = ('<div class="progress" id="progress"></div>'
                 f'<header class="topbar"><button class="btn" id="menu" type="button" aria-controls="rail" aria-expanded="false">Contents</button>'
                 f'<a class="brand-mini" href="#top">{E(book["title"])}</a><button class="btn theme-btn" type="button" data-theme-toggle>Theme</button></header>')
    rail_html = rail(book, chapters).replace('<div class="rail-tools">', '<div class="rail-tools"><button class="btn theme-btn" type="button" data-theme-toggle aria-label="Switch theme">Theme</button>', 1)
    page_inner = f'{MARKERS}{shell_top}{rail_html}<main class="book" id="main">{body_main}</main>'
    title = f'<title>{E(book["title"])}</title>'
    meta_desc = '<meta name="description" content="A complete, plain-language Kubernetes book from first principles to expert operations: architecture, workloads, networking, storage, security, scaling, observability, performance and troubleshooting.">'
    DIST.mkdir(exist_ok=True)
    (ROOT / "_tmp").mkdir(exist_ok=True)
    if single:
        out = DIST / f"preview-{single}.html"
        out.write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">{title}{FONTS_LINK}<style>{css}</style></head><body>{page_inner}<script>{js}</script></body></html>', encoding="utf-8")
        print(out)
        return broken
    full = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'{title}{meta_desc}{FONTS_LINK}<style>{css}</style></head><body>{page_inner}<script>{js}</script></body></html>')
    (DIST / "kubernetes-codex.html").write_text(full, encoding="utf-8")
    artifact = f'{title}{FONTS_LINK}<style>{css}</style>{page_inner}<script>{js}</script>'
    (DIST / "codex-artifact.html").write_text(artifact, encoding="utf-8")
    print_body = body_main.replace("<details>", "<details open>")
    print_doc = (f'<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8">{title}{FONTS_LINK}<style>{css}</style></head>'
                 f'<body class="print">{MARKERS}<main class="book">{print_body}</main></body></html>')
    (DIST / "kubernetes-codex.print.html").write_text(print_doc, encoding="utf-8")
    written = sum(1 for c in chapters.values() if not c["missing"])
    figs = sum(c["figs"] for c in chapters.values())
    print(f"built {written}/{len(chapters)} chapters, {figs} figures; web {len(full) / 1e6:.2f} MB")
    if broken:
        print(f"BROKEN internal links ({len(broken)}): " + ", ".join(broken[:80]))
    if broken or written != len(chapters):
        raise ValueError("The book has missing chapters or unresolved links")
    return broken


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter")
    a = ap.parse_args()
    build(a.chapter.upper().zfill(2) if a.chapter and a.chapter.isdigit() else (a.chapter.upper() if a.chapter else None))
