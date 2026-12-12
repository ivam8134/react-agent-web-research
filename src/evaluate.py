"""Evaluation of the agent and of the baseline on a CSV test set.

Step 1 (run):      python src/evaluate.py --mode agent  --csv data/test_questions_30.csv
                   python src/evaluate.py --mode baseline --csv data/test_questions_30.csv
Step 2 (review):   open results/results_<mode>_<tag>.csv, fill manual_correct (yes/no)
                   and human_score (1-5), after checking each answer against the source.
Step 3 (summary):  python src/evaluate.py --mode agent --csv data/test_questions_30.csv --summary
                   -> prints the metrics and writes results/evaluation_summary_<tag>.json

<tag> = dataset size, plus the model name if it is not llama3 (e.g. "30" or "30_mistral").
Each row also records "seconds", the wall-clock time of the question (latency on your machine).
Second model (free, local): ollama pull mistral, then add --model mistral to the three steps.
Old result files (results_agent.csv, results_baseline.csv) are never overwritten.
"""
import argparse
import csv
import json
import os
import re
import time

from agent import react, save_trace, append_trace_jsonl
from baseline import plain_answer

FIELDS = ["question", "type", "expected_answer", "expected_tool", "model_answer", "status",
          "steps", "tools_used", "tool_ok", "sources", "auto_match", "manual_correct",
          "human_score", "notes", "seconds"]


def normalize(text):
    """Lowercase and keep only letters, digits, dots and spaces."""
    return " ".join(re.sub(r"[^\w\s.]", " ", text.lower()).split())


def auto_match(expected, answer):
    """Rough check: is the expected answer written in the model answer (as whole words)?
    This is only a HINT (it can give false positives). The real success rate uses manual_correct."""
    pattern = r"(?<![\w.])" + re.escape(normalize(expected)) + r"(?![\w])"
    return "yes" if re.search(pattern, normalize(answer)) else "no"


def tool_accuracy_ok(expected_tool, used):
    """The tool is correct if EVERY expected tool (e.g. 'search calc') was used at least once."""
    return "yes" if all(t in used for t in expected_tool.split()) else "no"


def make_tag(csv_path, model):
    """Name suffix of the output files, e.g. '30' or '30_mistral'."""
    base = os.path.splitext(os.path.basename(csv_path))[0].replace("test_questions_", "")
    return base if model == "llama3" else f"{base}_{re.sub(r'[^A-Za-z0-9]+', '-', model)}"


ERRORS = ("llm_error", "run_error")


def run(mode, csv_path, model, limit, retry_errors=False):
    """Run every question. A failing question is recorded, never crashes the whole run.
    retry_errors: keep the questions of the existing result file that finished, and run
    again only those that ended in an error (e.g. Ollama stopped during the run)."""
    tag = make_tag(csv_path, model)
    kept = {}
    if os.path.exists(f"results/results_{mode}_{tag}.csv"):
        if not retry_errors:
            raise SystemExit("Result file already exists. Rename it first (or add --retry-errors).")
        with open(f"results/results_{mode}_{tag}.csv", encoding="utf-8-sig") as f:
            kept = {r["question"]: r for r in csv.DictReader(f) if r["status"] not in ERRORS}
        print(f"Keeping {len(kept)} finished questions; re-running the others.")
    os.makedirs("results", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:limit]
    jsonl = f"results/{mode}_traces_{tag}.jsonl"
    if not kept:
        open(jsonl, "w").close()                            # start a fresh traces file
    out, path = [], f"results/results_{mode}_{tag}.csv"
    for i, row in enumerate(rows, 1):
        if row["question"] in kept:                         # --retry-errors: already done
            out.append(kept[row["question"]])
            continue
        print(f"\n===== Question {i}/{len(rows)} =====")
        sources = []
        start = time.perf_counter()                          # wall-clock time of this question
        try:
            if mode == "agent":
                result = react(row["question"], model=model)
                save_trace(result, f"logs/eval_{tag}_{i:02d}.json")
                append_trace_jsonl(result, jsonl)
                answer, status, steps = result["answer"], result["status"], result["steps"]
                used, sources = result["tools_used"], result["sources"]
                tool_ok = tool_accuracy_ok(row["expected_tool"], used)
            else:
                answer, status = plain_answer(row["question"], model), "ok"
                steps, used, tool_ok = 0, [], "n/a"
                print(row["question"], "->", answer)
        except Exception as e:                              # unexpected crash: record and continue
            answer, status, steps, used, tool_ok = f"Run error: {e}", "run_error", 0, [], "no"
        out.append({"question": row["question"], "type": row["type"],
                    "expected_answer": row["expected_answer"], "expected_tool": row["expected_tool"],
                    "model_answer": answer, "status": status, "steps": steps,
                    "tools_used": " ".join(used), "tool_ok": tool_ok,
                    "sources": " | ".join(sources[:5]),
                    "auto_match": auto_match(row["expected_answer"], answer),
                    "manual_correct": "", "human_score": "", "notes": "",
                    "seconds": round(time.perf_counter() - start, 1)})
        # save after EVERY question, so Ctrl+C keeps the questions already done
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(out)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(out)
    print(f"\nSaved {path} ({len(out)} questions). Now review it manually (manual_correct, human_score).")


def compute_summary(rows, mode):
    """Metrics from the reviewed rows (a dict, also saved as JSON)."""
    def block(rs):
        rev = [r for r in rs if r["manual_correct"].strip().lower() in ("yes", "no")]
        d = {"questions": len(rs), "reviewed": len(rev)}
        if rev:
            ok = sum(r["manual_correct"].strip().lower() == "yes" for r in rev)
            d["success_rate"] = round(ok / len(rev), 3)
        d["auto_match_hint"] = sum(r["auto_match"] == "yes" for r in rs)
        if mode == "agent" and rs:
            d["avg_steps"] = round(sum(int(r["steps"]) for r in rs) / len(rs), 2)
            d["tool_accuracy"] = round(sum(r["tool_ok"] == "yes" for r in rs) / len(rs), 3)
            d["status_counts"] = {s: sum(r["status"] == s for r in rs) for s in sorted({r["status"] for r in rs})}
        secs = [float(r["seconds"]) for r in rs if (r.get("seconds") or "").strip()]
        if secs:                                            # files from before this column have none
            d["avg_seconds"] = round(sum(secs) / len(secs), 1)
        scores = [int(r["human_score"]) for r in rs if r["human_score"].strip().isdigit()]
        if scores:
            d["human_score_avg"] = round(sum(scores) / len(scores), 2)
            d["human_rated"] = len(scores)
        return d
    result = {"mode": mode, "overall": block(rows), "by_type": {}}
    for t in sorted({r["type"] for r in rows}):
        result["by_type"][t] = block([r for r in rows if r["type"] == t])
    return result


def summary(mode, tag):
    """Print the metrics of the reviewed CSV file and save them as JSON."""
    with open(f"results/results_{mode}_{tag}.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    res = compute_summary(rows, mode)
    if res["overall"]["reviewed"] < res["overall"]["questions"]:
        print("WARNING: some rows are not reviewed. Success rate uses reviewed rows only.")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    path = f"results/evaluation_summary_{mode}_{tag}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2, ensure_ascii=False)
    print("Saved", path)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # run from the project root
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["agent", "baseline"], default="agent")
    p.add_argument("--csv", default="data/test_questions_30.csv")
    p.add_argument("--model", default="llama3")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--summary", action="store_true")
    p.add_argument("--retry-errors", action="store_true",
                   help="re-run only the questions that ended in an LLM/run error")
    a = p.parse_args()
    if a.summary:
        summary(a.mode, make_tag(a.csv, a.model))
    else:
        run(a.mode, a.csv, a.model, a.limit, a.retry_errors)
