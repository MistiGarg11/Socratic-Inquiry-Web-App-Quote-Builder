"""SQLite storage (standard library only).

Two jobs:
  1. quotes + quote_tasks: the 12 synthetic historical quotes. data/quotes.json is the SEED; it is copied into
     SQLite at startup whenever its content changes (tracked by a hash in the meta table), and the matcher then
     reads from SQLite.
  2. inquiry_log: one row per analysed inquiry with the ANALYSIS only (verdict, score, band, which agents used AI).
     The customer's text, answers and tick-boxes are never stored, only their length and counts, so the log
     contains no personal data.
The database file (data/app.db) is created on first run and must not be shipped in the submission ZIP.
"""
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).parent / "data"
QUOTES_JSON = DATA / "quotes.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY, service_type TEXT NOT NULL, description TEXT NOT NULL, scope_tags TEXT NOT NULL,
    total_hours INTEGER NOT NULL, rate_eur_per_hour INTEGER NOT NULL, total_price_eur INTEGER NOT NULL,
    assumptions TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quote_tasks (
    quote_id TEXT NOT NULL REFERENCES quotes(id) ON DELETE CASCADE, position INTEGER NOT NULL,
    name TEXT NOT NULL, hours INTEGER NOT NULL, PRIMARY KEY (quote_id, position));
CREATE TABLE IF NOT EXISTS inquiry_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
    service_type TEXT, service_inferred INTEGER, verdict TEXT NOT NULL, score_pct INTEGER,
    required_total INTEGER, found_fields TEXT, partial_fields TEXT, missing_fields TEXT, vague_count INTEGER,
    question_count INTEGER, match_band TEXT, top_score REAL, top_quote_id TEXT, provisional INTEGER,
    ai_mode TEXT, ai_used TEXT, ai_reason TEXT,
    description_chars INTEGER, answers_count INTEGER, ticks_count INTEGER, duration_ms INTEGER);
"""


def db_path():
    return os.environ.get("GIZ_DB") or str(DATA / "app.db")


def connect():
    path = db_path()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init():
    """Create tables and (re)seed the quotes if quotes.json changed. Safe to call on every start."""
    raw = QUOTES_JSON.read_text(encoding="utf-8")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    with connect() as conn:
        conn.executescript(SCHEMA)
        row = conn.execute("SELECT value FROM meta WHERE key = 'quotes_sha256'").fetchone()
        count = conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]
        if row is None or row["value"] != digest or count == 0:
            conn.execute("DELETE FROM quote_tasks")
            conn.execute("DELETE FROM quotes")
            for q in json.loads(raw)["quotes"]:
                conn.execute("INSERT INTO quotes VALUES (?,?,?,?,?,?,?,?)",
                             (q["id"], q["service_type"], q["description"], json.dumps(q["scope_tags"]),
                              q["total_hours"], q["rate_eur_per_hour"], q["total_price_eur"],
                              json.dumps(q["assumptions"])))
                conn.executemany("INSERT INTO quote_tasks VALUES (?,?,?,?)",
                                 [(q["id"], i, t["name"], t["hours"]) for i, t in enumerate(q["tasks"])])
            conn.execute("INSERT OR REPLACE INTO meta VALUES ('quotes_sha256', ?)", (digest,))


def load_quotes():
    """Return the quotes in the same shape as quotes.json, so the matcher does not care where they come from."""
    with connect() as conn:
        tasks = {}
        for r in conn.execute("SELECT quote_id, name, hours FROM quote_tasks ORDER BY quote_id, position"):
            tasks.setdefault(r["quote_id"], []).append({"name": r["name"], "hours": r["hours"]})
        return [{"id": r["id"], "service_type": r["service_type"], "description": r["description"],
                 "scope_tags": json.loads(r["scope_tags"]), "tasks": tasks.get(r["id"], []),
                 "total_hours": r["total_hours"], "rate_eur_per_hour": r["rate_eur_per_hour"],
                 "total_price_eur": r["total_price_eur"], "assumptions": json.loads(r["assumptions"])}
                for r in conn.execute("SELECT * FROM quotes ORDER BY id")]


def log_inquiry(result, clean, duration_ms):
    """Store the analysis of one inquiry. Deliberately receives `clean` only to COUNT things, never to copy text."""
    draft = result.get("draft") or {}
    top = (draft.get("matches") or [{}])[0]
    ai = result.get("ai") or {}
    ids = lambda key: json.dumps([x["field"] for x in result.get(key, [])])
    with connect() as conn:
        conn.execute(
            """INSERT INTO inquiry_log (created_at, service_type, service_inferred, verdict, score_pct, required_total,
               found_fields, partial_fields, missing_fields, vague_count, question_count, match_band, top_score,
               top_quote_id, provisional, ai_mode, ai_used, ai_reason, description_chars, answers_count,
               ticks_count, duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), result.get("service_type"),
             int(bool(result.get("service_inferred"))), result["verdict"], result.get("score_pct"),
             result.get("required_total"), ids("found"), ids("partial"), json.dumps(result.get("missing", [])),
             len(result.get("vague_terms", [])), len(result.get("questions", [])), draft.get("band"),
             top.get("score"), top.get("id"), int(bool(draft.get("provisional"))), ai.get("mode"),
             json.dumps(ai.get("used", {})), ai.get("reason"), len(clean.get("description", "")),
             len(clean.get("answers", {})), sum(len(v) for v in clean.get("tickboxes", {}).values()), duration_ms))


def history(limit=20):
    limit = max(1, min(int(limit), 100))
    with connect() as conn:
        rows = conn.execute("SELECT * FROM inquiry_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for key in ("found_fields", "partial_fields", "missing_fields", "ai_used"):
            d[key] = json.loads(d[key]) if d[key] else ([] if key != "ai_used" else {})
        out.append(d)
    return out


def stats():
    with connect() as conn:
        one = lambda sql: conn.execute(sql).fetchone()[0]
        group = lambda col: {(r[0] or "none"): r[1] for r in conn.execute(
            f"SELECT {col}, COUNT(*) FROM inquiry_log GROUP BY {col}")}
        total = one("SELECT COUNT(*) FROM inquiry_log")
        return {"total": total, "by_verdict": group("verdict"), "by_band": group("match_band"),
                "by_ai_mode": group("ai_mode"), "provisional": one("SELECT COALESCE(SUM(provisional),0) FROM inquiry_log"),
                "avg_score_pct": round(one("SELECT COALESCE(AVG(score_pct),0) FROM inquiry_log"), 1),
                "avg_duration_ms": round(one("SELECT COALESCE(AVG(duration_ms),0) FROM inquiry_log"))}
