"""Export an extraction as CDISC USDM (Unified Study Definitions Model) JSON. No model calls.

Follows the USDM v3.0 entity structure (Study > StudyVersion > InterventionalStudyDesign with
arms, epochs, encounters, activities, a schedule timeline, population, criteria, objectives and
endpoints). Coded values use CDISC controlled terminology where the C-code was checked against the
NCI EVS DDF and Protocol terminology files; where it wasn't, the Code keeps its decode and leaves
`code` empty rather than guessing. Not run through the CDISC USDM conformance rules.
"""

from __future__ import annotations

import re
from typing import Any

USDM_VERSION = "3.0.0"
CDISC = "http://www.cdisc.org"
CT_VERSION = None  # the EVS file checked was the current release; not pinned

PHASES = {
    "Phase 1": ("C15600", "Phase I Trial"),
    "Phase 1/2": ("C15693", "Phase I/II Trial"),
    "Phase 2": ("C15601", "Phase II Trial"),
    "Phase 2/3": ("C15694", "Phase II/III Trial"),
    "Phase 3": ("C15602", "Phase III Trial"),
    "Phase 4": ("C15603", "Phase IV Trial"),
    "Not stated": ("C48660", "Not Applicable"),
}
ARM_TYPES = {
    "experimental": ("C174266", "Investigational Arm"),
    "active comparator": ("C174267", "Active Comparator Arm"),
    "placebo comparator": ("C174268", "Placebo Control Arm"),
    "other": (None, "Other Arm"),
}
BLINDING = {
    "open-label": ("C49659", "Open Label Study"),
    "single-blind": ("C28233", "Single Blind Study"),
    "double-blind": ("C15228", "Double Blind Study"),
    "triple-blind": (None, "Triple Blind Study"),
    "not stated": (None, "Not Stated"),
}
SEX = {"all": "Male and Female", "female": "Female", "male": "Male"}  # codes not verified: decode only
INCLUSION = ("C25532", "Inclusion Criteria")
EXCLUSION = ("C25370", "Exclusion Criteria")
PRIMARY_OBJECTIVE = ("C85826", "Trial Primary Objective")
SECONDARY_OBJECTIVE = ("C85827", "Trial Secondary Objective")
PRIMARY_ENDPOINT = ("C94496", "Primary Endpoint")
SECONDARY_ENDPOINT = ("C139173", "Secondary Endpoint")
VISIT = ("C25716", "Visit")
INTERVENTIONAL = ("C98388", "Interventional Study")
OFFICIAL_TITLE = ("C207616", "Official Study Title")
FIXED_REFERENCE = ("C201358", "Fixed Reference")
AFTER = ("C201356", "After")
BEFORE = ("C201357", "Before")


class Ids:
    """Sequential ids per entity type, e.g. Encounter_1, Encounter_2."""

    def __init__(self) -> None:
        self.n: dict[str, int] = {}

    def __call__(self, kind: str) -> str:
        self.n[kind] = self.n.get(kind, 0) + 1
        return f"{kind}_{self.n[kind]}"


def _code(ids: Ids, pair: tuple[str | None, str]) -> dict[str, Any]:
    code, decode = pair
    return {"id": ids("Code"), "code": code, "codeSystem": CDISC, "codeSystemVersion": CT_VERSION, "decode": decode, "instanceType": "Code"}


def _alias(ids: Ids, pair: tuple[str | None, str]) -> dict[str, Any]:
    return {"id": ids("AliasCode"), "standardCode": _code(ids, pair), "standardCodeAliases": [], "instanceType": "AliasCode"}


def _chain(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """USDM orders lists with previousId / nextId links."""
    for i, item in enumerate(items):
        item["previousId"] = items[i - 1]["id"] if i else None
        item["nextId"] = items[i + 1]["id"] if i + 1 < len(items) else None
    return items


def _days(n: int) -> str:
    return f"P{abs(n)}D"


def study_day(visit: dict[str, Any]) -> int | None:
    """Study day of a visit: as given, else from its week (week 1 = day 8), else unknown."""
    if visit.get("day") is not None:
        return int(visit["day"])
    if visit.get("week") is not None:
        return int(round(visit["week"] * 7)) + 1
    return None


def to_usdm(r: dict[str, Any]) -> dict[str, Any]:
    ids = Ids()
    ov, el, soa = r.get("overview", {}), r.get("eligibility", {}), r.get("soa", {})
    visits, procedures = soa.get("visits", []), soa.get("procedures", [])

    # arms
    arms = [
        {
            "id": ids("StudyArm"),
            "name": a["name"],
            "label": a["name"],
            "description": a.get("intervention"),
            "type": _code(ids, ARM_TYPES.get(a.get("role", "other"), ARM_TYPES["other"])),
            "dataOriginDescription": "Extracted from the protocol",
            "dataOriginType": _code(ids, (None, "Data Generated Within Study")),
            "populationIds": [],
            "instanceType": "StudyArm",
        }
        for a in ov.get("arms", [])
    ]

    # epochs: the schedule's periods, in the order they first appear
    epoch_by_name: dict[str, dict[str, Any]] = {}
    for v in visits:
        name = v.get("period") or "Unspecified"
        if name not in epoch_by_name:
            epoch_by_name[name] = {"id": ids("StudyEpoch"), "name": name, "label": name, "description": None,
                                   "type": _code(ids, (None, name)), "instanceType": "StudyEpoch"}
    epochs = _chain(list(epoch_by_name.values()))

    # encounters: one per visit column
    encounters = _chain([
        {
            "id": ids("Encounter"),
            "name": v["id"],
            "label": v["label"],
            "description": f"{v.get('period') or ''} visit, schedule page {v.get('page')}".strip(),
            "type": _code(ids, VISIT),
            "environmentalSetting": [],
            "contactModes": [],
            "transitionStartRule": None,
            "transitionEndRule": None,
            "scheduledAtId": None,
            "instanceType": "Encounter",
        }
        for v in visits
    ])
    enc_by_visit = {v["id"]: e for v, e in zip(visits, encounters)}

    # activities: one per schedule row
    activities = _chain([
        {
            "id": ids("Activity"),
            "name": p["name"],
            "label": p["name"],
            "description": f"Category: {p['category']}" + (f". Footnote: {p['footnote']}" if p.get("footnote") else ""),
            "definedProcedures": [],
            "biomedicalConceptIds": [],
            "bcCategoryIds": [],
            "bcSurrogateIds": [],
            "timelineId": None,
            "instanceType": "Activity",
        }
        for p in procedures
    ])

    # schedule timeline: one instance per visit, timed from Day 1
    timeline_id = ids("ScheduleTimeline")
    instances, timings = [], []
    for v in visits:
        acts = [a["id"] for a, p in zip(activities, procedures) if v["id"] in p.get("visit_ids", [])]
        instances.append({
            "id": ids("ScheduledActivityInstance"),
            "name": f"{v['id']} activities",
            "label": v["label"],
            "description": None,
            "encounterId": enc_by_visit[v["id"]]["id"],
            "epochId": epoch_by_name[v.get("period") or "Unspecified"]["id"],
            "activityIds": acts,
            "defaultConditionId": None,
            "timelineId": None,
            "timelineExitId": None,
            "instanceType": "ScheduledActivityInstance",
        })
    for i, inst in enumerate(instances):
        inst["defaultConditionId"] = instances[i + 1]["id"] if i + 1 < len(instances) else None
        enc = next(e for e in encounters if e["id"] == inst["encounterId"])
        enc["scheduledAtId"] = inst["id"]

    days = [study_day(v) for v in visits]
    anchor = next((i for i, d in enumerate(days) if d == 1), next((i for i, d in enumerate(days) if d is not None), None))
    if anchor is not None:
        for i, (v, d) in enumerate(zip(visits, days)):
            if d is None:
                continue
            offset = d - days[anchor]
            kind = FIXED_REFERENCE if i == anchor else (AFTER if offset >= 0 else BEFORE)
            lo, hi = v.get("window_minus_days"), v.get("window_plus_days")
            timings.append({
                "id": ids("Timing"),
                "name": f"{v['id']} timing",
                "label": f"Day {d}",
                "description": None,
                "type": _code(ids, kind),
                "value": _days(offset),
                "valueLabel": f"Day {d}",
                "relativeToFrom": _code(ids, (None, "Start to Start")),
                "relativeFromScheduledInstanceId": instances[i]["id"],
                "relativeToScheduledInstanceId": instances[anchor]["id"],
                "windowLower": f"-{_days(lo)}" if lo else None,
                "windowUpper": _days(hi) if hi else None,
                "windowLabel": f"-{lo or 0}/+{hi or 0} days" if (lo or hi) else None,
                "instanceType": "Timing",
            })
    timeline = {
        "id": timeline_id,
        "name": "Main timeline",
        "label": "Schedule of Activities",
        "description": "Read from the protocol's Schedule of Activities table",
        "mainTimeline": True,
        "entryCondition": "Participant has signed informed consent",
        "entryId": instances[0]["id"] if instances else None,
        "exits": [],
        "instances": instances,
        "timings": timings,
        "instanceType": "ScheduleTimeline",
    }

    # eligibility criteria
    criteria = []
    for kind, pair in (("inclusion", INCLUSION), ("exclusion", EXCLUSION)):
        for c in el.get(kind, []):
            label = f"{'I' if kind == 'inclusion' else 'E'}{c['number']}"
            criteria.append({
                "id": ids("EligibilityCriterion"),
                "name": label,
                "label": label,
                "description": c.get("category"),
                "text": c["text"],
                "dictionaryId": None,
                "category": _code(ids, pair),
                "identifier": c["number"],
                "contextId": None,
                "instanceType": "EligibilityCriterion",
            })
    _chain(criteria)

    def rng(lo: int | None, hi: int | None, unit: str) -> dict[str, Any] | None:
        if lo is None and hi is None:
            return None
        return {"id": ids("Range"), "minValue": lo, "maxValue": hi, "unit": _code(ids, (None, unit)), "isApproximate": False, "instanceType": "Range"}

    population = {
        "id": ids("StudyDesignPopulation"),
        "name": "Study population",
        "label": ov.get("indication"),
        "description": f"Participants with {ov.get('indication')}" if ov.get("indication") else None,
        "includesHealthySubjects": False,
        "plannedEnrollmentNumber": rng(ov.get("planned_enrollment"), ov.get("planned_enrollment"), "Participants"),
        "plannedCompletionNumber": None,
        "plannedAge": rng(el.get("min_age_years"), el.get("max_age_years"), "Years"),
        "plannedSex": [_code(ids, (None, SEX.get(el.get("sex", "all"), "Male and Female")))],
        "criterionIds": [c["id"] for c in criteria],
        "cohorts": [],
        "instanceType": "StudyDesignPopulation",
    }

    # objectives: the protocol's objective wording isn't extracted, so each level holds its endpoints
    def objective(level: tuple[str, str], ep_level: tuple[str, str], endpoints: list[str]) -> dict[str, Any] | None:
        if not endpoints:
            return None
        return {
            "id": ids("Objective"),
            "name": level[1],
            "label": level[1],
            "description": "Objective text not extracted; holds the endpoints at this level.",
            "text": None,
            "dictionaryId": None,
            "level": _code(ids, level),
            "endpoints": [
                {"id": ids("Endpoint"), "name": f"{ep_level[1]} {i + 1}", "label": None, "description": None, "text": t,
                 "dictionaryId": None, "purpose": "Efficacy" if ep_level == PRIMARY_ENDPOINT else "", "level": _code(ids, ep_level),
                 "instanceType": "Endpoint"}
                for i, t in enumerate(endpoints)
            ],
            "instanceType": "Objective",
        }

    objectives = [o for o in (
        objective(PRIMARY_OBJECTIVE, PRIMARY_ENDPOINT, ov.get("primary_endpoints", [])),
        objective(SECONDARY_OBJECTIVE, SECONDARY_ENDPOINT, ov.get("secondary_endpoints", [])),
    ) if o]

    design = {
        "id": ids("InterventionalStudyDesign"),
        "name": "Study design",
        "label": None,
        "description": (ov.get("design") or {}).get("summary"),
        "studyType": _code(ids, INTERVENTIONAL),
        "studyPhase": _alias(ids, PHASES.get(ov.get("phase", "Not stated"), PHASES["Not stated"])),
        "therapeuticAreas": [],
        "characteristics": [_code(ids, (None, "Randomized"))] if (ov.get("design") or {}).get("randomized") else [],
        "blindingSchema": _alias(ids, BLINDING.get((ov.get("design") or {}).get("blinding", "not stated"), BLINDING["not stated"])),
        "rationale": "",
        "model": _code(ids, (None, "Parallel Study") if "parallel" in ((ov.get("design") or {}).get("summary") or "").lower() else (None, "Not Stated")),
        "arms": arms,
        "studyCells": [],
        "epochs": epochs,
        "elements": [],
        "encounters": encounters,
        "activities": activities,
        "scheduleTimelines": [timeline],
        "population": population,
        "objectives": objectives,
        "estimands": [],
        "studyInterventionIds": [],
        "analysisPopulations": [],
        "instanceType": "InterventionalStudyDesign",
    }

    identifiers = []
    sponsor = ov.get("sponsor") or "Sponsor"
    if ov.get("protocol_number"):
        identifiers.append({"id": ids("StudyIdentifier"), "text": ov["protocol_number"],
                            "scopeId": "Organization_1", "instanceType": "StudyIdentifier"})
    nct = r.get("id", "") if re.fullmatch(r"NCT\d{8}", r.get("id", "")) else None
    if nct:
        identifiers.append({"id": ids("StudyIdentifier"), "text": nct, "scopeId": "Organization_2", "instanceType": "StudyIdentifier"})
    organizations = [{"id": "Organization_1", "name": sponsor, "label": sponsor, "type": _code(ids, (None, "Clinical Study Sponsor")),
                      "identifierScheme": "", "identifier": "", "legalAddress": None, "managedSites": [], "instanceType": "Organization"}]
    if nct:
        organizations.append({"id": "Organization_2", "name": "ClinicalTrials.gov", "label": "ClinicalTrials.gov",
                              "type": _code(ids, (None, "Clinical Study Registry")), "identifierScheme": "", "identifier": "",
                              "legalAddress": None, "managedSites": [], "instanceType": "Organization"})

    version = {
        "id": ids("StudyVersion"),
        "versionIdentifier": "1",
        "rationale": "Generated from the protocol PDF by Protocol2Study",
        "titles": [{"id": ids("StudyTitle"), "text": ov.get("title", ""), "type": _code(ids, OFFICIAL_TITLE), "instanceType": "StudyTitle"}],
        "studyIdentifiers": identifiers,
        "organizations": organizations,
        "studyDesigns": [design],
        "eligibilityCriteria": criteria,
        "dateValues": [],
        "amendments": [],
        "instanceType": "StudyVersion",
    }
    return {
        "study": {"id": ids("Study"), "name": ov.get("protocol_number") or r.get("id"), "label": ov.get("title"),
                  "description": None, "versions": [version], "documentedBy": [], "instanceType": "Study"},
        "usdmVersion": USDM_VERSION,
        "systemName": "Protocol2Study",
        "systemVersion": "0.1.0",
    }
