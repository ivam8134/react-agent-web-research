"""Live runs for the web app: one research question, or a small evaluation.

Everything here calls the ORIGINAL project code:
  - agent.react            the ReAct loop (same prompts, parser and tools as the CLI)
  - baseline.plain_answer  the plain-LLM baseline
  - baseline_search.answer_once   the search-once baseline
  - evaluate.auto_match / tool_accuracy_ok   the same automatic checks as evaluate.py

Each function reports what happens through emit(event_dict), so the page can show it
while it happens. No step is ever invented: every event comes from a real call.
"""
import csv
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime

from agent import react, save_trace, append_trace_jsonl
from providers import Cancelled

LOG_DIR = "logs"
LIVE_EVAL_DIR = os.path.join("results", "live")
STOP_WORDS = ["Observation:"]          # same stop word as agent.ask_llm

_runs = {}                              # run_id -> threading.Event (set = stop requested)
_lock = threading.Lock()


def new_run():
    """Register a run and return (run_id, cancel_event)."""
    run_id = uuid.uuid4().hex[:8]
    cancel = threading.Event()
    with _lock:
        _runs[run_id] = cancel
    return run_id, cancel


def stop_run(run_id):
    """Ask a run to stop. Returns True if the run exists."""
    with _lock:
        cancel = _runs.get(run_id)
    if cancel:
        cancel.set()
    return bool(cancel)


def _forget(run_id):
    with _lock:
        _runs.pop(run_id, None)


def make_chat_fn(provider, temperature, emit=None, cancel=None):
    """Build the chat_fn(messages, model) that agent.react expects.
    It streams the reply from the provider and forwards every piece of text as a 'token' event."""
    state = {"step": 0}

    def chat_fn(messages, model):
        state["step"] += 1
        parts = []
        for piece in provider.stream_chat(messages, model, temperature=temperature,
                                          stop=STOP_WORDS, cancel=cancel):
            parts.append(piece)
            if emit:
                emit({"type": "token", "step": state["step"], "text": piece})
        return "".join(parts)
    return chat_fn


def research(question, provider, model, max_steps=8, temperature=0.0, emit=None,
             run_id=None, cancel=None, save=True):
    """Run the real agent on one question and stream its events. Returns the result dict."""
    emit = emit or (lambda e: None)
    if run_id is None:
        run_id, cancel = new_run()
    started = time.perf_counter()
    started_at = datetime.now().isoformat(timespec="seconds")
    emit({"type": "run_start", "run_id": run_id, "question": question, "model": model,
          "provider": provider.name, "max_steps": max_steps, "temperature": temperature,
          "started_at": started_at})

    def on_event(kind, data):
        if cancel is not None and cancel.is_set():
            raise Cancelled("stopped by the user")
        emit(dict(data, type=kind))

    def on_step(entry):
        emit({"type": "step", "entry": entry})

    try:
        result = react(question, model=model, max_steps=max_steps, verbose=False,
                       chat_fn=make_chat_fn(provider, temperature, emit, cancel),
                       on_step=on_step, on_event=on_event)
    except Cancelled as e:                  # raised by on_event between two steps
        result = {"question": question, "model": model, "answer": f"LLM error: {e}",
                  "status": "llm_error", "steps": 0, "tools_used": [], "sources": [], "trace": []}
    finally:
        _forget(run_id)

    if cancel is not None and cancel.is_set():
        result["status"] = "stopped"
        result["answer"] = "Stopped by the user before the agent finished."
    result.update(run_id=run_id, provider=provider.name, temperature=temperature,
                  max_steps=max_steps, started_at=started_at,
                  elapsed_seconds=round(time.perf_counter() - started, 2), origin="live web app")
    trace_name = None
    if save:
        os.makedirs(LOG_DIR, exist_ok=True)
        trace_name = f"trace_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{run_id}.json"
        save_trace(result, os.path.join(LOG_DIR, trace_name))
    emit({"type": "final", "result": result, "trace_name": trace_name})
    return result


# ---------------- live evaluation ----------------

SYSTEMS = {"agent": "ReAct agent", "plain": "Plain LLM (no tools)", "search_once": "Search once"}
EVAL_FIELDS = ["system", "question", "type", "expected_answer", "expected_tool", "model_answer",
               "status", "steps", "tools_used", "tool_ok", "sources", "auto_match",
               "manual_correct", "human_score", "notes", "seconds"]


def load_dataset(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def summarize_live(rows):
    """Automatic numbers only (the live run is NOT manually reviewed)."""
    out = {}
    for key in SYSTEMS:
        rs = [r for r in rows if r["system"] == key]
        if not rs:
            continue
        d = {"label": SYSTEMS[key], "questions": len(rs),
             "auto_match_rate": round(sum(r["auto_match"] == "yes" for r in rs) / len(rs), 3),
             "avg_seconds": round(sum(float(r["seconds"]) for r in rs) / len(rs), 1),
             "status_counts": {s: sum(r["status"] == s for r in rs) for s in sorted({r["status"] for r in rs})}}
        if key == "agent":
            d["avg_steps"] = round(sum(int(r["steps"]) for r in rs) / len(rs), 2)
            d["tool_accuracy"] = round(sum(r["tool_ok"] == "yes" for r in rs) / len(rs), 3)
        out[key] = d
    return out


def evaluate_live(dataset_path, systems, limit, provider, model, emit=None, run_id=None,
                  cancel=None, plain_fn=None, search_once_fn=None):
    """Run a few questions of a dataset through the chosen systems (agent / plain / search_once)
    and write results/live/live_eval_<time>.csv. Historical result files are never touched."""
    from evaluate import auto_match, tool_accuracy_ok
    if plain_fn is None:
        from baseline import plain_answer as plain_fn
    if search_once_fn is None:
        from baseline_search import answer_once as search_once_fn

    emit = emit or (lambda e: None)
    if run_id is None:
        run_id, cancel = new_run()
    systems = [s for s in systems if s in SYSTEMS]
    rows = load_dataset(dataset_path)[:max(1, int(limit))]
    os.makedirs(LIVE_EVAL_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"live_eval_{stamp}_{re.sub(r'[^A-Za-z0-9]+', '-', model)}"
    csv_path = os.path.join(LIVE_EVAL_DIR, base + ".csv")
    jsonl_path = os.path.join(LIVE_EVAL_DIR, base + "_agent_traces.jsonl")
    emit({"type": "eval_start", "run_id": run_id, "dataset": os.path.basename(dataset_path),
          "questions": len(rows), "systems": systems, "model": model, "file": base + ".csv"})
    out = []
    try:
        for i, row in enumerate(rows, 1):
            for system in systems:
                if cancel is not None and cancel.is_set():
                    raise Cancelled("stopped by the user")
                emit({"type": "eval_progress", "index": i, "system": system, "question": row["question"]})
                start = time.perf_counter()
                sources, used, steps, tool_ok = [], [], 0, "n/a"
                try:
                    if system == "agent":
                        res = react(row["question"], model=model, max_steps=8, verbose=False,
                                    chat_fn=make_chat_fn(provider, 0.0, None, cancel))
                        append_trace_jsonl(res, jsonl_path)
                        answer, status, steps = res["answer"], res["status"], res["steps"]
                        used, sources = res["tools_used"], res["sources"]
                        tool_ok = tool_accuracy_ok(row["expected_tool"], used)
                    elif system == "plain":
                        answer, status = plain_fn(row["question"], model), "ok"
                    else:
                        answer, status = search_once_fn(row["question"], model)
                        steps, used = 1, ["search"]
                except Cancelled:
                    raise
                except Exception as e:      # one failing question never stops the run
                    answer, status = f"Run error: {e}", "run_error"
                if cancel is not None and cancel.is_set():
                    raise Cancelled("stopped by the user")
                rec = {"system": system, "question": row["question"], "type": row.get("type", ""),
                       "expected_answer": row.get("expected_answer", ""),
                       "expected_tool": row.get("expected_tool", ""), "model_answer": answer,
                       "status": status, "steps": steps, "tools_used": " ".join(used),
                       "tool_ok": tool_ok, "sources": " | ".join(sources[:5]),
                       "auto_match": auto_match(row.get("expected_answer", ""), answer),
                       "manual_correct": "", "human_score": "", "notes": "",
                       "seconds": round(time.perf_counter() - start, 1)}
                out.append(rec)
                emit({"type": "eval_row", "index": i, "row": rec})
    except Cancelled:
        emit({"type": "eval_stopped"})
    finally:
        _forget(run_id)
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=EVAL_FIELDS)
            w.writeheader()
            w.writerows(out)
    summary = summarize_live(out)
    with open(csv_path.replace(".csv", "_summary.json"), "w", encoding="utf-8") as f:
        json.dump({"dataset": os.path.basename(dataset_path), "model": model,
                   "reviewed": False, "systems": summary}, f, indent=2)
    emit({"type": "eval_done", "file": base + ".csv", "summary": summary, "rows": len(out)})
    return out
