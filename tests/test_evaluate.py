"""Offline tests: answer cleaning, sources, JSONL traces, dataset shape, evaluation helpers."""
import sys, os, csv, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from agent import react, parse_output, clean_answer, append_trace_jsonl, redact
from evaluate import auto_match, tool_accuracy_ok, compute_summary, make_tag


def fake_llm(replies):
    it = iter(replies)
    return lambda messages, model: next(it)


def test_double_final_answer_is_cleaned():
    text = "Final Answer: I now know the final answer.\nFinal Answer: The Berlin Wall fell in 1989."
    assert parse_output(text)["answer"] == "The Berlin Wall fell in 1989."
    assert clean_answer("I now know the final answer. 42") == "42"

def test_empty_final_answer_is_invalid():
    assert parse_output("Final Answer:   ")["kind"] == "invalid"

def test_sources_are_recorded(monkeypatch):
    import agent
    monkeypatch.setitem(agent.TOOLS, "search", lambda q: "1. T\n   URL: https://example.org/a\n   Snippet: x")
    llm = fake_llm(['Thought: s\nAction: search("x")', "Final Answer: ok"])
    r = react("q", chat_fn=llm, verbose=False)
    assert r["sources"] == ["https://example.org/a"]

def test_tool_crash_does_not_stop_agent(monkeypatch):
    import agent
    def boom(arg): raise RuntimeError("network down")
    monkeypatch.setitem(agent.TOOLS, "search", boom)
    llm = fake_llm(['Action: search("x")', "Final Answer: I could not find enough evidence."])
    r = react("q", chat_fn=llm, verbose=False)
    assert "Tool error" in r["trace"][0]["observation"] and r["status"] == "ok"

def test_jsonl_trace_and_redaction(tmp_path):
    r = react("q", chat_fn=fake_llm(["Final Answer: sk-abcdefghijklmnop1234"]), verbose=False)
    p = tmp_path / "t.jsonl"
    append_trace_jsonl(r, str(p)); append_trace_jsonl(r, str(p))
    lines = p.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2 and "sk-abcdefghijklmnop1234" not in lines[0]
    assert json.loads(lines[0])["question"] == "q"
    assert "[REDACTED]" in redact("api_key=SECRET123")

def test_auto_match_whole_words():
    assert auto_match("5", "The gap is 5 years") == "yes"
    assert auto_match("5", "It was 2005") == "no"
    assert auto_match("Danube", "The Danube is longer.") == "yes"

def test_tool_accuracy_multi_tool():
    assert tool_accuracy_ok("search calc", ["search", "calc"]) == "yes"
    assert tool_accuracy_ok("search calc", ["search"]) == "no"

def test_tag_and_summary():
    assert make_tag("data/test_questions_30.csv", "llama3") == "30"
    assert make_tag("data/test_questions_30.csv", "gpt-4o-mini") == "30_gpt-4o-mini"
    rows = [{"type": "factual", "manual_correct": "yes", "human_score": "5", "auto_match": "yes",
             "steps": "3", "tool_ok": "yes", "status": "ok"},
            {"type": "factual", "manual_correct": "no", "human_score": "1", "auto_match": "no",
             "steps": "5", "tool_ok": "yes", "status": "ok"}]
    s = compute_summary(rows, "agent")["overall"]
    assert s["success_rate"] == 0.5 and s["avg_steps"] == 4.0 and s["human_score_avg"] == 3.0
    assert "avg_seconds" not in s                       # old files have no "seconds" column

def test_summary_reports_latency():
    rows = [{"type": "factual", "manual_correct": "yes", "human_score": "4", "auto_match": "yes",
             "steps": "2", "tool_ok": "yes", "status": "ok", "seconds": "10.0"},
            {"type": "factual", "manual_correct": "yes", "human_score": "4", "auto_match": "yes",
             "steps": "2", "tool_ok": "yes", "status": "ok", "seconds": "20.0"}]
    assert compute_summary(rows, "agent")["overall"]["avg_seconds"] == 15.0

def test_dataset_30_shape():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "test_questions_30.csv")
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 30
    for t in ("factual", "comparative", "multi-hop"):
        assert sum(r["type"] == t for r in rows) == 10
    assert all(r["expected_answer"].strip() and r["expected_tool"].strip() for r in rows)
    assert len({r["question"] for r in rows}) == 30
