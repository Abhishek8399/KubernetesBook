"""Build the web edition and the PDF, then publish them next to the book sources.

Usage: python tools/release.py [--out DIR] [--no-pdf]

DIR defaults to the folder that contains this book (the repository root). It receives:
  DIR/The-Kubernetes-Codex.epub  reflowable ebook
  DIR/docs/index.html            web edition (GitHub Pages: serve from /docs)
  DIR/The-Kubernetes-Codex.pdf   A4 PDF with bookmarks
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DIST, ROOT  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent))
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    subprocess.run([py, str(ROOT / "tools" / "build.py")], check=True)
    subprocess.run([py, str(ROOT / "tools" / "epub.py")], check=True)
    shutil.copyfile(DIST / "The-Kubernetes-Codex.epub", out / "The-Kubernetes-Codex.epub")
    if not a.no_pdf:
        subprocess.run([py, str(ROOT / "tools" / "pdf.py")], check=True)
    (out / "docs").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DIST / "kubernetes-codex.html", out / "docs" / "index.html")
    (out / "docs" / ".nojekyll").write_text("", encoding="utf-8")
    pdf = DIST / "The-Kubernetes-Codex.pdf"
    if pdf.exists() and not a.no_pdf:
        shutil.copyfile(pdf, out / "The-Kubernetes-Codex.pdf")
    print(f"published to {out}")


if __name__ == "__main__":
    main()
