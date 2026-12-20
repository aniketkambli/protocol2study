"""MCP server: lets Claude (or any MCP client) query the extracted studies.

Read-only and offline: every tool reads the saved extractions and registry records, so no model is
called and nothing costs money. Uploaded studies stay private and are never listed.

    uv run python -m p2s.mcp_server          # stdio, for Claude Desktop / Claude Code

Claude Code: claude mcp add protocol2study -- uv run --directory /path/to/protocol2study python -m p2s.mcp_server
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .config import settings
from .evaluate import registry_check
from .usdm import to_usdm

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

server = MCPServer(
    "protocol2study",
    instructions=(
        "Clinical trial protocols turned into CTMS study setups: overview, eligibility criteria with page "
        "citations, the visit schedule, and agreement with ClinicalTrials.gov. Start with list_studies. "
        "Quote page numbers when you cite a criterion."
    ),
)


def _load(study_id: str) -> dict[str, Any]:
    if not SAFE_ID.match(study_id):
        raise ToolError("study ids look like NCT04133909")
    path = settings().extractions / f"{study_id}.json"
    if not path.is_file():
        raise ToolError(f"no study {study_id}; call list_studies for the ids")
    r = json.loads(path.read_text())
    if r.get("uploaded"):
        raise ToolError(f"no study {study_id}")
    return r


def _public() -> list[dict[str, Any]]:
    out = []
    for p in sorted(settings().extractions.glob("*.json")):
        r = json.loads(p.read_text())
        if not r.get("uploaded"):
            out.append(r)
    return out


@server.tool()
def list_studies() -> list[dict[str, Any]]:
    """Every extracted study: id (NCT number), title, sponsor, phase, indication, and counts of visits and criteria."""
    return [
        {
            "id": r["id"],
            "title": r["overview"].get("title"),
            "sponsor": r["overview"].get("sponsor"),
            "phase": r["overview"].get("phase"),
            "indication": r["overview"].get("indication"),
            "visits": len(r["soa"].get("visits", [])),
            "inclusion_criteria": len(r["eligibility"].get("inclusion", [])),
            "exclusion_criteria": len(r["eligibility"].get("exclusion", [])),
            "registry": r.get("registry_url"),
        }
        for r in _public()
    ]


@server.tool()
def get_study(study_id: str) -> dict[str, Any]:
    """Overview of one study: design, arms, planned enrollment, endpoints, age and sex limits, and open review issues."""
    r = _load(study_id)
    ov = {k: v for k, v in r["overview"].items() if k != "evidence"}
    el = r["eligibility"]
    return {
        "id": r["id"],
        **ov,
        "age_years": {"min": el.get("min_age_years"), "max": el.get("max_age_years")},
        "sex": el.get("sex"),
        "protocol_pages": r.get("pages"),
        "issues": [i for i in r.get("issues", []) if i["level"] != "info"],
        "registry": r.get("registry_url"),
    }


@server.tool()
def get_eligibility(study_id: str, kind: Literal["inclusion", "exclusion", "both"] = "both") -> dict[str, Any]:
    """Eligibility criteria as written in the protocol, each with its number, category, page, and a structured rule when it has one (e.g. age >= 40 years)."""
    el = _load(study_id)["eligibility"]
    keep = ("number", "text", "category", "rule", "page")
    kinds = ("inclusion", "exclusion") if kind == "both" else (kind,)
    return {k: [{f: c.get(f) for f in keep if c.get(f) is not None} for c in el.get(k, [])] for k in kinds}


@server.tool()
def get_schedule(study_id: str) -> list[dict[str, Any]]:
    """The schedule of activities: each visit with its study day or week, visit window, and the procedures done at it."""
    soa = _load(study_id)["soa"]
    by_visit: dict[str, list[str]] = {}
    for p in soa.get("procedures", []):
        for vid in p.get("visit_ids", []):
            by_visit.setdefault(vid, []).append(p["name"])
    return [
        {
            "id": v["id"],
            "label": v.get("label"),
            "period": v.get("period"),
            "day": v.get("day"),
            "week": v.get("week"),
            "window_days": [v.get("window_minus_days"), v.get("window_plus_days")],
            "procedures": by_visit.get(v["id"], []),
            "page": v.get("page"),
        }
        for v in soa.get("visits", [])
    ]


@server.tool()
def search_criteria(query: str, kind: Literal["inclusion", "exclusion", "both"] = "both") -> list[dict[str, Any]]:
    """Find criteria across all studies that mention every word of the query, e.g. "pregnant" or "hepatitis B". Case-insensitive."""
    words = [w for w in re.findall(r"\w+", query.lower()) if w]
    if not words:
        return []
    kinds = ("inclusion", "exclusion") if kind == "both" else (kind,)
    hits = []
    for r in _public():
        for k in kinds:
            for c in r["eligibility"].get(k, []):
                text = c.get("text", "")
                if all(w in text.lower() for w in words):
                    hits.append({"study_id": r["id"], "kind": k, "number": c.get("number"), "text": text, "page": c.get("page")})
    return hits


@server.tool()
def check_against_registry(study_id: str) -> dict[str, Any]:
    """Compare the extraction with the study's ClinicalTrials.gov record: phase, arms, age, sex, enrollment and primary endpoints field by field, which criteria the registry also lists, and registry criteria the extraction missed."""
    r = _load(study_id)
    path = settings().data_dir / "registry" / f"{study_id}.json"
    if not path.is_file():
        return {"available": False, "reason": "no saved registry record for this study"}
    return registry_check(r, json.loads(path.read_text()))


@server.tool()
def export_usdm(study_id: str) -> dict[str, Any]:
    """The study as CDISC USDM v3.0 JSON (Study, StudyVersion, StudyDesign with arms, epochs, encounters, activities and the schedule timeline)."""
    return to_usdm(_load(study_id))


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
