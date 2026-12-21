"""Tests the real HTTP code in llm.py against a local stand-in server (no internet, no real key)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import llm


def make_server(handler_fn):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            status, payload = handler_fn(body, self.headers)
            data = json.dumps(payload).encode()
            self.send_response(status); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def fake_groq(monkeypatch):
    servers = []

    def start(handler_fn):
        srv = make_server(handler_fn); servers.append(srv)
        monkeypatch.setattr(llm, "API_URL", f"http://127.0.0.1:{srv.server_port}/v1/chat/completions")
        monkeypatch.setenv("GROQ_API_KEY", "secret-test-key")
        monkeypatch.delenv("LLM_DISABLED", raising=False)
    yield start
    for s in servers:
        s.shutdown()


def ok(text):
    return 200, {"choices": [{"message": {"content": text}}]}


def test_successful_call_sends_key_and_model(fake_groq):
    seen = {}
    def handler(body, headers):
        seen.update(body=body, auth=headers["Authorization"]); return ok("hello")
    fake_groq(handler)
    assert llm.complete("sys", "user") == "hello"
    assert seen["auth"] == "Bearer secret-test-key" and seen["body"]["model"] == "openai/gpt-oss-120b"
    assert seen["body"]["messages"][1]["content"] == "user"


def test_retries_without_reasoning_effort_on_http_400(fake_groq):
    bodies = []
    def handler(body, headers):
        bodies.append(body)
        return (400, {"error": "bad option"}) if "reasoning_effort" in body else ok("fine")
    fake_groq(handler)
    assert llm.complete("s", "u") == "fine" and len(bodies) == 2


def test_rate_limit_raises_llmerror_without_leaking_key(fake_groq):
    fake_groq(lambda body, headers: (429, {"error": "slow down"}))
    with pytest.raises(llm.LLMError) as err:
        llm.complete("s", "u")
    assert "429" in str(err.value) and "secret-test-key" not in str(err.value)


def test_malformed_response_raises_llmerror(fake_groq):
    fake_groq(lambda body, headers: (200, {"unexpected": True}))
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u")


def test_unreachable_server_raises_llmerror(monkeypatch):
    monkeypatch.setattr(llm, "API_URL", "http://127.0.0.1:9/v1/chat/completions")   # nothing listens on port 9
    monkeypatch.setenv("GROQ_API_KEY", "k")
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u", timeout=2)


def test_no_key_raises_without_network(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u")
