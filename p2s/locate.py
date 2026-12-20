"""Check every quote against the PDF and fix its page number. No model calls.

Claude sometimes cites the page before the one a quote is on (a criterion list that runs
onto the next page, or a printed page number that is one off the PDF's). Each quote is
searched on its cited page first, then on the nearest pages, and moved to where it is.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any

from . import pdf

MARKER = pdf.MARKER
QUOTE_WORDS = 14  # criteria are shown with their first 14 words as the quote (StudyPage.tsx)


def clean(quote: str) -> str:
    """The quote as it can be found in the PDF text: amendment markers removed."""
    return MARKER.sub(" ", quote).strip()


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "≥": ">=", "≤": "<="}))
    return re.sub(r"\s+", " ", text).strip().lower()


def criterion_quote(text: str) -> str:
    return " ".join(re.split(r"\s+", text)[:QUOTE_WORDS])


def words(text: str) -> list[str]:
    """Lower-case words and numbers only, so line-break hyphens, spacing and punctuation don't matter."""
    return re.findall(r"[a-z0-9]+", norm(text))


def match_len(pages: list[str], page: int, quote: str) -> int:
    """The longest run of consecutive quote words found on the page (0 if the page doesn't exist)."""
    if not 1 <= page <= len(pages):
        return 0
    q = words(clean(quote))
    text = " " + " ".join(words(pages[page - 1])) + " "
    best = 0
    for i in range(len(q)):
        k = best + 1  # only look for runs longer than the best so far
        while i + k <= len(q) and f" {' '.join(q[i:i + k])} " in text:
            best = k
            k += 1
    return best


def find_page(pages: list[str], page: int, quote: str, reach: int = 2, min_run: int = 5) -> int | None:
    """The page a quote is on: of the cited page and those within `reach`, the one holding the
    longest run of the quote's words, the cited page winning ties. None if no page holds at least
    `min_run` consecutive words (or the whole quote, if shorter)."""
    need = min(min_run, len(words(clean(quote)))) or 1
    candidates = [page] + [page + d * s for d in range(1, reach + 1) for s in (1, -1)]
    scored = [(match_len(pages, p, quote), -i, p) for i, p in enumerate(candidates)]
    run, _, best = max(scored)
    return best if run >= need else None


def fix_pages(result: dict[str, Any], path: Path) -> dict[str, int]:
    """Move each evidence quote and criterion to the page it is on. Returns counts:
    checked, moved, and not_found (left as cited, for the reviewer)."""
    pages = pdf.load(path).pages
    counts = {"checked": 0, "moved": 0, "not_found": 0}

    def check(item: dict[str, Any], quote: str) -> None:
        cited = item.get("page")
        if not isinstance(cited, int) or not quote:
            return
        counts["checked"] += 1
        found = find_page(pages, cited, quote)
        if found is None:
            counts["not_found"] += 1
        elif found != cited:
            item["page"] = found
            item["page_cited"] = cited
            counts["moved"] += 1

    for ev in result.get("overview", {}).get("evidence", []):
        check(ev, ev.get("quote", ""))
    for kind in ("inclusion", "exclusion"):
        for c in result.get("eligibility", {}).get(kind, []):
            check(c, criterion_quote(c.get("text", "")))
    return counts
