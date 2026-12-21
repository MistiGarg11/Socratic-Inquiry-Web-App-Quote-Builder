"""Tests for the review fixes: negation, question reasons, overlap guard, near-duplicate tasks."""
import pytest
import checker
import matcher

CFG = checker.load_config()
TH = CFG["similarity_thresholds"]
IDX = matcher.QuoteIndex(matcher.load_quotes())


def ev(text, service="mechanical_design", **kw):
    return checker.evaluate({"service_type": service, "description": text, **kw}, CFG)


# ---------- negation ----------
@pytest.mark.parametrize("text,start_word,expected", [
    ("we need no welding here", "welding", True),
    ("without any welding please", "welding", True),
    ("it is not made of steel", "steel", True),
    ("a welded frame", "welded", False),
    ("not strong enough steel", "steel", False),   # 'not' belongs to 'strong'
    ("no budget, steel bracket", "steel", False),   # comma ends the negated clause
])
def test_is_negated(text, start_word, expected):
    assert checker.is_negated(text, text.index(start_word)) is expected


def test_negated_weld_does_not_trigger_rule_r1():
    r = ev("Bracket for our machine, no welding, mounted on a rail, 5 kN load, 6 weeks")
    assert "R1" not in [t["rule"] for t in r["rules_triggered"]]


def test_positive_weld_still_triggers_rule_r1():
    r = ev("Bracket for our machine, welded joints, 5 kN load, 6 weeks")
    assert "R1" in [t["rule"] for t in r["rules_triggered"]]


def test_negated_material_counts_as_missing():
    r = ev("It is not a steel part but we need a bracket design for our machine in 6 weeks")
    assert "material" in r["missing"]


def test_not_strong_enough_steel_still_finds_steel():
    r = ev("not strong enough steel bracket redesign for our machine")
    assert "material" in [p["field"] for p in r["partial"]]


# ---------- reasons ----------
def test_every_question_has_a_reason():
    r = ev("We need a strong welded steel frame checked ASAP.", service="fea_simulation")
    assert r["questions"]
    assert all(q["reason"] for q in r["questions"])


def test_rule_added_field_reason_names_the_rule():
    text = ("Static strength FEA of a welded S235 steel frame, 5 kN load, STEP CAD available, "
            "fixed supports at the base, safety factor of 2, needed in 6 weeks")
    r = ev(text, service="fea_simulation")
    weld = [q for q in r["questions"] if q["field"] == "weld_standard"]
    assert weld, r["questions"]
    assert "R1" in weld[0]["reason"]


def test_service_question_has_reason():
    r = checker.evaluate({"description": "hello there how are you today friend"}, CFG)
    assert r["questions"][0]["reason"]


# ---------- overlap guard ----------
def test_false_friend_is_flagged_custom_without_price():
    d = matcher.build_draft("Design a hydraulic press cylinder with seals for 300 bar",
                            "mechanical_design", IDX, TH)
    assert d["band"] == "custom"
    assert d["price_eur"] is None and d["tasks"] == []
    assert any("generic words" in n for n in d["notes"])


@pytest.mark.parametrize("text,service,expected_id", [
    ("stress analysis of a welded steel frame", "fea_simulation", "Q004"),
    ("CE marking and risk assessment for our packaging machine", "documentation_compliance", "Q011"),
    ("vibration test for a control cabinet", "testing_validation", "Q010"),
    ("CNC machined aluminium valve prototype", "prototyping", "Q008"),
])
def test_guard_keeps_genuine_matches(text, service, expected_id):
    d = matcher.build_draft(text, service, IDX, TH)
    assert d["band"] == "confident" and d["matches"][0]["id"] == expected_id


def test_service_type_nudge_alone_does_not_count_as_distinctive():
    top = IDX.search("hello world nothing", "mechanical_design", k=1)[0]
    assert top["distinctive_terms"] == []


# ---------- near-duplicate tasks ----------
def test_near_duplicate_task_names_detected():
    seen = [matcher.task_tokens("Drawing package (DIN ISO 128)")]
    assert matcher.is_duplicate_task("Drawing package", seen)


def test_different_tasks_are_not_duplicates():
    seen = [matcher.task_tokens("Modal solver runs")]
    assert not matcher.is_duplicate_task("Thermal solver runs", seen)
    assert not matcher.is_duplicate_task("Test plan", [matcher.task_tokens("Test report")])


def test_optional_tasks_have_no_drawing_package_duplicate():
    d = matcher.build_draft("redesign a steel bracket to make it lighter", "mechanical_design", IDX, TH)
    included = [matcher.task_tokens(t["name"]) for t in d["tasks"]]
    for t in d["extra_tasks"]:
        assert not matcher.is_duplicate_task(t["name"], included)
