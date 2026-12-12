"""ReAct Research Studio: the web interface of the project.

Usage (from the project root):   python src/web.py            then open http://127.0.0.1:8765
Options: --port 8765  --host 127.0.0.1  --no-browser

Only the Python standard library is used for the server (no web framework to install).
The page (web/index.html, web/app.js, web/style.css) talks to these JSON endpoints:

  GET  /api/status                 Ollama connection + installed models
  GET  /api/config                 defaults, providers, example questions
  GET  /api/datasets               data/*.csv
  GET  /api/history/overview       reviewed results (HISTORICAL, read only)
  GET  /api/history/traces         reviewed JSONL traces (HISTORICAL)
  GET  /api/history/trace?file=&index=
  GET  /api/live/runs              logs/trace_*.json (LIVE runs on this machine)
  GET  /api/live/trace?name=
  GET  /api/live/evals             results/live/*.csv (LIVE evaluations, not reviewed)
  GET  /api/figure?name=           results/figures/*.png
  POST /api/research               runs the agent; answers with one JSON event per line
  POST /api/evaluate               runs a small live evaluation; same streaming format
  POST /api/stop                   {"run_id": ...}
"""
import argparse
import json
import mimetypes
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(ROOT, "web")
sys.path.insert(0, os.path.join(ROOT, "src"))

import live                      # noqa: E402
import project_data              # noqa: E402
from providers import DEFAULT_MODEL, PROVIDERS, get_provider   # noqa: E402

EXAMPLES = [
    {"q": "Compute 17% of 2350.", "tag": "calculator"},
    {"q": "In what year did the Berlin Wall fall?", "tag": "web search"},
    {"q": "Which river is longer: the Danube or the Rhine?", "tag": "comparison"},
    {"q": "What is the currency of the country that hosted the 2016 Summer Olympics?", "tag": "multi-hop"},
    {"q": "How many years passed between the fall of the Berlin Wall and 2026?", "tag": "search + calc"},
    {"q": "In what year did Algeria gain independence from France?", "tag": "known failure case"},
]


class Handler(BaseHTTPRequestHandler):
    server_version = "ReActStudio/1.0"

    def log_message(self, fmt, *args):            # keep the terminal readable
        if "/api/research" in (args[0] if args else "") or "/api/evaluate" in (args[0] if args else ""):
            sys.stderr.write("[web] " + (fmt % args) + "\n")

    # ---------- helpers ----------
    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        if not os.path.isfile(path):
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 100_000:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def _stream(self, job):
        """Run job(emit, run_id, cancel) and send each event as one JSON line, as it happens."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        run_id, cancel = live.new_run()
        lock = threading.Lock()

        def emit(event):
            line = (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
            with lock:
                try:
                    self.wfile.write(line)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    cancel.set()                     # the page was closed: stop the run

        try:
            job(emit, run_id, cancel)
        except Exception as e:                       # never leave the page waiting
            emit({"type": "error", "message": f"{type(e).__name__}: {e}"})
        self.close_connection = True

    # ---------- routes ----------
    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        p = url.path
        try:
            if p in ("/", "/index.html"):
                return self._file(os.path.join(WEB_DIR, "index.html"))
            if p.startswith("/static/"):
                name = os.path.normpath(p[len("/static/"):]).lstrip("/\\")
                full = os.path.join(WEB_DIR, name)
                if not os.path.abspath(full).startswith(WEB_DIR + os.sep) or ".." in name:
                    return self._json({"error": "forbidden"}, 403)
                return self._file(full)
            if p == "/api/status":
                return self._json(get_provider(q.get("provider", "ollama")).status())
            if p == "/api/config":
                return self._json({"default_model": DEFAULT_MODEL, "examples": EXAMPLES,
                                   "providers": [{"name": k, "label": v.label} for k, v in PROVIDERS.items()],
                                   "max_steps": 8, "temperature": 0.0})
            if p == "/api/datasets":
                return self._json(project_data.datasets())
            if p == "/api/history/overview":
                return self._json(project_data.historical_overview())
            if p == "/api/history/traces":
                return self._json(project_data.historical_traces())
            if p == "/api/history/trace":
                return self._json(project_data.historical_trace(q.get("file", ""), q.get("index", 0)))
            if p == "/api/live/runs":
                return self._json(project_data.live_runs())
            if p == "/api/live/trace":
                return self._json(project_data.live_trace(q.get("name", "")))
            if p == "/api/live/evals":
                return self._json(project_data.live_evals())
            if p == "/api/figure":
                name = q.get("name", "")
                if not name.endswith(".png"):
                    raise ValueError("png only")
                return self._file(project_data.safe_join(os.path.join("results", "figures"), name))
            if p == "/api/diagram":
                return self._file(os.path.join(ROOT, "docs", "architecture_diagram.png"))
            return self._json({"error": "not found"}, 404)
        except (ValueError, FileNotFoundError, IndexError) as e:
            return self._json({"error": str(e)}, 400)

    def do_POST(self):
        p = urlparse(self.path).path
        try:
            body = self._body()
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        if p == "/api/stop":
            return self._json({"stopped": live.stop_run(str(body.get("run_id", "")))})
        if p == "/api/research":
            question = str(body.get("question", "")).strip()[:1000]
            if not question:
                return self._json({"error": "empty question"}, 400)
            provider = get_provider(body.get("provider", "ollama"))
            model = str(body.get("model") or DEFAULT_MODEL)
            steps = max(1, min(15, int(body.get("max_steps", 8))))
            temp = max(0.0, min(1.5, float(body.get("temperature", 0.0))))
            save = bool(body.get("save_trace", True))
            return self._stream(lambda emit, rid, cancel: live.research(
                question, provider, model, steps, temp, emit, rid, cancel, save))
        if p == "/api/evaluate":
            try:
                ds = project_data.safe_join("data", str(body.get("dataset", "")))
            except (ValueError, FileNotFoundError) as e:
                return self._json({"error": str(e)}, 400)
            provider = get_provider(body.get("provider", "ollama"))
            model = str(body.get("model") or DEFAULT_MODEL)
            systems = body.get("systems") or ["agent", "plain", "search_once"]
            limit = max(1, min(30, int(body.get("limit", 3))))
            return self._stream(lambda emit, rid, cancel: live.evaluate_live(
                ds, systems, limit, provider, model, emit, rid, cancel))
        return self._json({"error": "not found"}, 404)


def main():
    os.chdir(ROOT)                                # every path is relative to the project root
    ap = argparse.ArgumentParser(description="ReAct Research Studio (web interface)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("REACT_PORT", 8765)))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    server = ThreadingHTTPServer((a.host, a.port), Handler)
    server.daemon_threads = True
    url = f"http://{a.host}:{a.port}"
    status = get_provider("ollama").status()
    print(f"ReAct Research Studio running at {url}   (Ctrl+C to stop)")
    print("Ollama:", f"connected, {len(status['models'])} model(s): {', '.join(status['models'])}"
          if status["ok"] else status["error"])
    if not a.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
