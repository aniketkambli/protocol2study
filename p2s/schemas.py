"""JSON schemas for Claude's structured outputs. Every extracted value carries the page and a
short verbatim quote it came from, so a reviewer can check it against the PDF."""

from __future__ import annotations

from typing import Any


def obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


STR = {"type": "string"}
NSTR = {"type": ["string", "null"]}
NINT = {"type": ["integer", "null"]}
EVIDENCE = obj({"page": {"type": "integer"}, "quote": {"type": "string", "description": "Verbatim text from that page, 5-25 words."}})

OVERVIEW = obj(
    {
        "title": STR,
        "protocol_number": NSTR,
        "sponsor": NSTR,
        "phase": {"type": "string", "enum": ["Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3", "Phase 4", "Not stated"]},
        "indication": STR,
        "design": obj(
            {
                "randomized": {"type": ["boolean", "null"]},
                "blinding": {"type": "string", "enum": ["open-label", "single-blind", "double-blind", "triple-blind", "not stated"]},
                "control": NSTR,
                "summary": {"type": "string", "description": "One sentence describing the design."},
            }
        ),
        "arms": {
            "type": "array",
            "items": obj({"name": STR, "role": {"type": "string", "enum": ["experimental", "active comparator", "placebo comparator", "other"]}, "intervention": STR}),
        },
        "planned_enrollment": NINT,
        "primary_endpoints": {"type": "array", "items": STR},
        "secondary_endpoints": {"type": "array", "items": STR},
        "treatment_duration": NSTR,
        "evidence": {
            "type": "array",
            "description": "One entry per field above that you filled: the field name and where it came from.",
            "items": obj({"field": STR, "page": {"type": "integer"}, "quote": STR}),
        },
    }
)

CRITERION = obj(
    {
        "number": {"type": "string", "description": "The criterion's label in the protocol, e.g. '3' or '5a'."},
        "text": {"type": "string", "description": "The full criterion, verbatim, sub-bullets joined."},
        "category": {"type": "string", "enum": ["demographic", "diagnosis", "laboratory", "medical history", "medication", "reproductive", "consent", "other"]},
        "rule": {
            "anyOf": [
                {"type": "null"},
                obj(
                    {
                        "parameter": {"type": "string", "description": "e.g. age, BMI, HbA1c, eGFR, weight"},
                        "operator": {"type": "string", "enum": [">=", ">", "<=", "<", "=", "between"]},
                        "value": {"type": "number"},
                        "value_max": {"type": ["number", "null"], "description": "Upper bound when operator is 'between'."},
                        "unit": NSTR,
                    }
                ),
            ],
            "description": "A machine-checkable rule when the criterion has one numeric threshold; null otherwise.",
        },
        "page": {"type": "integer"},
    }
)

ELIGIBILITY = obj(
    {
        "inclusion": {"type": "array", "items": CRITERION},
        "exclusion": {"type": "array", "items": CRITERION},
        "min_age_years": NINT,
        "max_age_years": NINT,
        "sex": {"type": "string", "enum": ["all", "female", "male"]},
    }
)

SOA = obj(
    {
        "visits": {
            "type": "array",
            "description": "Every column of the schedule, left to right, across all pages.",
            "items": obj(
                {
                    "id": {"type": "string", "description": "Short unique id, e.g. V1, V2, ET, FU1."},
                    "label": {"type": "string", "description": "Column header as printed."},
                    "period": {"type": "string", "description": "e.g. Screening, Treatment, Follow-up."},
                    "day": {"type": ["integer", "null"], "description": "Study day relative to Day 1 (first dose); negative for screening; null if not given."},
                    "week": {"type": ["number", "null"]},
                    "window_minus_days": NINT,
                    "window_plus_days": NINT,
                    "page": {"type": "integer"},
                }
            ),
        },
        "procedures": {
            "type": "array",
            "description": "Every row of the schedule.",
            "items": obj(
                {
                    "name": STR,
                    "category": {"type": "string", "enum": ["eligibility", "safety", "efficacy", "laboratory", "pharmacokinetics", "dosing", "patient-reported", "other"]},
                    "visit_ids": {"type": "array", "items": STR, "description": "Ids of visits where this row has a mark."},
                    "footnote": NSTR,
                }
            ),
        },
        "notes": {"type": "array", "items": STR, "description": "Anything ambiguous you could not resolve, for the reviewer."},
    }
)
