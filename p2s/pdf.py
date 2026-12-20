"""Finding the parts of a protocol that matter, and rendering pages."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz

SOA_HEADINGS = re.compile(
    r"schedule of (activities|assessments|events|procedures)|time and events|study flow ?chart|flow ?chart of|visit schedule",
    re.I,
)
TOC = re.compile(r"table of contents|list of tables|list of figures", re.I)
INCLUSION = re.compile(r"^\s*(\d+(\.\d+)*\.?\s+)?inclusion criteria\s*$", re.I | re.M)

_lock = threading.Lock()  # MuPDF objects are not thread-safe


@dataclass
class Protocol:
    path: Path
    pages: list[str]

    @property
    def page_count(self) -> int:
        return len(self.pages)


def load(path: Path) -> Protocol:
    with _lock, fitz.open(path) as doc:
        return Protocol(path, [p.get_text("text") for p in doc])


def _is_toc(text: str) -> bool:
    return bool(TOC.search(text[:600])) or len(re.findall(r"\.{5,}\s*\d+", text)) > 8


def soa_pages(proto: Protocol, limit: int = 10) -> list[int]:
    """1-based pages that look like the Schedule of Activities table: a SoA heading nearby and
    a grid of 'X' marks. Consecutive pages are kept together (the table often spans several)."""
    scored = []
    for i, text in enumerate(proto.pages):
        if _is_toc(text):
            continue
        xs = len(re.findall(r"(?m)^\s*[Xx✓√•]\s*$", text)) + len(re.findall(r"\s[X]\s", text))
        heading = bool(SOA_HEADINGS.search(text))
        if (heading and xs >= 8) or xs >= 40:
            scored.append((i + 1, xs, heading))
    if not scored:
        return []
    # take the first run that starts with a headed page, extended by its neighbours
    pages = sorted(p for p, _, _ in scored)
    runs, run = [], [pages[0]]
    for p in pages[1:]:
        if p == run[-1] + 1:
            run.append(p)
        else:
            runs.append(run)
            run = [p]
    runs.append(run)
    headed = {p for p, _, h in scored if h}
    best = max(runs, key=lambda r: (any(p in headed for p in r), sum(x for p, x, _ in scored if p in r)))
    # the table's last rows and its footnotes often spill onto the next page, which has too few
    # marks to be detected on its own; include it (an unrelated page is cheap and ignored)
    if best[-1] < proto.page_count and len(best) < limit:
        best = best + [best[-1] + 1]
    return best[:limit]


EXCLUSION = re.compile(r"^\s*(\d+(\.\d+)*\.?\s+)?exclusion criteria\s*$", re.I | re.M)


def eligibility_pages(proto: Protocol, span: int = 7) -> list[int]:
    """Pages of the criteria section. Several pages can carry an 'Inclusion Criteria' heading
    (synopsis, amendment history); the real section is followed by an exclusion list and has
    the most numbered items."""
    best, best_score = None, -1
    for i, text in enumerate(proto.pages):
        if _is_toc(text) or not INCLUSION.search(text) or "description of change" in text.lower():
            continue
        window = "\n".join(proto.pages[i : i + span])
        score = 10 * bool(EXCLUSION.search(window)) + len(re.findall(r"(?m)^\s*\d{1,2}[.)]?\s", window))
        if score >= best_score:
            best, best_score = i, score
    if best is None:
        return []
    return list(range(best + 1, min(proto.page_count, best + span) + 1))


SYNOPSIS = re.compile(r"(?im)^\s*(\d+(\.\d+)*\.?\s*)?(protocol synopsis|synopsis|protocol summary|study summary|clinical study synopsis)\s*$")


def overview_pages(proto: Protocol, max_pages: int = 14) -> list[int]:
    """Title page plus the synopsis, which nearly every protocol puts in its first pages."""
    pages = [1, 2, 3]
    for i, text in enumerate(proto.pages[:40]):
        if _is_toc(text):
            continue
        if "description of change" in text.lower():  # amendment history names sections, it isn't one
            continue
        if SYNOPSIS.search(text[:800]):
            pages += list(range(i + 1, min(proto.page_count, i + 8) + 1))
            break
    else:
        pages += list(range(4, min(proto.page_count, max_pages) + 1))
    return sorted(set(pages))[:max_pages]


def text_with_markers(proto: Protocol, pages: list[int]) -> str:
    return "\n\n".join(f"=== Page {p} ===\n{proto.pages[p - 1].strip()}" for p in pages)


def render_png(path: Path, page: int, zoom: float = 1.5, quote: str | None = None) -> bytes:
    with _lock, fitz.open(path) as doc:
        p = doc[page - 1]
        if quote:
            for frag in _fragments(quote):
                for rect in p.search_for(frag)[:4]:
                    p.add_highlight_annot(rect)
        return p.get_pixmap(matrix=fitz.Matrix(zoom, zoom), annots=True).tobytes("png")


# Amendment markers printed in front of changed text, e.g. "[Revision 01]" or "[Amendment 2]".
# The extracted text keeps them, but the PDF often draws them apart from the sentence.
MARKER = re.compile(r"\[\s*(revision|amendment|rev\.?|amd\.?)[^\]]{0,20}\]\s*", re.I)


def _fragments(quote: str) -> list[str]:
    """Search terms for a quote: PDF line breaks rarely match, so search in overlapping pieces."""
    words = MARKER.sub(" ", quote).split()
    if len(words) <= 8:
        return [quote]
    return [" ".join(words[i : i + 6]) for i in range(0, len(words) - 2, 6)]


def page_image_b64(path: Path, page: int, zoom: float = 1.4) -> str:
    import base64

    return base64.standard_b64encode(render_png(path, page, zoom)).decode()
