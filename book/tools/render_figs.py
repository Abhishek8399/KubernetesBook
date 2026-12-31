"""Render a chapter's figures to PNG so you can look at them.

Usage:  python tools/render_figs.py 07                 all figures, light theme
        python tools/render_figs.py 07 --dark          all figures, dark theme
        python tools/render_figs.py 07 --both          light and dark
        python tools/render_figs.py 07 --fig c07-fig-rollout [--both]

Output: chapters/<NN-slug>/_render/<figure-id>-<theme>.png  (paths are printed)
Each PNG shows the figure exactly as the book renders it at full desktop width:
frame, caption, fonts, colors. Open each PNG with the Read tool and inspect it.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FONTS_LINK, MARKERS, ROOT, chapter_dir, chapter_parts, css_text, edge_path, find_chapter  # noqa: E402

FIG_RE = re.compile(r'<figure class="fig"[^>]*\bid="([^"]+)"[^>]*>.*?</figure>', re.S)

PAGE = """<!doctype html><html lang="en" data-theme="{theme}"><head><meta charset="utf-8">
{fonts}<style>{css}
html,body{{margin:0;background:var(--paper)}} .wrap{{width:{w}px;padding:20px 24px 18px;box-sizing:border-box;display:flow-root}}
figure.fig{{margin:0}}</style></head><body>{markers}<div class="wrap">{fig}</div></body></html>"""


def render(num: str, only: str | None, themes: list[str]) -> list[Path]:
    _, ch = find_chapter(num)
    d = chapter_dir(ch)
    text = "\n".join(p.read_text(encoding="utf-8") for p in chapter_parts(d))
    figs = [(m.group(1), m.group(0)) for m in FIG_RE.finditer(text)]
    if only:
        figs = [f for f in figs if f[0] == only]
        if not figs:
            raise SystemExit(f"figure id {only!r} not found in chapter {num}")
    if not figs:
        print("no figures found")
        return []
    out_dir = d / "_render"
    out_dir.mkdir(exist_ok=True)
    css = css_text()
    page_w = 1040  # matches the 62rem wide band
    jobs = []
    for fid, block in figs:
        for theme in themes:
            html_path = out_dir / f"{fid}-{theme}.html"
            png_path = out_dir / f"{fid}-{theme}.png"
            if png_path.exists():
                png_path.unlink()
            html_path.write_text(PAGE.format(theme=theme, fonts=FONTS_LINK, css=css, w=page_w, markers=MARKERS, fig=block), encoding="utf-8")
            jobs.append({"html": str(html_path.resolve()), "png": str(png_path.resolve()), "width": page_w, "selector": ".wrap"})
    spec = {"browser": str(edge_path()), "profile": str((ROOT / "_tmp" / f"edge-{ch['num']}").resolve()), "jobs": jobs}
    spec_path = out_dir / "_jobs.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    res = subprocess.run(["node", str(ROOT / "tools" / "shoot.mjs"), str(spec_path)], capture_output=True, text=True, timeout=600)
    sys.stdout.write(res.stdout)
    if res.returncode != 0:
        sys.stderr.write(res.stderr)
    return [Path(j["png"]) for j in jobs if Path(j["png"]).exists()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("num")
    ap.add_argument("--fig")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dark", action="store_true")
    g.add_argument("--both", action="store_true")
    a = ap.parse_args()
    themes = ["light", "dark"] if a.both else ["dark"] if a.dark else ["light"]
    render(a.num, a.fig, themes)


if __name__ == "__main__":
    main()
