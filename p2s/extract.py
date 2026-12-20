"""Protocol PDF -> structured study setup, in three focused Claude calls.

1. Overview (title, phase, design, arms, endpoints) from the title page and synopsis text.
2. Eligibility criteria from the pages after the "Inclusion Criteria" heading.
3. Schedule of Activities from page *images* of the SoA table: these grids lose their
   structure as plain text, so Claude reads them visually, with the page text alongside.

Each call returns JSON that matches a schema (structured outputs), then deterministic checks
in validate.py flag anything a reviewer should look at.
"""

from __future__ import annotations

import json
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import anthropic
import llmlens

from . import pdf, schemas
from .config import settings
from .locate import fix_pages
from .validate import validate

FALLBACK_BETA = "server-side-fallback-2026-07-01"


# Server-side refusal fallbacks exist only for these models; Haiku and older models reject the option.
_FALLBACK_MODELS = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")


def _model_kwargs(effort: str) -> tuple[dict[str, Any], str]:
    """Model, effort (P2S_EFFORT overrides every call when set) and fallbacks where supported."""
    s = settings()
    kw: dict[str, Any] = {"model": s.model}
    if s.model in _FALLBACK_MODELS:
        kw.update(betas=[FALLBACK_BETA], fallbacks="default")
    return kw, (s.effort or effort)


@lru_cache
def client():
    s = settings()
    llmlens.init(endpoint=s.lens_endpoint, api_key=s.lens_api_key, project="protocol2study", environment=s.environment)
    return llmlens.wrap_anthropic(anthropic.Anthropic())


def _structured(system: str, content: list[dict[str, Any]], schema: dict[str, Any], effort: str, max_tokens: int = 32000) -> dict[str, Any]:
    kw, effort = _model_kwargs(effort)
    with client().beta.messages.stream(
        **kw,
        max_tokens=max_tokens,
        system=system,
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": content}],
    ) as stream:
        final = stream.get_final_message()
    if final.stop_reason == "refusal":
        raise RuntimeError("the model declined this request")
    if final.stop_reason == "max_tokens":
        raise RuntimeError("the reply was cut off; the document section is too long for one request")
    return json.loads(next(b.text for b in final.content if b.type == "text"))


OVERVIEW_SYSTEM = """You extract study-level facts from a clinical trial protocol for setting the study up in a clinical trial management system (CTMS).
Use only the protocol text given, which is split into pages marked "=== Page N ===". Copy names and endpoints as written (you may shorten very long endpoint descriptions to their measure and timepoint). Use null or "Not stated" for anything the text does not give; never guess.
For every field you fill, add an evidence entry with the page number and a short verbatim quote from that page."""

ELIGIBILITY_SYSTEM = """You extract the eligibility criteria from a clinical trial protocol, for a CTMS and for automated pre-screening.
The text is split into pages marked "=== Page N ===". Extract every inclusion and every exclusion criterion, in order, verbatim (join sub-bullets into the criterion text). Stop at the end of the exclusion list; ignore lifestyle restrictions and screen-failure rules.
Add a numeric rule only when the criterion has a single clear threshold (age, BMI, a lab value, weight); otherwise rule is null. Record the page each criterion starts on."""

SOA_SYSTEM = """You convert the Schedule of Activities (SoA) table of a clinical trial protocol into structured data for a CTMS visit schedule.
You get images of the SoA pages, in order, with each page's extracted text. The table may continue across pages with repeated row labels; merge them into one schedule.
- visits: every visit column, left to right, with its study day, week and visit window (e.g. "±3 days" gives 3 and 3) when the table or its header rows give them.
- procedures: every row, with the visit ids where the row has a mark (X or similar). Keep footnote references as a short footnote text if the footnote is shown.
- Do not invent visits or marks. If a cell or header is unreadable or ambiguous, leave it out and describe it in notes."""


def extract_overview(proto: pdf.Protocol) -> dict[str, Any]:
    pages = pdf.overview_pages(proto)
    with llmlens.span("extract_overview", kind="chain", input={"pages": pages}):
        return _structured(OVERVIEW_SYSTEM, [{"type": "text", "text": pdf.text_with_markers(proto, pages)}], schemas.OVERVIEW, effort="low")


def extract_eligibility(proto: pdf.Protocol) -> dict[str, Any]:
    pages = pdf.eligibility_pages(proto)
    if not pages:
        return {"inclusion": [], "exclusion": [], "min_age_years": None, "max_age_years": None, "sex": "all", "_missing": True}
    with llmlens.span("extract_eligibility", kind="chain", input={"pages": pages}):
        return _structured(ELIGIBILITY_SYSTEM, [{"type": "text", "text": pdf.text_with_markers(proto, pages)}], schemas.ELIGIBILITY, effort="low")


def extract_soa(proto: pdf.Protocol) -> dict[str, Any]:
    pages = pdf.soa_pages(proto)
    if not pages:
        return {"visits": [], "procedures": [], "notes": ["No Schedule of Activities table was found."], "pages": []}
    with llmlens.span("extract_soa", kind="chain", input={"pages": pages}):
        content: list[dict[str, Any]] = []
        for p in pages:
            content.append({"type": "text", "text": f"Page {p} image:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": pdf.page_image_b64(proto.path, p)}})
        content.append({"type": "text", "text": "Extracted text of the same pages, for reading small print:\n\n" + pdf.text_with_markers(proto, pages)})
        data = _structured(SOA_SYSTEM, content, schemas.SOA, effort="medium", max_tokens=64000)
        data["pages"] = pages
        return data


def run(path: Path, study_id: str, progress: Callable[[str], None] = lambda s: None) -> dict[str, Any]:
    """Full extraction. Overview, eligibility and SoA run in parallel threads."""
    from concurrent.futures import ThreadPoolExecutor

    t0 = time.perf_counter()
    proto = pdf.load(path)
    progress(f"Read {proto.page_count} pages")
    with llmlens.span("extract_protocol", kind="chain", input={"study_id": study_id, "pages": proto.page_count}) as root:
        import contextvars

        def in_trace(fn):
            ctx = contextvars.copy_context()
            return lambda: ctx.run(fn, proto)

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {name: pool.submit(in_trace(fn)) for name, fn in [("overview", extract_overview), ("eligibility", extract_eligibility), ("soa", extract_soa)]}
            results = {}
            for name, fut in futures.items():
                results[name] = fut.result()
                progress(f"Extracted {name}")
        cost = sum(s.cost_usd or 0 for s in root.walk())
        result = {
            "id": study_id,
            "file": path.name,
            "pages": proto.page_count,
            **results,
            "issues": [],
            "meta": {"seconds": round(time.perf_counter() - t0, 1), "cost_usd": round(cost, 4), "model": settings().model, "trace_id": root.trace_id},
        }
        result["meta"]["page_check"] = fix_pages(result, path)
        result["issues"] = validate(result)
        root.set_output({"issues": len(result["issues"]), "visits": len(result["soa"]["visits"]), "criteria": len(result["eligibility"]["inclusion"]) + len(result["eligibility"]["exclusion"])})
    llmlens.flush()
    return result
