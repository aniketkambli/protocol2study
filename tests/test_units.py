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


def test_find_page_moves_quote_to_following_page():
    from p2s.locate import clean, find_page

    pages = ["Inclusion criteria\n1. Adults aged 18 or older", "2. Willing and able to comply with the\nstudy protocol and procedures."]
    assert find_page(pages, 2, "Willing and able to comply with the study protocol") == 2
    assert find_page(pages, 1, "Willing and able to comply with the study protocol") == 2
    assert find_page(pages, 1, "Not in this document at all") is None
    assert clean("[Revision 01]The participant has migraine") == "The participant has migraine"
    assert find_page(["[Revision 01]\nThe participant has a history of migraine"], 1, "[Revision 01]The participant has a history of migraine") == 1


def test_usdm_export_links_schedule_and_criteria():
    import json
    from pathlib import Path

    from p2s.usdm import to_usdm

    for f in sorted(Path("data/extractions").glob("*.json")):
        r = json.loads(f.read_text())
        u = to_usdm(r)
        v = u["study"]["versions"][0]
        d = v["studyDesigns"][0]
        ids = [o["id"] for o in _walk(u) if isinstance(o, dict) and "id" in o]
        assert len(ids) == len(set(ids)), f"{f.stem}: duplicate ids"
        known = set(ids)
        tl = d["scheduleTimelines"][0]
        assert len(d["encounters"]) == len(r["soa"]["visits"]) and len(d["activities"]) == len(r["soa"]["procedures"])
        for inst in tl["instances"]:
            assert inst["encounterId"] in known and inst["epochId"] in known and set(inst["activityIds"]) <= known
        for t in tl["timings"]:
            assert t["relativeFromScheduledInstanceId"] in known and t["value"].startswith("P")
        assert len(v["eligibilityCriteria"]) == len(r["eligibility"]["inclusion"]) + len(r["eligibility"]["exclusion"])
        assert set(d["population"]["criterionIds"]) <= known
        json.dumps(u)


def _walk(o):
    yield o
    if isinstance(o, dict):
        for x in o.values():
            yield from _walk(x)
    elif isinstance(o, list):
        for x in o:
            yield from _walk(x)


def test_registry_check_flags_arm_count_and_matches_criteria():
    from p2s.evaluate import registry_check

    ext = {
        "overview": {"phase": "Phase 3", "arms": [{"name": "Drug"}, {"name": "Placebo"}], "primary_endpoints": ["Change in HbA1c at week 26"], "planned_enrollment": 300},
        "eligibility": {"min_age_years": 18, "max_age_years": None, "sex": "all",
                        "inclusion": [{"number": "1", "text": "Body mass index of 30 kg/m2 or more at screening"}], "exclusion": []},
    }
    reg = {"protocolSection": {
        "identificationModule": {"nctId": "NCT00000001"},
        "designModule": {"phases": ["PHASE3"], "enrollmentInfo": {"count": 310, "type": "ACTUAL"}},
        "armsInterventionsModule": {"armGroups": [{"label": "Drug low"}, {"label": "Drug high"}, {"label": "Placebo"}]},
        "outcomesModule": {"primaryOutcomes": [{"measure": "Change from baseline in HbA1c at week 26"}]},
        "eligibilityModule": {"minimumAge": "18 Years", "sex": "ALL",
                              "eligibilityCriteria": "Inclusion Criteria:\n\n* Body mass index of 30 kg/m2 or more\n* Stable weight for 3 months\n\nExclusion Criteria:\n\n* Type 1 diabetes diagnosis"},
    }}
    c = registry_check(ext, reg)
    status = {f["key"]: f["status"] for f in c["fields"]}
    assert status == {"phase": "match", "arms": "differs", "age": "match", "sex": "match", "planned_enrollment": "info", "primary_endpoints": "match"}
    assert c["criteria"]["inclusion.1"]["matched"]
    assert [m["text"] for m in c["missed"]] == ["Stable weight for 3 months", "Type 1 diabetes diagnosis"]


def test_mcp_tools_read_saved_extractions():
    import anyio
    from mcp.client import Client

    from p2s.mcp_server import server

    async def go():
        async with Client(server) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert {"list_studies", "get_eligibility", "get_schedule", "search_criteria", "check_against_registry", "export_usdm"} <= names
            studies = (await c.call_tool("list_studies", {})).structured_content["result"]
            assert len(studies) >= 6 and all(s["id"].startswith("NCT") for s in studies)
            el = (await c.call_tool("get_eligibility", {"study_id": "NCT04133909", "kind": "inclusion"})).structured_content
            assert el["inclusion"] and all("page" in c_ for c_ in el["inclusion"])
            hits = (await c.call_tool("search_criteria", {"query": "pregnant"})).structured_content["result"]
            assert hits and all("pregnan" in h["text"].lower() for h in hits)
            bad = await c.call_tool("get_study", {"study_id": "../secrets"})
            assert bad.is_error

    anyio.run(go)
