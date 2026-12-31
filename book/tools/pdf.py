"""Print dist/kubernetes-codex.print.html to dist/The-Kubernetes-Codex.pdf (A4, outline, page numbers).

Usage: python tools/pdf.py   (run tools/build.py first)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DIST, ROOT, edge_path  # noqa: E402


def main():
    src = DIST / "kubernetes-codex.print.html"
    if not src.exists():
        raise SystemExit("run tools/build.py first")
    out = DIST / "The-Kubernetes-Codex.pdf"
    spec = {"browser": str(edge_path()), "profile": str((ROOT / "_tmp" / "edge-pdf").resolve()),
            "jobs": [{"html": str(src.resolve()), "pdf": str(out.resolve()), "outline": True, "width": 1200}]}
    jp = ROOT / "_tmp" / "pdf-job.json"
    jp.write_text(json.dumps(spec), encoding="utf-8")
    res = subprocess.run(["node", str(ROOT / "tools" / "shoot.mjs"), str(jp)], capture_output=True, text=True, timeout=1800)
    sys.stdout.write(res.stdout)
    sys.stderr.write(res.stderr)
    res.check_returncode()
    if not out.is_file():
        raise RuntimeError("PDF was not produced")
    if out.exists():
        print(f"{out} {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
