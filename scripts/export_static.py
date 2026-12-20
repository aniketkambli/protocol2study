"""Export the read-only online demo: API responses as JSON files plus page images.

Reads JSON from a running API (no Claude calls), renders every protocol page and
every highlighted quote the review screen can open, and writes into site/data/,
which scripts/deploy_static.sh copies next to the static build.

    uv run python -m scripts.export_static [--base http://localhost:8300]
"""

import argparse
import json
import re
import shutil
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf as fitz

from p2s import pdf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "data"


def fetch(base: str, path: str) -> bytes:
    with urllib.request.urlopen(base + path, timeout=120) as r:
        return r.read()


def write(rel: str, data: bytes) -> None:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def quote_key(quote: str) -> str:
    """FNV-1a over UTF-8, as hex: the same name the web app computes (quoteKey in api.ts)."""
    h = 0x811C9DC5
    for b in quote.encode():
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def quotes(study: dict) -> set[tuple[int, str]]:
    """Every (page, quote) the review screen can open, built the way StudyPage.tsx builds them."""
    found = {(e["page"], e["quote"]) for e in study["overview"].get("evidence", []) if e.get("page") and e.get("quote")}
    for kind in ("inclusion", "exclusion"):
        for c in study["eligibility"].get(kind, []):
            if c.get("page"):
                found.add((c["page"], " ".join(re.split(r"\s+", c["text"])[:14])))
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8300")
    args = ap.parse_args()
    if OUT.exists():
        shutil.rmtree(OUT)

    studies = [s for s in json.loads(fetch(args.base, "/api/studies")) if not s["id"].startswith("u-")]
    write("studies.json", json.dumps(studies).encode())
    write("eval.json", fetch(args.base, "/api/eval"))
    config = json.loads(fetch(args.base, "/api/config")) | {"uploads_enabled": False}
    write("config.json", json.dumps(config).encode())

    jobs: list[tuple[Path, int, str | None, str]] = []
    for s in studies:
        sid = s["id"]
        study = json.loads(fetch(args.base, f"/api/studies/{sid}"))
        study.pop("review", None)
        write(f"studies/{sid}.json", json.dumps(study).encode())
        write(f"studies/{sid}/export.json", fetch(args.base, f"/api/studies/{sid}/export.json"))
        write(f"studies/{sid}/registry.json", fetch(args.base, f"/api/studies/{sid}/registry"))
        write(f"studies/{sid}/usdm.json", fetch(args.base, f"/api/studies/{sid}/usdm.json"))
        write(f"studies/{sid}/soa.csv", fetch(args.base, f"/api/studies/{sid}/soa.csv"))
        path = ROOT / "data" / "protocols" / f"{sid}.pdf"
        jobs += [(path, p, None, f"pages/{sid}/{p}.jpg") for p in range(1, study["pages"] + 1)]
        jobs += [(path, p, q, f"pages/{sid}/{p}-{quote_key(q)}.jpg") for p, q in quotes(study) if 1 <= p <= study["pages"]]

    def render(job: tuple[Path, int, str | None, str]) -> int:
        path, page, quote, rel = job
        png = pdf.render_png(path, page, zoom=1.25, quote=quote[:400] if quote else None)
        jpg = fitz.Pixmap(png).tobytes("jpg", jpg_quality=55)
        write(rel, jpg)
        return len(jpg)

    with ThreadPoolExecutor(4) as pool:
        total = sum(pool.map(render, jobs))
    print(f"{len(studies)} studies, {len(jobs)} images, {total / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
