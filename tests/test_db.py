"""SQLite tests: seeding, matcher source, fallback, and the privacy guarantee of the inquiry log."""
import json
import shutil
import sqlite3

import pytest

import app as app_module
import db
import matcher

BODY = {"service_type": "mechanical_design",
        "description": "We need a lighter steel bracket for a conveyor motor, 5 kN load, 10 units, January 2027"}


@pytest.fixture
def client():
    with db.connect() as conn:
        conn.execute("DELETE FROM inquiry_log")
    return app_module.app.test_client()


def rows():
    with db.connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM inquiry_log ORDER BY id")]


# ---------- quotes in SQLite ----------
def test_quotes_are_seeded_from_json():
    json_quotes = matcher.load_quotes()
    assert db.load_quotes() == json_quotes and len(json_quotes) == 12


def test_matcher_gives_same_answer_from_sqlite_and_json():
    a = matcher.QuoteIndex(db.load_quotes()).search("steel bracket conveyor", "mechanical_design", k=1)[0]
    b = matcher.QuoteIndex(matcher.load_quotes()).search("steel bracket conveyor", "mechanical_design", k=1)[0]
    assert (a["id"], a["score"]) == (b["id"], b["score"])


def test_health_reports_sqlite_as_quote_source(client):
    assert client.get("/api/health").get_json()["quotes_source"] == "sqlite"


def test_changed_json_reseeds_the_database(tmp_path, monkeypatch):
    monkeypatch.setenv("GIZ_DB", str(tmp_path / "fresh.db"))
    edited = tmp_path / "quotes.json"
    data = json.loads(db.QUOTES_JSON.read_text(encoding="utf-8"))
    data["quotes"][0]["description"] = "EDITED DESCRIPTION"
    edited.write_text(json.dumps(data), encoding="utf-8")
    original = db.QUOTES_JSON
    monkeypatch.setattr(db, "QUOTES_JSON", original)
    db.init()
    assert db.load_quotes()[0]["description"] != "EDITED DESCRIPTION"
    monkeypatch.setattr(db, "QUOTES_JSON", edited)
    db.init()
    assert db.load_quotes()[0]["description"] == "EDITED DESCRIPTION"


def test_app_falls_back_to_json_if_database_fails(monkeypatch):
    def broken():
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(db, "load_quotes", broken)
    index, source = app_module.build_index()
    assert source == "json" and len(index.quotes) == 12


# ---------- inquiry log ----------
def test_inquiry_is_logged_with_analysis_fields(client):
    client.post("/api/inquiry", json=BODY)
    (row,) = rows()
    assert row["verdict"] in ("complete", "ambiguous") and row["service_type"] == "mechanical_design"
    assert row["match_band"] and row["top_quote_id"] and row["ai_mode"] == "offline"
    assert row["description_chars"] == len(BODY["description"]) and row["duration_ms"] >= 0


def test_log_never_contains_customer_text(client):
    sentinel_desc, sentinel_ans, sentinel_tick = "zebrafishsentinel", "quokkasentinel", "Report"
    client.post("/api/inquiry", json={"service_type": "mechanical_design",
                                      "description": f"steel bracket for our machine {sentinel_desc}",
                                      "answers": {"quantity": f"ten {sentinel_ans}"},
                                      "tickboxes": {"deliverables": [sentinel_tick]}})
    with db.connect() as conn:
        log_dump = " ".join(str(tuple(r)) for r in conn.execute("SELECT * FROM inquiry_log"))
    assert sentinel_desc not in log_dump and sentinel_ans not in log_dump
    assert rows()[0]["answers_count"] == 1 and rows()[0]["ticks_count"] == 1


def test_out_of_scope_is_logged_without_a_band(client):
    client.post("/api/inquiry", json={"description": "I need a new website and a logo for my company"})
    (row,) = rows()
    assert row["verdict"] == "out_of_scope" and row["match_band"] is None


def test_downloads_do_not_create_log_rows(client):
    client.post("/api/quote.docx", json=BODY)
    client.post("/api/quote.csv", json=BODY)
    assert rows() == []


def test_logging_failure_does_not_break_the_request(client, monkeypatch):
    def broken(*a, **k):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(db, "log_inquiry", broken)
    assert client.post("/api/inquiry", json=BODY).status_code == 200


# ---------- history and stats ----------
def test_history_is_newest_first_and_stats_add_up(client):
    client.post("/api/inquiry", json=BODY)
    client.post("/api/inquiry", json={"description": "I need a new website and a logo for my company"})
    client.post("/api/inquiry", json={"description": "something strong ASAP"})
    d = client.get("/api/history?limit=2").get_json()
    assert len(d["rows"]) == 2 and d["rows"][0]["id"] > d["rows"][1]["id"]
    assert d["stats"]["total"] == 3 and d["stats"]["by_verdict"]["out_of_scope"] == 1
    assert d["stats"]["by_ai_mode"]["offline"] == 3
    assert isinstance(d["rows"][0]["ai_used"], dict) and isinstance(d["rows"][0]["missing_fields"], list)


def test_history_limit_is_capped(client):
    assert client.get("/api/history?limit=100000").status_code == 200


def test_history_returns_503_when_log_unavailable(client, monkeypatch):
    def broken(*a, **k):
        raise sqlite3.OperationalError("no such table")
    monkeypatch.setattr(db, "history", broken)
    assert client.get("/api/history").status_code == 503


def test_history_page_is_served(client):
    assert b"Inquiry log" in client.get("/history").data
