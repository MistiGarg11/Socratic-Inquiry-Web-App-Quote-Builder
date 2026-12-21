"""Flask backend for the Socratic Inquiry Web App.

Endpoints
  GET  /                  the inquiry widget (embeddable via iframe)
  GET  /demo              mock company homepage that embeds the widget
  GET  /api/health        status and AI mode
  GET  /api/config        service types and tick-box options for the form
  POST /api/inquiry       analyse an inquiry -> verdict, questions, summary, draft quote
  POST /api/quote.docx    download the draft quote as Word
  POST /api/quote.csv     download the task list as CSV
The server is stateless: every call sends the full inquiry, so there is no database to break in a demo.
"""
import re
import sqlite3
import time

from flask import Flask, Response, jsonify, request, send_from_directory

import agents
import checker
import db
import export
import llm
import matcher
import pricing

app = Flask(__name__, static_folder="static")
CFG = checker.load_config()


def build_index():
    """Quotes come from SQLite. If the database is unusable, fall back to quotes.json so the app still runs."""
    try:
        db.init()
        pricing.init_price_store()
        return matcher.QuoteIndex(db.load_quotes()), "sqlite"
    except (sqlite3.Error, OSError):
        return matcher.QuoteIndex(matcher.load_quotes()), "json"


INDEX, QUOTES_SOURCE = build_index()
THRESHOLDS = CFG["similarity_thresholds"]
MAX_DESCRIPTION_CHARS = 5000


class BadRequest(Exception):
    pass


def label(field_id):
    text = field_id.replace("_", " ").capitalize()
    return re.sub(r"\b(cad|ip|nda|fea)\b", lambda m: m.group(1).upper(), text, flags=re.I)


def parse_payload(data):
    """Validate and clean the JSON body. Raises BadRequest with a message for the user."""
    if not isinstance(data, dict):
        raise BadRequest("Send a JSON object.")
    description = data.get("description", "")
    if not isinstance(description, str):
        raise BadRequest("'description' must be text.")
    if len(description) > MAX_DESCRIPTION_CHARS:
        raise BadRequest(f"Description is too long (max {MAX_DESCRIPTION_CHARS} characters).")
    service = data.get("service_type")
    service = service if service in CFG["services"] else None
    ticks = {}
    raw_ticks = data.get("tickboxes") or {}
    if not isinstance(raw_ticks, dict):
        raise BadRequest("'tickboxes' must be an object.")
    for fid, values in raw_ticks.items():
        spec = CFG["fields"].get(fid)
        if spec and spec["input_type"] == "tickbox" and isinstance(values, list):
            allowed = spec.get("options", [])
            ticks[fid] = [v for v in values if isinstance(v, str) and v in allowed]
    answers = {}
    raw_answers = data.get("answers") or {}
    if not isinstance(raw_answers, dict):
        raise BadRequest("'answers' must be an object.")
    for key, value in list(raw_answers.items())[:30]:
        if isinstance(key, str) and isinstance(value, str) and value.strip():
            answers[key[:60]] = value.strip()[:500]
    raw_round = data.get("round", 1)
    try:
        round_num = max(1, min(int(raw_round), 10))
    except (TypeError, ValueError):
        round_num = 1
    return {"description": description, "service_type": service, "tickboxes": ticks, "answers": answers,
            "round": round_num,
            "allow_external_pricing": bool(data.get("allow_external_pricing", False)),
            "use_ai": data.get("use_ai", True) is not False}


def match_text(clean):
    return agents.match_text(clean)


def add_shared_words(draft, text):
    return agents.add_shared_words(draft, text)


def analyze(clean):
    return agents.run(clean, CFG, INDEX, THRESHOLDS)


def parse_request():
    return parse_payload(request.get_json(silent=True))


@app.errorhandler(BadRequest)
def handle_bad_request(err):
    return jsonify(error=str(err)), 400


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/demo")
def demo_homepage():
    return send_from_directory(app.static_folder, "demo_homepage.html")


@app.get("/api/health")
def health():
    ai_on = llm.is_configured()
    return jsonify(status="ok", quotes_indexed=len(INDEX.quotes), quotes_source=QUOTES_SOURCE, ai_available=ai_on,
                   mode="ai" if ai_on else "offline",
                   external_search_available=pricing.external_search_enabled(),
                   model=llm.model_name() if ai_on else None)


@app.get("/api/pricing")
def api_pricing():
    return jsonify(labour_rates=pricing.DEFAULT_LABOUR_RATES,
                   labour_rates_note="Synthetic demonstration rates only — not real German company rates.",
                   tax_rate=pricing.get_tax_rate(),
                   external_search_available=pricing.external_search_enabled(),
                   currency=pricing.CURRENCY)


@app.get("/api/config")
def config():
    services = {}
    for sid, spec in CFG["services"].items():
        boxes = []
        for fid in spec["required"] + spec["recommended"]:
            f = CFG["fields"][fid]
            if f["input_type"] == "tickbox":
                boxes.append({"id": fid, "label": label(fid), "question": f["question"], "options": f["options"]})
        services[sid] = {"label": label(sid), "tickboxes": boxes}
    return jsonify(services=services, max_description_chars=MAX_DESCRIPTION_CHARS,
                   ai_available=llm.is_configured(), thresholds=THRESHOLDS)


@app.post("/api/inquiry")
def inquiry():
    started = time.perf_counter()
    clean = parse_request()
    result = analyze(clean)
    try:      # logging must never break a customer's request; only the analysis is stored, never the text
        db.log_inquiry(result, clean, int((time.perf_counter() - started) * 1000))
    except (sqlite3.Error, OSError):
        pass
    return jsonify(result)


@app.get("/history")
def history_page():
    return send_from_directory(app.static_folder, "history.html")


@app.get("/api/history")
def api_history():
    try:
        return jsonify(rows=db.history(request.args.get("limit", 20, type=int)), stats=db.stats())
    except sqlite3.Error:
        return jsonify(error="The inquiry log is not available."), 503


def _downloadable():
    clean = parse_request()
    result = analyze(clean)
    if result["draft"] is None:
        raise BadRequest("No quote can be generated for an out-of-scope request.")
    return result


@app.post("/api/quote.docx")
def quote_docx():
    r = _downloadable()
    data = export.to_docx(r["draft"], r["summary"], r["service_type"], r["verdict"],
                          questions=[q["text"] for q in r["questions"]])
    return Response(data, mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": "attachment; filename=draft_quote.docx"})


@app.post("/api/quote.csv")
def quote_csv():
    r = _downloadable()
    return Response(export.to_csv(r["draft"]), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=task_list.csv"})


if __name__ == "__main__":
    print("AI layer:", f"ON ({llm.model_name()})" if llm.is_configured() else "OFF (offline mode, templates only)")
    app.run(host="127.0.0.1", port=5000, debug=False)
