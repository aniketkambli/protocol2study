"""Score extractions against ClinicalTrials.gov registry records (data/registry/<NCT>.json).

The registry is filled in by sponsors independently of our extraction, so it is a fair answer
key for the fields both contain: phase, arms, age limits, sex, primary outcome and the
eligibility criteria. Enrollment is reported but not scored: protocols state the *planned*
number and completed registry records the *actual* one.

    uv run python -m p2s.evaluate
"""

from __future__ import annotations

import json
import re
import statistics
import time
import uuid
from typing import Any

from .config import settings

PHASES = {"PHASE1": "Phase 1", "PHASE2": "Phase 2", "PHASE3": "Phase 3", "PHASE4": "Phase 4"}
STOP = set("a the of and or to in for with on at by be is are was were any as from that this than who which have has had not no".split())


def registry_phase(phases: list[str]) -> str:
    names = [PHASES.get(p, p) for p in phases]
    if len(names) == 2:
        return f"Phase {names[0][-1]}/{names[1][-1]}"
    return names[0] if names else "Not stated"


def registry_age(text: str | None) -> int | None:
    if not text:
        return None
    m = re.match(r"(\d+)\s*(Year|Month|Week|Day)", text)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return n if unit == "Year" else 0


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1}


def registry_criteria(text: str) -> tuple[list[str], list[str]]:
    """Split the registry's free-text eligibility block into inclusion and exclusion bullets."""
    parts = re.split(r"(?i)exclusion criteria\s*:?", text, maxsplit=1)
    inc = re.sub(r"(?i)inclusion criteria\s*:?", "", parts[0])
    exc = parts[1] if len(parts) > 1 else ""

    def bullets(block: str) -> list[str]:
        items = re.split(r"\n\s*(?:[*•-]|\d+\.)\s+", "\n" + block)
        return [re.sub(r"\s+", " ", b).strip() for b in items if len(tokens(b)) >= 3]

    return bullets(inc), bullets(exc)


def match_rate(reference: list[str], extracted: list[str], threshold: float = 0.6) -> tuple[float | None, list[str]]:
    """Share of reference bullets whose words mostly appear in one extracted criterion."""
    if not reference:
        return None, []
    ext = [tokens(e) for e in extracted]
    missed = []
    hit = 0
    for ref in reference:
        rt = tokens(ref)
        best = max((len(rt & e) / len(rt) for e in ext), default=0.0) if rt else 1.0
        if best >= threshold:
            hit += 1
        else:
            missed.append(ref)
    return hit / len(reference), missed


def score_study(extraction: dict[str, Any], registry: dict[str, Any]) -> dict[str, Any]:
    p = registry["protocolSection"]
    ov, el = extraction["overview"], extraction["eligibility"]
    reg_inc, reg_exc = registry_criteria(p["eligibilityModule"].get("eligibilityCriteria", ""))
    ext_inc = [c["text"] for c in el["inclusion"]]
    ext_exc = [c["text"] for c in el["exclusion"]]
    inc_recall, inc_missed = match_rate(reg_inc, ext_inc)
    exc_recall, exc_missed = match_rate(reg_exc, ext_exc)
    reg_arms = len(p.get("armsInterventionsModule", {}).get("armGroups", []))
    reg_sex = p["eligibilityModule"].get("sex", "ALL").lower()
    reg_primary = [o["measure"] for o in p.get("outcomesModule", {}).get("primaryOutcomes", [])]
    primary_overlap = None
    if reg_primary and ov.get("primary_endpoints"):
        primary_overlap = max(
            len(tokens(r) & tokens(e)) / max(1, len(tokens(r))) for r in reg_primary for e in ov["primary_endpoints"]
        )
    scores = {
        "phase": float(ov.get("phase") == registry_phase(p["designModule"].get("phases", []))),
        "arms": float(len(ov.get("arms", [])) == reg_arms),
        "min_age": float(el.get("min_age_years") == registry_age(p["eligibilityModule"].get("minimumAge"))),
        "max_age": float(el.get("max_age_years") == registry_age(p["eligibilityModule"].get("maximumAge"))),
        "sex": float((el.get("sex") or "all") == reg_sex),
        "primary_endpoint": None if primary_overlap is None else float(primary_overlap >= 0.5),
        "inclusion_recall": inc_recall,
        "exclusion_recall": exc_recall,
    }
    return {
        "scores": scores,
        "detail": {
            "phase": [ov.get("phase"), registry_phase(p["designModule"].get("phases", []))],
            "arms": [len(ov.get("arms", [])), reg_arms],
            "age": [[el.get("min_age_years"), el.get("max_age_years")], [p["eligibilityModule"].get("minimumAge"), p["eligibilityModule"].get("maximumAge")]],
            "enrollment": [ov.get("planned_enrollment"), p["designModule"].get("enrollmentInfo", {}).get("count")],
            "criteria_counts": {"extracted": [len(ext_inc), len(ext_exc)], "registry": [len(reg_inc), len(reg_exc)]},
            "primary_endpoint": [ov.get("primary_endpoints", [])[:1], reg_primary[:1]],
            "missed_registry_criteria": (inc_missed + exc_missed)[:6],
        },
    }


def _best(ref: str, candidates: list[str]) -> tuple[float, int]:
    """How much of `ref`'s wording one candidate covers (0-1), and that candidate's index."""
    rt = tokens(ref)
    if not rt or not candidates:
        return 0.0, -1
    scores = [len(rt & tokens(c)) / len(rt) for c in candidates]
    i = max(range(len(scores)), key=scores.__getitem__)
    return scores[i], i


def registry_check(extraction: dict[str, Any], registry: dict[str, Any], threshold: float = 0.6) -> dict[str, Any]:
    """Field-by-field agreement with the registry record, for the review screen.

    Each field gets a status: "match", "differs" (a reviewer should look), or "info" (shown for
    context, not compared, e.g. planned vs actual enrollment). Each extracted criterion is marked
    with the registry bullet it matches, if any; the registry summarises criteria, so an unmatched
    criterion is normal and only registry bullets missing from the extraction are worth a look."""
    p = registry["protocolSection"]
    ov, el = extraction["overview"], extraction["eligibility"]
    em = p["eligibilityModule"]
    reg_phase = registry_phase(p["designModule"].get("phases", []))
    reg_arms = p.get("armsInterventionsModule", {}).get("armGroups", [])
    reg_min, reg_max = registry_age(em.get("minimumAge")), registry_age(em.get("maximumAge"))
    reg_sex = em.get("sex", "ALL").lower()
    reg_primary = [o["measure"] for o in p.get("outcomesModule", {}).get("primaryOutcomes", [])]
    enrollment = p["designModule"].get("enrollmentInfo", {})

    def field(key: str, label: str, ours: Any, theirs: Any, status: str, note: str | None = None) -> dict[str, Any]:
        return {"key": key, "label": label, "extracted": ours, "registry": theirs, "status": status, "note": note}

    age = lambda lo, hi: f"{lo if lo is not None else 'no minimum'} to {hi if hi is not None else 'no maximum'}"
    fields = [
        field("phase", "Phase", ov.get("phase"), reg_phase, "match" if ov.get("phase") == reg_phase else "differs"),
        field("arms", "Arms", len(ov.get("arms", [])), len(reg_arms),
              "match" if len(ov.get("arms", [])) == len(reg_arms) else "differs",
              "Registry arms: " + "; ".join(a.get("label", "") for a in reg_arms) if reg_arms else None),
        field("age", "Age (years)", age(el.get("min_age_years"), el.get("max_age_years")), age(reg_min, reg_max),
              "match" if (el.get("min_age_years"), el.get("max_age_years")) == (reg_min, reg_max) else "differs"),
        field("sex", "Sex", el.get("sex") or "all", reg_sex, "match" if (el.get("sex") or "all") == reg_sex else "differs"),
        field("planned_enrollment", "Enrollment", ov.get("planned_enrollment"), enrollment.get("count"), "info",
              f"Registry figure is {enrollment.get('type', 'unspecified').lower()}; the protocol states the planned number."),
    ]
    if reg_primary and ov.get("primary_endpoints"):
        best_score = max(_best(r, ov["primary_endpoints"])[0] for r in reg_primary)
        fields.append(field("primary_endpoints", "Primary endpoint", ov["primary_endpoints"][0], reg_primary[0],
                            "match" if best_score >= 0.5 else "differs"))

    reg_inc, reg_exc = registry_criteria(em.get("eligibilityCriteria", ""))
    criteria: dict[str, dict[str, Any]] = {}
    missed: list[dict[str, str]] = []
    for kind, reg in (("inclusion", reg_inc), ("exclusion", reg_exc)):
        ours = el.get(kind, [])
        for c in ours:
            score, i = _best(c["text"], reg)
            # match either way round: the registry bullet may be shorter or longer than the protocol's
            back = _best(reg[i], [c["text"]])[0] if i >= 0 else 0.0
            criteria[f"{kind}.{c['number']}"] = {"matched": max(score, back) >= threshold, "registry": reg[i] if max(score, back) >= threshold else None}
        for r in reg:
            if _best(r, [c["text"] for c in ours])[0] < threshold:
                missed.append({"kind": kind, "text": r})
    agree = sum(f["status"] == "match" for f in fields)
    compared = sum(f["status"] != "info" for f in fields)
    return {
        "available": True,
        "url": f"https://clinicaltrials.gov/study/{p['identificationModule']['nctId']}",
        "summary": {"fields_agree": agree, "fields_compared": compared,
                    "criteria_matched": sum(c["matched"] for c in criteria.values()), "criteria": len(criteria),
                    "registry_bullets_missed": len(missed)},
        "fields": fields,
        "criteria": criteria,
        "missed": missed,
    }


def main() -> None:
    import llmlens

    s = settings()
    rows, results = [], []
    for ext_path in sorted(s.extractions.glob("NCT*.json")):
        sid = ext_path.stem
        reg_path = s.data_dir / "registry" / f"{sid}.json"
        if not reg_path.exists():
            continue
        extraction = json.loads(ext_path.read_text())
        scored = score_study(extraction, json.loads(reg_path.read_text()))
        title = extraction["overview"].get("title", "")
        rows.append({"id": sid, "title": title, **scored, "cost_usd": extraction["meta"]["cost_usd"], "seconds": extraction["meta"]["seconds"]})
        results.append({"item_id": sid, "input": {"protocol": sid, "title": title}, "expected": scored["detail"], "output": None,
                        "scores": scored["scores"], "error": None, "latency_ms": extraction["meta"]["seconds"] * 1000,
                        "cost_usd": extraction["meta"]["cost_usd"], "trace_id": extraction["meta"].get("trace_id")})
    if not rows:
        print("no extractions with registry records found")
        return
    metrics = sorted(rows[0]["scores"])
    totals = {m: round(statistics.fmean(v), 3) for m in metrics if (v := [r["scores"][m] for r in rows if r["scores"][m] is not None])}
    summary = {
        "generated_at": time.strftime("%Y-%m-%d"),
        "studies": len(rows),
        "metrics": totals,
        "avg_cost_usd": round(statistics.fmean(r["cost_usd"] for r in rows), 3),
        "avg_seconds": round(statistics.fmean(r["seconds"] for r in rows), 1),
        "rows": rows,
    }
    out = s.data_dir / "eval" / "summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2))
    print(json.dumps(totals, indent=2))

    if s.lens_endpoint:
        llmlens.init(endpoint=s.lens_endpoint, api_key=s.lens_api_key, project="protocol2study")
        run = llmlens.EvalRun(id=uuid.uuid4().hex, name=f"registry-check-{s.model}", dataset="clinicaltrials-gov-6", config={"model": s.model})
        run.results = results
        run.summary = llmlens.summarize(results)
        llmlens.upload_run(run)
        print("uploaded eval run to llm-lens")


if __name__ == "__main__":
    main()
