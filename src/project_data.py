"""Read the project's saved data for the web app (datasets, reviewed results, traces).

Two kinds of data are kept apart everywhere:
  - HISTORICAL: the reviewed evaluation of the report (results/*.csv, results/*_traces_*.jsonl,
    summaries). Read only: the app never writes these files.
  - LIVE: what the app (or src/main.py) produced on this machine: logs/trace_*.json and
    results/live/live_eval_*.csv.
"""
import csv
import glob
import json
import os
import re

SAFE_NAME = re.compile(r"^[A-Za-z0-9_.\-]+$")


def _csv_rows(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def safe_join(folder, name):
    """Return folder/name only if name is a plain file name (no path tricks)."""
    if not name or not SAFE_NAME.match(name) or name.startswith("."):
        raise ValueError("invalid file name")
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        raise FileNotFoundError(name)
    return path


# ---------- datasets ----------
def datasets():
    out = []
    for path in sorted(glob.glob("data/*.csv")):
        rows = _csv_rows(path)
        types = {}
        for r in rows:
            types[r.get("type", "")] = types.get(r.get("type", ""), 0) + 1
        out.append({"name": os.path.basename(path), "questions": len(rows), "types": types,
                    "rows": rows})
    return out


# ---------- historical (reviewed) results ----------
RESULT_FILES = {
    "results_agent_30.csv": "ReAct agent, 30 questions (reviewed)",
    "results_baseline_30.csv": "Plain LLM, 30 questions (reviewed)",
    "results_baseline_search_30.csv": "Search once, 30 questions (reviewed)",
    "results_agent.csv": "ReAct agent, first 10-question run (reviewed)",
    "results_baseline.csv": "Plain LLM, first 10-question run (reviewed)",
}


def historical_overview():
    """Everything the Evaluation page needs about the reviewed runs."""
    files = []
    for name, label in RESULT_FILES.items():
        path = os.path.join("results", name)
        if os.path.isfile(path):
            files.append({"name": name, "label": label, "rows": _csv_rows(path)})
    # any other reviewed result file (e.g. a second model) is listed too
    for path in sorted(glob.glob("results/results_*.csv")):
        name = os.path.basename(path)
        if name not in RESULT_FILES:
            files.append({"name": name, "label": name, "rows": _csv_rows(path)})
    summary_table = _csv_rows("results/summary_table.csv") if os.path.isfile("results/summary_table.csv") else []
    summaries = {}
    for path in sorted(glob.glob("results/evaluation_summary_*.json")):
        with open(path, encoding="utf-8") as f:
            summaries[os.path.basename(path)] = json.load(f)
    figures = sorted(os.path.basename(p) for p in glob.glob("results/figures/*.png"))
    return {"files": files, "summary_table": summary_table, "summaries": summaries, "figures": figures}


def historical_traces():
    """List the JSONL trace files of the reviewed evaluations, with one short line per run."""
    out = []
    for path in sorted(glob.glob("results/*_traces_*.jsonl")):
        runs = []
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f):
                if line.strip():
                    r = json.loads(line)
                    runs.append({"index": i, "question": r.get("question", ""), "status": r.get("status", ""),
                                 "steps": r.get("steps", 0), "tools_used": r.get("tools_used", []),
                                 "answer": r.get("answer", "")})
        out.append({"name": os.path.basename(path), "runs": runs})
    return out


def historical_trace(name, index):
    path = safe_join("results", name)
    if not name.endswith(".jsonl"):
        raise ValueError("not a trace file")
    with open(path, encoding="utf-8") as f:
        lines = [l for l in f if l.strip()]
    return json.loads(lines[int(index)])


# ---------- live data (this machine) ----------
def live_runs():
    out = []
    for path in sorted(glob.glob("logs/trace_*.json"), reverse=True):
        try:
            with open(path, encoding="utf-8") as f:
                r = json.load(f)
        except (OSError, ValueError):
            continue
        out.append({"name": os.path.basename(path), "question": r.get("question", ""),
                    "status": r.get("status", ""), "steps": r.get("steps", 0),
                    "tools_used": r.get("tools_used", []), "model": r.get("model", ""),
                    "saved_at": r.get("saved_at", ""), "elapsed_seconds": r.get("elapsed_seconds"),
                    "origin": r.get("origin", "command line")})
    return out


def live_trace(name):
    if not name.endswith(".json"):
        raise ValueError("not a trace file")
    with open(safe_join("logs", name), encoding="utf-8") as f:
        return json.load(f)


def live_evals():
    out = []
    for path in sorted(glob.glob("results/live/live_eval_*.csv"), reverse=True):
        name = os.path.basename(path)
        summary = {}
        spath = path.replace(".csv", "_summary.json")
        if os.path.isfile(spath):
            with open(spath, encoding="utf-8") as f:
                summary = json.load(f)
        out.append({"name": name, "rows": _csv_rows(path), "summary": summary})
    return out
