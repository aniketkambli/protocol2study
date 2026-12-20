"""Deterministic checks on an extraction. Each issue points the reviewer at what to look at."""

from __future__ import annotations

from typing import Any


def validate(r: dict[str, Any]) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []

    def add(level: str, area: str, message: str) -> None:
        issues.append({"level": level, "area": area, "message": message})

    ov, el, soa = r.get("overview", {}), r.get("eligibility", {}), r.get("soa", {})

    # overview
    if ov.get("phase") in (None, "Not stated"):
        add("warning", "overview", "Phase not found in the synopsis.")
    if not ov.get("arms"):
        add("error", "overview", "No study arms extracted.")
    if not ov.get("primary_endpoints"):
        add("error", "overview", "No primary endpoint extracted.")
    filled = {e["field"].split(".")[0] for e in ov.get("evidence", [])}
    for field in ("title", "phase", "arms", "primary_endpoints"):
        if ov.get(field) and field not in filled:
            add("info", "overview", f"'{field}' has no page reference; check it manually.")

    # eligibility
    if el.get("_missing"):
        add("error", "eligibility", "No 'Inclusion Criteria' heading found in the protocol.")
    else:
        if not el.get("inclusion"):
            add("error", "eligibility", "No inclusion criteria extracted.")
        if not el.get("exclusion"):
            add("error", "eligibility", "No exclusion criteria extracted.")
        nums = [c["number"] for c in el.get("inclusion", [])]
        if len(set(nums)) != len(nums):
            add("warning", "eligibility", "Duplicate inclusion criterion numbers; a list may have been read twice.")
        lo, hi = el.get("min_age_years"), el.get("max_age_years")
        if lo is not None and hi is not None and lo > hi:
            add("error", "eligibility", f"Minimum age {lo} is above maximum age {hi}.")
        for c in el.get("inclusion", []) + el.get("exclusion", []):
            rule = c.get("rule")
            if rule and rule.get("operator") == "between" and rule.get("value_max") is None:
                add("warning", "eligibility", f"Criterion {c['number']}: 'between' rule has no upper bound.")

    # quotes checked against the PDF (locate.py)
    check = r.get("meta", {}).get("page_check")
    if check:
        if check["moved"]:
            add("info", "pages", f"{check['moved']} of {check['checked']} quotes were cited on a neighbouring page; moved to the page they are on.")
        if check["not_found"]:
            add("warning", "pages", f"{check['not_found']} of {check['checked']} quotes weren't found near their cited page; check those references.")

    # schedule of activities
    visits, procs = soa.get("visits", []), soa.get("procedures", [])
    if not visits:
        add("error", "soa", "No visits extracted from the Schedule of Activities.")
    ids = [v["id"] for v in visits]
    if len(set(ids)) != len(ids):
        add("error", "soa", "Visit ids are not unique.")
    known = set(ids)
    for p in procs:
        unknown = [v for v in p.get("visit_ids", []) if v not in known]
        if unknown:
            add("error", "soa", f"'{p['name']}' refers to visits that don't exist: {', '.join(unknown)}.")
        if not p.get("visit_ids"):
            add("warning", "soa", f"'{p['name']}' has no visits marked.")
    days = [(v["id"], v["day"]) for v in visits if v.get("day") is not None]
    for (a, da), (b, db) in zip(days, days[1:]):
        if db < da:
            add("warning", "soa", f"Visit {b} (day {db}) comes after {a} (day {da}) in the table but earlier in time. Unscheduled or early-termination columns can cause this.")
    timed = [v for v in visits if v.get("day") is not None]
    for v, w in zip(timed, timed[1:]):
        hi = v["day"] + (v.get("window_plus_days") or 0)
        lo = w["day"] - (w.get("window_minus_days") or 0)
        if w["day"] > v["day"] and lo <= hi:
            add("warning", "soa", f"Windows of {v['id']} and {w['id']} overlap (day {v['day']}+{v.get('window_plus_days') or 0} vs day {w['day']}-{w.get('window_minus_days') or 0}).")
    for note in soa.get("notes", []):
        add("info", "soa", note)
    return issues
