from p2s.evaluate import match_rate, registry_age, registry_criteria, registry_phase
from p2s.validate import validate


def base():
    return {
        "overview": {"phase": "Phase 3", "arms": [{"name": "A"}], "primary_endpoints": ["HbA1c change"], "evidence": [
            {"field": f, "page": 1, "quote": "q"} for f in ("title", "phase", "arms", "primary_endpoints")]},
        "eligibility": {"inclusion": [{"number": "1", "rule": None}], "exclusion": [{"number": "1", "rule": None}], "min_age_years": 18, "max_age_years": None},
        "soa": {"visits": [], "procedures": [], "notes": []},
    }


def test_clean_extraction_only_flags_missing_soa():
    r = base()
    r["soa"]["visits"] = [{"id": "V1", "day": 1, "window_minus_days": 0, "window_plus_days": 0}, {"id": "V2", "day": 15, "window_minus_days": 3, "window_plus_days": 3}]
    r["soa"]["procedures"] = [{"name": "Vitals", "visit_ids": ["V1", "V2"]}]
    assert validate(r) == []


def test_unknown_visit_and_overlapping_windows():
    r = base()
    r["soa"]["visits"] = [{"id": "V1", "day": 1, "window_minus_days": 0, "window_plus_days": 5}, {"id": "V2", "day": 4, "window_minus_days": 2, "window_plus_days": 2}]
    r["soa"]["procedures"] = [{"name": "ECG", "visit_ids": ["V1", "V9"]}]
    msgs = [i["message"] for i in validate(r)]
    assert any("V9" in m for m in msgs)
    assert any("overlap" in m for m in msgs)


def test_registry_helpers():
    assert registry_phase(["PHASE2", "PHASE3"]) == "Phase 2/3"
    assert registry_age("18 Years") == 18
    inc, exc = registry_criteria("Inclusion Criteria:\n\n* Age 18 years or older at screening\n* BMI of 30 or more\n\nExclusion Criteria:\n\n* Type 1 diabetes mellitus diagnosis")
    assert len(inc) == 2 and len(exc) == 1
    rate, missed = match_rate(inc, ["Participant must be 18 years of age or older at the time of screening"])
    assert rate == 0.5 and missed == ["BMI of 30 or more"]
