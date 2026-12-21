"""Tests for the five-agent pipeline, contradiction detection, dynamic pricing, and demo scenarios."""
import json
from datetime import date, timedelta

import pytest

import agents
import ai_layer
import app as app_module
import checker
import engineering_analysis
import llm
import matcher
import pricing


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_DISABLED", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("EXTERNAL_SEARCH_DISABLED", raising=False)
    monkeypatch.delenv("GIZ_TAX_RATE", raising=False)

    def no_network(*a, **k):
        raise AssertionError("real network call attempted")
    monkeypatch.setattr(llm, "_post", no_network)
    monkeypatch.setattr(pricing, "_tavily_post", no_network)


@pytest.fixture
def client():
    return app_module.app.test_client()


# ---------- A1: intent & grounded evidence ----------
def test_ai_evidence_accepts_verbatim_and_rejects_hallucination(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    desc = "We need a custom bracket to mount a servo unit by end of June 2027"
    reply = json.dumps({
        "evidence": {
            "deadline": {"status": "found", "evidence": "end of June 2027"},
            "load": {"status": "found", "evidence": "50 kN"},  # hallucinated: NOT in desc
        }
    })
    monkeypatch.setattr(llm, "complete", lambda s, u, timeout=20: reply)
    ev, reason = ai_layer.extract_evidence(desc, {}, ["deadline", "load"], app_module.CFG)
    assert reason is None
    assert "deadline" in ev and ev["deadline"]["evidence"] == "end of June 2027"
    assert "load" not in ev


def test_ai_suggest_service_handles_unstructured_input(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    reply = json.dumps({"service_type": "prototyping", "intent": "air_purifier_proto", "confidence": 0.88})
    monkeypatch.setattr(llm, "complete", lambda s, u, timeout=20: reply)
    svc, reason = ai_layer.suggest_service("I want to build an air purifier for a 30 m2 room.", {}, app_module.CFG)
    assert svc == "prototyping" and reason is None


def test_five_agent_pipeline_returns_trace_and_state(client):
    r = client.post("/api/inquiry", json={
        "description": "I want a custom aluminium enclosure for an electronic circuit board.",
        "round": 1,
    })
    d = r.get_json()
    assert r.status_code == 200
    assert [a["agent"] for a in d["agents"]] == ["A1", "A3", "A2", "A4", "A5"]
    assert d["conversation_state"]["round"] == 1
    assert "missing_information" in d["conversation_state"]


def test_round_3_hands_off_to_human_engineer(client):
    d = client.post("/api/inquiry", json={
        "service_type": "mechanical_design",
        "description": "I need a metal component for my project.",
        "round": 3,
    }).get_json()
    assert d["handoff"] is True
    assert d["route"] == "handoff_to_engineer"
    assert d["questions"] == []
    assert d["handoff_message"]


def test_order_questions_respects_tier_boundary():
    pool = [
        {"field": "material", "kind": "missing", "text": "M?", "reason": "r"},
        {"field": "load", "kind": "missing", "text": "L?", "reason": "r"},
        {"field": "budget", "kind": "recommended", "text": "B?", "reason": "r"},
    ]
    ordered = agents._select(pool, ["budget", "load", "material"])
    assert [q["field"] for q in ordered] == ["load", "material", "budget"]


def test_rule_audit_reverts_hallucinated_standard_and_price():
    result = {"questions": [
        {"field": "material", "text": "Should we use ISO 99999 steel?", "template_text": "Which material?", "ai_reworded": True},
        {"field": "load", "text": "Is 500 EUR okay for the load check?", "template_text": "What load?", "ai_reworded": True},
    ]}
    enhanced = {
        "summary": "Custom part.",
        "template_summary": "Template.",
        "quote_note": "Note.",
        "template_quote_note": "Template note.",
        "ai": {"used": {"summary": True, "questions": True, "quote_note": False}},
    }
    findings = ai_layer.rule_audit(result, enhanced, "simple steel bracket", cap=4)
    assert len(findings) == 2
    assert all(not q["ai_reworded"] and q["text"] == q["template_text"] for q in result["questions"])


# ---------- contradictions ----------
def test_contradictory_material_is_flagged():
    r = checker.evaluate({
        "service_type": "mechanical_design",
        "description": "Bracket for conveyor machine, no steel allowed, made from S235 steel, 5 kN, 10 units, January 2027",
    }, app_module.CFG)
    assert r["contradictions"]
    assert r["verdict"] == "ambiguous"


def test_contradictory_environment_is_flagged():
    r = checker.evaluate({
        "service_type": "mechanical_design",
        "description": "Sensor housing for indoor only operation mounted on a wall",
        "tickboxes": {"application_environment": ["Outdoor"]},
    }, app_module.CFG)
    assert any("environment" in c["fields"][0] for c in r["contradictions"])


# ---------- dynamic pricing & labour rates ----------
def test_existing_component_price_retrieved_from_cache():
    rec = pricing.lookup_component_price("HEPA H13 Filter Cartridge", allow_external=False)
    assert rec["cache_hit"] is True
    assert rec["component_id"] == "COMP001"
    assert rec["unit_price"] == 42.0
    assert rec["is_synthetic"] is True


def test_missing_component_triggers_mocked_external_retrieval(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-tavily")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")
    monkeypatch.setattr(pricing, "_tavily_post", lambda q, timeout=10: {
        "results": [{"url": "https://supplier.example.com/p/motor-x", "title": "Motor X", "content": "Unit price 185 EUR"}]
    })
    monkeypatch.setattr(llm, "complete", lambda s, u, timeout=15: json.dumps({
        "unit_price": 185.0,
        "currency": "EUR",
        "supplier": "Example Industrial Supplier",
        "manufacturer": "ExampleMotor",
        "source_url": "https://supplier.example.com/p/motor-x",
        "is_generic_snippet": False,
    }))
    rec = pricing.lookup_component_price("Custom Planetary Gearmotor Z999", allow_external=True)
    assert rec["cache_hit"] is False
    assert rec["source_type"] == "external_tavily"
    assert rec["verification_status"] == "pending"
    assert rec["unit_price"] == 185.0


def test_invalid_supplier_result_is_rejected():
    ok, reason = pricing.validate_supplier_candidate({
        "unit_price": -10, "currency": "EUR", "supplier": "BadCo", "source_url": "not-a-url"
    })
    assert ok is False and reason
    ok2, reason2 = pricing.validate_supplier_candidate({
        "unit_price": 25.0, "currency": "EUR", "supplier": "Blog", "source_url": "https://blog.example.com/post",
        "is_generic_snippet": True,
    })
    assert ok2 is False and "generic" in reason2


def test_missing_labour_rate_is_flagged():
    rate = pricing.get_labour_rate("quantum_propulsion_engineering")
    assert rate["missing_rate"] is True
    assert rate["rate_eur_per_hour"] is None
    assert rate["warning"]


def test_expired_price_is_ignored_in_cache():
    past = (date.today() - timedelta(days=5)).isoformat()
    assert pricing.is_expired({"valid_until": past}) is True
    future = (date.today() + timedelta(days=5)).isoformat()
    assert pricing.is_expired({"valid_until": future}) is False


def test_external_search_failure_falls_back_gracefully(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-tavily")

    def boom(q, timeout=10):
        raise OSError("network down")
    monkeypatch.setattr(pricing, "_tavily_post", boom)
    rec = pricing.lookup_component_price("Unseen Special Valve V777", allow_external=True)
    assert rec["unit_price"] is None
    assert rec["verification_status"] == "unavailable"


def test_deterministic_cost_totals_with_and_without_tax():
    no_tax = pricing.calculate_totals(1000.0, 250.5, tax_rate=None)
    assert no_tax["subtotal_eur"] == 1250.5
    assert no_tax["tax_amount_eur"] is None
    assert no_tax["total_with_tax_eur"] is None

    with_tax = pricing.calculate_totals(1000.0, 250.0, tax_rate=0.19)
    assert with_tax["subtotal_eur"] == 1250.0
    assert with_tax["tax_amount_eur"] == 237.5
    assert with_tax["total_with_tax_eur"] == 1487.5


def test_pricing_endpoint_exposes_synthetic_labour_rates(client):
    d = client.get("/api/pricing").get_json()
    assert "mechanical_engineering" in d["labour_rates"]
    assert d["labour_rates"]["mechanical_engineering"]["is_synthetic"] is True
    assert d["currency"] == "EUR"


# ---------- demo scenarios A, B, C ----------
def test_scenario_a_aluminium_enclosure(client):
    d = client.post("/api/inquiry", json={
        "description": "I want a custom aluminium enclosure for an electronic circuit board, 150 x 100 x 50 mm, 5 units, IP65, 6 weeks."
    }).get_json()
    assert d["service_type"] == "mechanical_design"
    assert d["draft"]["bom"]["components"]
    assert d["draft"]["tasks"] and d["draft"]["tasks"][0]["task_id"] == "T01"
    assert d["draft"]["cost_breakdown"]["labour_subtotal_eur"] >= 0


def test_scenario_b_air_purifier_proposes_preliminary_bom(client):
    d = client.post("/api/inquiry", json={
        "description": "I want to build an air purifier for a 30 square metre room with HEPA H13 filtration."
    }).get_json()
    assert d["verdict"] == "ambiguous"
    assert d["draft"]["band"] == "custom"
    assert d["draft"]["price_eur"] is None
    assert len(d["draft"]["bom"]["components"]) >= 5


def test_scenario_c_custom_robotic_system_flagged_for_review(client):
    d = client.post("/api/inquiry", json={
        "description": "I want to develop a custom robotic system with a specialised mechanical structure."
    }).get_json()
    assert d["draft"]["band"] == "custom"
    assert d["draft"]["needs_review"] is True
    assert d["draft"]["price_eur"] is None
    assert any("Low similarity" in f for f in d["draft"]["human_review_flags"])


def test_csv_includes_enriched_task_columns():
    idx = matcher.QuoteIndex(matcher.load_quotes())
    d = matcher.build_draft("Static stress analysis of welded steel frame under machine load", "fea_simulation", idx, app_module.THRESHOLDS)
    d = engineering_analysis.enrich_draft(d, "Static stress analysis of welded steel frame under machine load")
    csv = matcher.draft_to_csv(d)
    assert csv.startswith("task,hours,source_quote,type,category,discipline,dependencies,status")
    assert "TOTAL" in csv
