import pytest
from matcher import QuoteIndex, load_quotes, tokenize, stem, build_draft, draft_to_csv, band_for

TH = {"confident": 0.45, "partial": 0.20}
QUOTES = load_quotes()
IDX = QuoteIndex(QUOTES)

def test_twelve_quotes_indexed():
    assert len(IDX.vectors) == 12

def test_stem_merges_word_forms():
    assert stem("welded") == stem("welding") == stem("welds") == "weld"
    assert stem("bar") == "bar"  # short words untouched

def test_tokenize_drops_stopwords():
    assert "the" not in tokenize("the steel frame")

def test_near_exact_query_finds_its_quote():
    m = IDX.search("Static stress analysis of welded steel frame under machine load", "fea_simulation")
    assert m[0]["id"] == "Q004" and m[0]["score"] > 0.8

def test_3d_print_query_finds_prototype_quote():
    assert IDX.search("3D printed pump housing prototype", "prototyping")[0]["id"] == "Q007"

def test_compliance_query_finds_ce_quote():
    assert IDX.search("CE marking and risk assessment for a machine", "documentation_compliance")[0]["id"] == "Q011"

def test_scores_are_between_0_and_1():
    for q in ["steel bracket", "pizza", "", "fea fea fea fea"]:
        for m in IDX.search(q):
            assert 0.0 <= m["score"] <= 1.0

def test_unrelated_text_scores_zero():
    assert IDX.search("organise a company picnic with catering")[0]["score"] == 0

def test_empty_query_does_not_crash():
    assert IDX.search("")[0]["score"] == 0

def test_custom_request_is_flagged_without_price():
    d = build_draft("organise a company picnic with catering", None, IDX, TH)
    assert d["band"] == "custom" and d["needs_review"]
    assert d["price_eur"] is None and d["tasks"] == []

def test_confident_draft_has_tasks_and_consistent_price():
    d = build_draft("Static stress analysis of welded steel frame under machine load", "fea_simulation", IDX, TH)
    assert d["band"] == "confident" and not d["needs_review"]
    assert d["total_hours"] == sum(t["hours"] for t in d["tasks"])
    assert d["price_eur"] == d["total_hours"] * d["rate_eur_per_hour"]

def test_partial_match_needs_review():
    # Forced thresholds make any real match "partial"; the query must share >= 2 distinctive words.
    d = build_draft("steel bracket for conveyor motor", None, IDX, {"confident": 0.99, "partial": 0.05})
    assert d["band"] == "partial" and d["needs_review"]


def test_generic_overlap_is_custom_even_with_lenient_thresholds():
    # "design a bracket" shares only one distinctive word, so the overlap guard must refuse a price.
    d = build_draft("design a bracket", None, IDX, {"confident": 0.99, "partial": 0.05})
    assert d["band"] == "custom" and d["price_eur"] is None

def test_extra_tasks_never_duplicate_included_tasks():
    d = build_draft("design a sensor holder, FEA check and 3D print prototype", None, IDX, {"confident": 0.45, "partial": 0.10})
    names = [t["name"].lower() for t in d["tasks"]]
    for t in d["extra_tasks"]:
        assert t["name"].lower() not in names

def test_hours_range_brackets_the_base_total():
    d = build_draft("Static stress analysis of welded steel frame", "fea_simulation", IDX, {"confident": 0.45, "partial": 0.05})
    lo, hi = d["hours_range"]
    assert lo <= d["total_hours"] <= hi

def test_band_boundaries():
    assert band_for(0.45, TH) == "confident" and band_for(0.20, TH) == "partial" and band_for(0.199, TH) == "custom"

def test_csv_has_header_and_total_row():
    d = build_draft("Static stress analysis of welded steel frame under machine load", "fea_simulation", IDX, TH)
    csv = draft_to_csv(d)
    assert csv.startswith("task,hours,source_quote,type") and "TOTAL" in csv

def test_service_type_nudges_ranking():
    with_s = IDX.search("check a part", "testing_validation")[0]["id"]
    assert IDX.quotes[with_s]["service_type"] == "testing_validation"
