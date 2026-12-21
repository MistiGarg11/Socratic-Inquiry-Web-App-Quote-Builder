"""Regression tests for semantic project_goal & product_scope extraction and validation."""
import json
import pytest

import app as flask_app
import ai_layer
import checker
import llm

ENCLOSURE_DESC = (
    "I want a custom aluminium enclosure for an electronic circuit board, "
    "measuring 150 x 100 x 50 mm with 2 mm sheet thickness, in a quantity of 5 units, "
    "IP65 rated, and required within 6 weeks."
)
ENCLOSURE_ALT = (
    "Design and manufacture an aluminium electronics enclosure, "
    "150 x 100 x 50 mm, 2 mm thick, 5 units, IP65, six-week deadline."
)
PURIFIER_DESC = (
    "I want to develop a compact air purifier for an office environment "
    "with HEPA filtration and a target airflow of 300 m3/h."
)
ROBOT_DESC = (
    "We need a custom robotic arm for picking and placing small components on an assembly line."
)
VAGUE_DESC = "I want something made from metal."
OOS_DESC = "I need help designing a social media marketing campaign."


def _field_map(result):
    out = {}
    for x in result["found"]:
        out[x["field"]] = ("found", x["evidence"], x["source"])
    for x in result["partial"]:
        out[x["field"]] = ("partial", x["evidence"], x["source"])
    for f in result["missing"]:
        out[f] = ("missing", None, None)
    return out


# ------------------------------------------------------------------ Quality validator
@pytest.mark.parametrize("fid,bad", [
    ("project_goal", ""),
    ("project_goal", "   "),
    ("project_goal", "want"),
    ("project_goal", "need to build"),
    ("project_goal", "design"),
    ("product_scope", ""),
    ("product_scope", "enclosure"),
    ("product_scope", "machine"),
    ("product_scope", "design"),
    ("product_scope", "custom enclosure"),
])
def test_is_low_info_evidence_rejects_trivial(fid, bad):
    assert checker.is_low_info_evidence(fid, bad) is True


def test_is_low_info_evidence_accepts_meaningful():
    assert checker.is_low_info_evidence(
        "project_goal",
        "Design and manufacture a custom aluminium enclosure to protect an electronic circuit board.",
    ) is False
    assert checker.is_low_info_evidence(
        "product_scope",
        "Mechanical design and fabrication of an IP65-rated aluminium electronics enclosure.",
    ) is False


# ------------------------------------------------------------------ Offline / deterministic scenarios
def test_enclosure_offline_semantic_extraction():
    res = checker.evaluate({"description": ENCLOSURE_DESC, "service_type": "mechanical_design"})
    fm = _field_map(res)
    goal_status, goal_ev, goal_src = fm["project_goal"]
    scope_status, scope_ev, scope_src = fm["product_scope"]
    assert goal_status == "found" and goal_src == "semantic"
    assert goal_ev.lower() != "want"
    assert "aluminium enclosure" in goal_ev.lower()
    assert "circuit board" in goal_ev.lower()

    assert scope_status == "found" and scope_src == "semantic"
    assert scope_ev.lower() != "enclosure"
    assert "mechanical design" in scope_ev.lower()
    assert "ip65" in scope_ev.lower()

    # Material without alloy/grade must remain partial (needs specific grade).
    assert fm["material"][0] == "partial"
    assert fm["dimensions"][0] == "found"
    assert fm["quantity"][0] == "found"
    assert fm["deadline"][0] == "found"
    assert fm["ip_rating"][0] == "found"


def test_enclosure_alt_offline():
    res = checker.evaluate({"description": ENCLOSURE_ALT, "service_type": "mechanical_design"})
    fm = _field_map(res)
    assert fm["project_goal"][0] == "found"
    assert not checker.is_low_info_evidence("project_goal", fm["project_goal"][1])
    assert fm["product_scope"][0] == "found"
    assert not checker.is_low_info_evidence("product_scope", fm["product_scope"][1])
    assert "ip65" in fm["product_scope"][1].lower()


def test_air_purifier_offline():
    res = checker.evaluate({"description": PURIFIER_DESC, "service_type": "mechanical_design"})
    fm = _field_map(res)
    assert fm["project_goal"][0] == "found"
    assert "air purifier" in fm["project_goal"][1].lower()
    assert fm["product_scope"][0] == "found"
    assert "air purifier" in fm["product_scope"][1].lower()


def test_robotic_arm_offline():
    res = checker.evaluate({"description": ROBOT_DESC, "service_type": "mechanical_design"})
    fm = _field_map(res)
    assert fm["project_goal"][0] == "found"
    assert "robotic arm" in fm["project_goal"][1].lower()
    assert fm["product_scope"][0] == "found"
    assert "robotic arm" in fm["product_scope"][1].lower()


def test_vague_inquiry_does_not_fabricate_goal_or_scope():
    res = checker.evaluate({"description": VAGUE_DESC, "service_type": "mechanical_design"})
    fm = _field_map(res)
    assert fm["project_goal"][0] != "found"
    assert fm["product_scope"][0] != "found"


def test_out_of_scope_marketing():
    res = checker.evaluate({"description": OOS_DESC})
    assert res["verdict"] == "out_of_scope"


# ------------------------------------------------------------------ Material guard
def test_material_generic_phrase_cannot_overwrite_partial():
    ai_ev = {"material": {"status": "found", "evidence": "custom aluminium enclosure"}}
    res = checker.evaluate({"description": ENCLOSURE_DESC, "service_type": "mechanical_design"}, ai_evidence=ai_ev)
    fm = _field_map(res)
    assert fm["material"][0] == "partial"
    assert fm["material"][1] == "aluminium"


def test_material_specific_grade_can_upgrade_partial():
    desc = ENCLOSURE_DESC.replace("aluminium", "aluminium 6061")
    ai_ev = {"material": {"status": "found", "evidence": "aluminium 6061"}}
    res = checker.evaluate({"description": desc, "service_type": "mechanical_design"}, ai_evidence=ai_ev)
    fm = _field_map(res)
    assert fm["material"][0] == "found"
    assert "6061" in fm["material"][1]


# ------------------------------------------------------------------ Mocked Groq semantic extraction
def test_extract_semantic_fields_valid(monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    payload = {
        "project_goal": "Design and manufacture a custom aluminium enclosure to protect an electronic circuit board.",
        "product_scope": "Mechanical design and fabrication of an IP65-rated aluminium electronics enclosure.",
    }
    monkeypatch.setattr(llm, "complete", lambda system, user: json.dumps(payload))
    sem, reason = ai_layer.extract_semantic_fields(ENCLOSURE_DESC, {}, "mechanical_design", flask_app.CFG)
    assert reason is None
    assert sem["project_goal"] == payload["project_goal"]
    assert sem["product_scope"] == payload["product_scope"]


@pytest.mark.parametrize("raw_reply", [
    "",
    "not valid json at all",
    json.dumps({}),
    json.dumps({"project_goal": "want", "product_scope": "enclosure"}),
    json.dumps({"project_goal": "", "product_scope": "machine"}),
    json.dumps({"project_goal": "Design a bakery website", "product_scope": "Social media campaign"}),
])
def test_extract_semantic_fields_rejects_bad_replies(monkeypatch, raw_reply):
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda system, user: raw_reply)
    sem, reason = ai_layer.extract_semantic_fields(ENCLOSURE_DESC, {}, "mechanical_design", flask_app.CFG)
    assert sem == {}
    assert reason is not None


def test_extract_semantic_fields_handles_timeout_and_unavailable(monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda: True)

    def raise_timeout(system, user):
        raise llm.LLMError("network error: TimeoutError")

    monkeypatch.setattr(llm, "complete", raise_timeout)
    sem, reason = ai_layer.extract_semantic_fields(ENCLOSURE_DESC, {}, "mechanical_design", flask_app.CFG)
    assert sem == {}
    assert "TimeoutError" in reason

    monkeypatch.setattr(llm, "is_configured", lambda: False)
    sem2, reason2 = ai_layer.extract_semantic_fields(ENCLOSURE_DESC, {}, "mechanical_design", flask_app.CFG)
    assert sem2 == {}
    assert "offline" in reason2.lower() or "no api key" in reason2.lower()


# ------------------------------------------------------------------ Flask API integration (AI fallback)
def test_api_inquiry_enclosure_with_generic_ai_falls_back_to_semantic(monkeypatch):
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(llm, "model_name", lambda: "mock-model")

    def fake_complete(system, user):
        if "project_goal" in system:
            # Simulate weak LLM output that must be rejected
            return json.dumps({"project_goal": "want", "product_scope": "enclosure"})
        if "Candidate checklist fields" in user:
            return json.dumps({"evidence": {"material": {"status": "found", "evidence": "custom aluminium enclosure"}}})
        if "Questions to order" in user:
            return json.dumps({"order": []})
        if "Draft AI wording" in user:
            return json.dumps({"flagged_fields": [], "summary_ok": True})
        return json.dumps({"summary": "", "questions": [], "quote_note": ""})

    monkeypatch.setattr(llm, "complete", fake_complete)
    client = flask_app.app.test_client()
    r = client.post("/api/inquiry", json={
        "service_type": "mechanical_design",
        "description": ENCLOSURE_DESC,
        "use_ai": True,
    })
    assert r.status_code == 200
    data = r.get_json()
    fm = _field_map(data)
    assert fm["project_goal"][0] == "found" and fm["project_goal"][1].lower() != "want"
    assert fm["product_scope"][0] == "found" and fm["product_scope"][1].lower() != "enclosure"
    assert fm["material"][0] == "partial"
