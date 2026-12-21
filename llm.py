"""Thin client for Groq's OpenAI-compatible chat API. Standard library only.

Design rules:
  * The API key is read from the environment (GROQ_API_KEY) or an optional, git-ignored .env file.
    It is never stored in code or in the ZIP.
  * Every failure (no key, no network, timeout, bad HTTP status, bad JSON) raises LLMError.
    The caller catches it and falls back to rule-based templates, so the app never breaks.
  * LLM_DISABLED=1 forces offline mode (used for the demo and for tests).
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"


class LLMError(Exception):
    """Any problem talking to the LLM. The message never contains the API key."""


def _load_dotenv():
    """Read KEY=VALUE lines from .env (if present) without overriding real environment variables."""
    path = Path(__file__).parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def api_key():
    return os.environ.get("GROQ_API_KEY", "").strip()


def model_name():
    return os.environ.get("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def is_configured():
    """True if an LLM call is allowed: a key exists and offline mode is not forced."""
    return bool(api_key()) and os.environ.get("LLM_DISABLED", "") != "1"


def _post(payload, timeout):
    req = urllib.request.Request(
        API_URL, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key(),
                 "User-Agent": "giz-inquiry-tool/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def complete(system, user, timeout=20):
    """Send one system+user prompt and return the model's text. Raises LLMError on any failure."""
    if not is_configured():
        raise LLMError("LLM not configured or disabled")
    payload = {"model": model_name(),
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "temperature": 0.2, "max_completion_tokens": 2000, "reasoning_effort": "low"}
    try:
        try:
            data = _post(payload, timeout)
        except urllib.error.HTTPError as err:
            if err.code != 400:
                raise
            payload.pop("reasoning_effort")      # some models reject this option: retry once without it
            data = _post(payload, timeout)
        text = data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as err:
        raise LLMError(f"HTTP {err.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise LLMError("network error: " + type(err).__name__) from None
    except (KeyError, IndexError, ValueError, TypeError):
        raise LLMError("unexpected response format") from None
    if not isinstance(text, str) or not text.strip():
        raise LLMError("empty response")
    return text
