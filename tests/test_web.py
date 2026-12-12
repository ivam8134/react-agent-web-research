"""Offline tests of the web app back end (no Ollama, no internet: a fake provider replaces the LLM)."""
import csv
import json
import os
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import live
import project_data
import web
from providers import OllamaProvider

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeProvider:
    """Returns scripted replies, split into small pieces like a streaming model."""
    name = "fake"

    def __init__(self, replies):
        self.replies = list(replies)

    def stream_chat(self, messages, model, temperature=0.0, stop=None, cancel=None):
        text = self.replies.pop(0)
        for word in text.split(" "):
            yield word + " "


CALC_RUN = ['Thought: I need to compute it.\nAction: calc("0.17*2350")',
            'Thought: I now know the final answer.\nFinal Answer: 399.5']


def test_research_streams_real_agent_events(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    events = []
    result = live.research("Compute 17% of 2350.", FakeProvider(CALC_RUN), "fake-model", emit=events.append)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "run_start" and kinds[-1] == "final"
    assert "token" in kinds and kinds.index("tool_start") < kinds.index("step")
    tool_ev = next(e for e in events if e["type"] == "tool_start")
    assert tool_ev["tool"] == "calc" and tool_ev["arg"] == "0.17*2350"
    step1 = next(e for e in events if e["type"] == "step")["entry"]
    assert step1["observation"] == "399.5"                 # the real calc tool ran
    assert result["status"] == "ok" and result["answer"] == "399.5"
    name = events[-1]["trace_name"]
    saved = json.loads((tmp_path / "logs" / name).read_text(encoding="utf-8"))
    assert saved["steps"] == 2 and saved["origin"] == "live web app"


def test_research_stop_is_reported_as_stopped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_id, cancel = live.new_run()
    cancel.set()
    result = live.research("q", FakeProvider(CALC_RUN), "m", run_id=run_id, cancel=cancel, save=False)
    assert result["status"] == "stopped" and result["steps"] == 0


def test_research_reports_llm_error():
    class Down:
        name = "down"

        def stream_chat(self, *a, **k):
            raise RuntimeError("cannot connect")
            yield ""
    result = live.research("q", Down(), "m", save=False)
    assert result["status"] == "llm_error" and "cannot connect" in result["answer"]


def test_live_evaluation_writes_only_to_results_live(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    with open(tmp_path / "data" / "q.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["question", "expected_answer", "type", "expected_tool", "source"])
        w.writerow(["Compute 17% of 2350.", "399.5", "factual", "calc", "x"])
    rows = live.evaluate_live("data/q.csv", ["agent", "plain", "search_once"], 5, FakeProvider(CALC_RUN), "m",
                              plain_fn=lambda q, m: "I don't know.",
                              search_once_fn=lambda q, m: ("It is 399.5.", "ok"))
    by = {r["system"]: r for r in rows}
    assert by["agent"]["auto_match"] == "yes" and by["agent"]["tool_ok"] == "yes"
    assert by["plain"]["auto_match"] == "no" and by["search_once"]["auto_match"] == "yes"
    files = os.listdir(tmp_path / "results" / "live")
    assert any(f.endswith(".csv") for f in files) and any(f.endswith("_summary.json") for f in files)
    assert sorted(os.listdir(tmp_path / "results")) == ["live"]


def test_safe_join_refuses_paths():
    for bad in ["../secret", "a/b.json", ".env", ""]:
        with pytest.raises(ValueError):
            project_data.safe_join("logs", bad)


def test_ollama_status_when_server_is_down():
    st = OllamaProvider(url="http://127.0.0.1:9").status()
    assert st["ok"] is False and "ollama serve" in st["error"]


@pytest.fixture
def server(monkeypatch):
    monkeypatch.chdir(ROOT)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _get(url):
    with urllib.request.urlopen(url) as r:
        return r.status, r.read()


def test_server_serves_page_and_historical_data(server):
    status, body = _get(server + "/")
    assert status == 200 and b"ReAct Research Studio" in body
    cfg = json.loads(_get(server + "/api/config")[1])
    assert cfg["max_steps"] == 8 and cfg["examples"]
    ov = json.loads(_get(server + "/api/history/overview")[1])
    names = [f["name"] for f in ov["files"]]
    assert "results_agent_30.csv" in names and ov["summary_table"]
    trace = json.loads(_get(server + "/api/history/trace?file=agent_traces_30.jsonl&index=0")[1])
    assert trace["trace"] and trace["question"]


def test_server_refuses_path_traversal(server):
    for path in ["/static/../src/web.py", "/api/live/trace?name=..%2Fsrc%2Fweb.py", "/api/figure?name=..%2F..%2FREADME.md"]:
        with pytest.raises(urllib.error.HTTPError) as e:
            _get(server + path)
        assert e.value.code in (400, 403, 404)
