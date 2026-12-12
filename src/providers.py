"""LLM providers used by the web app.

Only one provider is implemented and tested: the local Ollama server (free, no key).
A provider is a small class with three methods, so another one (for example an
OpenAI-compatible server) can be added later without touching the agent:

    status()                           -> {"ok": bool, "models": [...], "error": str}
    stream_chat(messages, model, ...)  -> yields pieces of text as the model writes them
    name / label                       -> used by the sidebar

The agent itself still receives a plain chat_fn(messages, model) -> text, exactly as in
src/agent.py, so the ReAct logic is the same in the command line, the evaluation and the app.
"""
import os

import requests



def _ollama_url(value):
    """OLLAMA_HOST may be 'localhost:11434', '0.0.0.0' or a full URL: always return http://host:port."""
    from urllib.parse import urlparse
    value = (value or "http://localhost:11434").strip().rstrip("/")
    if not value.startswith(("http://", "https://")):
        value = "http://" + value
    parts = urlparse(value)
    host = parts.hostname or "localhost"
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1"                       # a bind address, not an address to call
    return f"{parts.scheme}://{host}:{parts.port or 11434}"


OLLAMA_URL = _ollama_url(os.environ.get("OLLAMA_HOST"))
DEFAULT_MODEL = os.environ.get("REACT_MODEL", "llama3:latest")
LLM_TIMEOUT = float(os.environ.get("REACT_LLM_TIMEOUT", "180"))   # seconds for one LLM call


class Cancelled(Exception):
    """Raised inside a run when the user pressed Stop."""


class OllamaProvider:
    name = "ollama"
    label = "Ollama (local)"

    def __init__(self, url=OLLAMA_URL, timeout=LLM_TIMEOUT):
        self.url = url
        self.timeout = timeout

    def status(self):
        """Ask the Ollama server which models are installed. Never raises."""
        try:
            r = requests.get(self.url + "/api/tags", timeout=3)
            r.raise_for_status()
            models = sorted(m.get("name") or m.get("model", "") for m in r.json().get("models", []))
            version = ""
            try:
                version = requests.get(self.url + "/api/version", timeout=3).json().get("version", "")
            except Exception:
                pass
            return {"ok": True, "url": self.url, "models": models, "version": version, "error": ""}
        except Exception as e:
            return {"ok": False, "url": self.url, "models": [], "version": "",
                    "error": f"Cannot reach Ollama at {self.url} ({type(e).__name__}). "
                             "Start it with:  ollama serve"}

    def stream_chat(self, messages, model, temperature=0.0, stop=None, cancel=None):
        """Call /api/chat with stream=true and yield each piece of text.
        cancel is a threading.Event: when set, the HTTP stream is closed and Cancelled is raised."""
        options = {"temperature": float(temperature)}
        if stop:
            options["stop"] = stop
        body = {"model": model, "messages": messages, "stream": True, "options": options}
        import json
        with requests.post(self.url + "/api/chat", json=body, stream=True,
                           timeout=(5, self.timeout)) as r:
            if r.status_code == 404:
                raise RuntimeError(f"model '{model}' is not installed. Run:  ollama pull {model}")
            if r.status_code >= 400:
                raise RuntimeError(f"Ollama returned HTTP {r.status_code}: {r.text[:200]}")
            for line in r.iter_lines():
                if cancel is not None and cancel.is_set():
                    raise Cancelled("stopped by the user")
                if not line:
                    continue
                chunk = json.loads(line)
                if chunk.get("error"):
                    raise RuntimeError(chunk["error"])
                piece = chunk.get("message", {}).get("content", "")
                if piece:
                    yield piece
                if chunk.get("done"):
                    break


PROVIDERS = {"ollama": OllamaProvider()}


def get_provider(name):
    if name not in PROVIDERS:
        raise ValueError(f"Unknown provider '{name}'. Available: {', '.join(PROVIDERS)}")
    return PROVIDERS[name]
