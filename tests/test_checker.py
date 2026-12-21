import pytest
from checker import evaluate, load_config, word_match, normalize

CFG = load_config()

COMPLETE_FEA = {
    "service_type": "fea_simulation",
    "description": ("We need a static stress analysis of our welded S235 steel frame to check it against a "
                    "safety factor of 2. The frame carries 5 kN per leg, is fixed to the floor with bolts, "
                    "and we have STEP CAD files. We need the results by 15 March 2027 per ISO 5817 quality level B."),
}

def kinds(r): return {q["kind"] for q in r["questions"]}

def test_complete_inquiry_is_complete():
    r = evaluate(COMPLETE_FEA, CFG)
    assert r["verdict"] == "complete", r
    assert r["score_pct"] == 100

def test_ambiguous_inquiry_gets_questions():
    r = evaluate({"service_type": "fea_simulation",
                  "description": "We need a strong welded steel frame checked ASAP."}, CFG)
    assert r["verdict"] == "ambiguous"
    assert "strong" in r["vague_terms"] and "asap" in r["vague_terms"]
    assert 0 < len(r["questions"]) <= CFG["max_questions_per_round"]

def test_out_of_scope_inquiry():
    r = evaluate({"description": "Please build us a new website with a logo and SEO."}, CFG)
    assert r["verdict"] == "out_of_scope"

def test_out_of_scope_word_with_engineering_context_is_not_out_of_scope():
    r = evaluate({"description": "Design a steel housing for the server rack of our website hosting company."}, CFG)
    assert r["verdict"] != "out_of_scope"

def test_too_short_is_ambiguous():
    r = evaluate({"service_type": "mechanical_design", "description": "need help"}, CFG)
    assert r["verdict"] == "ambiguous"
    assert any("too short" in x for x in r["reasons"])

def test_empty_input_does_not_crash():
    r = evaluate({}, CFG)
    assert r["verdict"] == "ambiguous"
    assert r["questions"][0]["field"] == "service_type"

def test_word_boundary_ce_not_inside_service():
    assert not word_match(normalize("better service for customers"), "ce")
    assert word_match(normalize("we need CE marking"), "ce")

def test_vague_word_boundary():
    r = evaluate({"service_type": "mechanical_design", "description": "standardised parts for a robot arm bracket"}, CFG)
    assert "standard" not in r["vague_terms"]

def test_weld_rule_adds_requirement():
    r = evaluate({"service_type": "mechanical_design",
                  "description": "Design a welded bracket for our conveyor in steel."}, CFG)
    assert any(t["rule"] == "R1" for t in r["rules_triggered"])
    assert "weld_standard" in r["missing"]

def test_service_inferred_from_text():
    r = evaluate({"description": "We want an FEA stress analysis of a motor mount."}, CFG)
    assert r["service_type"] == "fea_simulation" and r["service_inferred"]

def test_mixed_service_inferred():
    r = evaluate({"description": "Design a sensor holder, run FEA on it and 3D print a prototype."}, CFG)
    assert r["service_type"] == "mixed"

def test_tickbox_counts_as_answer():
    r = evaluate({"service_type": "prototyping", "description": "Prototype of a pump part in plastic.",
                  "tickboxes": {"existing_cad": ["3D CAD (STEP)"]}}, CFG)
    assert any(f["field"] == "existing_cad" and f["source"] == "tickbox" for f in r["found"])

def test_unsure_tickbox_is_partial():
    r = evaluate({"service_type": "testing_validation", "description": "Tensile test of welded joints.",
                  "tickboxes": {"specimen_supply": ["Not sure"]}}, CFG)
    assert any(p["field"] == "specimen_supply" for p in r["partial"])

def test_generic_material_is_partial_and_asks_followup():
    r = evaluate({"service_type": "prototyping", "description": "Prototype of a bracket made of steel please."}, CFG)
    assert any(p["field"] == "material" for p in r["partial"])
    assert any(q["field"] == "material" and q["kind"] == "partial" for q in r["questions"])

def test_specific_grade_is_found():
    r = evaluate({"service_type": "prototyping", "description": "Prototype of a bracket in S235 steel."}, CFG)
    assert any(f["field"] == "material" for f in r["found"])

def test_deadline_keyword_alone_is_partial_but_date_is_found():
    a = evaluate({"service_type": "prototyping", "description": "Prototype bracket, the deadline is tight for us."}, CFG)
    b = evaluate({"service_type": "prototyping", "description": "Prototype bracket needed within 6 weeks please."}, CFG)
    assert any(p["field"] == "deadline" for p in a["partial"])
    assert any(f["field"] == "deadline" for f in b["found"])

def test_recommended_questions_only_when_required_complete():
    r = evaluate({"service_type": "fea_simulation", "description": "Stress analysis please."}, CFG)
    assert "recommended" not in kinds(r)

def test_max_questions_cap():
    r = evaluate({"service_type": "fea_simulation", "description": "Please check my strong cheap lightweight welded part ASAP."}, CFG)
    assert len(r["questions"]) <= 4

def test_score_range():
    for text in ["", "steel", COMPLETE_FEA["description"]]:
        assert 0 <= evaluate({"service_type": "fea_simulation", "description": text}, CFG)["score_pct"] <= 100

def test_questions_ranked_by_importance():
    r = evaluate({"service_type": "fea_simulation", "description": "Stress analysis of a steel part for our machine."}, CFG)
    weights = [CFG["fields"][q["field"]]["weight"] for q in r["questions"] if q["kind"] == "missing"]
    assert weights == sorted(weights, reverse=True)
