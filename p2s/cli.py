"""Extract the sample protocols in data/protocols.

    uv run python -m p2s.cli                  # every PDF without an extraction yet
    uv run python -m p2s.cli NCT05767034 -f   # one study, overwrite
    uv run python -m p2s.cli --check-pages    # re-check quotes' pages in saved extractions (no model calls)
"""

from __future__ import annotations

import argparse
import json

from .config import settings
from .extract import run
from .locate import fix_pages
from .validate import validate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("-f", "--force", action="store_true")
    ap.add_argument("--check-pages", action="store_true", help="re-check saved extractions against their PDFs; no model calls")
    args = ap.parse_args()
    s = settings()
    if args.check_pages:
        for out in sorted(s.extractions.glob("*.json")):
            pdf_path = s.protocols / f"{out.stem}.pdf"
            if (args.ids and out.stem not in args.ids) or not pdf_path.is_file():
                continue
            result = json.loads(out.read_text())
            result.setdefault("meta", {})["page_check"] = fix_pages(result, pdf_path)
            result["issues"] = validate(result)
            out.write_text(json.dumps(result, indent=2))
            print(f"{out.stem}: {result['meta']['page_check']}")
        return
    s.extractions.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(s.protocols.glob("*.pdf"))
    for path in pdfs:
        sid = path.stem
        if sid.startswith("u-") or (args.ids and sid not in args.ids):
            continue
        out = s.extractions / f"{sid}.json"
        if out.exists() and not args.force:
            print(f"{sid}: already extracted")
            continue
        result = run(path, sid, progress=lambda m, sid=sid: print(f"  {sid}: {m}"))
        if sid.startswith("NCT"):
            result["registry_url"] = f"https://clinicaltrials.gov/study/{sid}"
        out.write_text(json.dumps(result, indent=2))
        m = result["meta"]
        print(f"{sid}: {len(result['soa']['visits'])} visits, {len(result['soa']['procedures'])} procedures, "
              f"{len(result['eligibility']['inclusion'])}+{len(result['eligibility']['exclusion'])} criteria, "
              f"{len(result['issues'])} issues, {m['seconds']}s, ${m['cost_usd']}")


if __name__ == "__main__":
    main()
