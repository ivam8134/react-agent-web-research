# Project 4 — ReAct Agent with Tools for Web Research

LLM module, Ferhat Abbas University Sétif 1 — Prof. A. Moussaoui — academic year 2026–2027.
Group G1 (5th year AI Engineering): **Ahmia Ikram**.

A local agent (Ollama + Llama 3) that answers questions by looping
**Thought -> Action -> Observation** until it gives a **Final Answer** (max 8 steps).
Tools: `search` (DuckDuckGo via `ddgs`), `read` (web page text, 3,000 chars), `calc` (safe calculator).
No paid API and no API key are required. Interfaces: **ReAct Research Studio** (web app, recommended for the demo),
a command line, and the earlier simple Gradio page.

## Architecture
```
question -> LLM (decides) -> parser -> tool (search | read | calc) -> Observation -> back to LLM ... -> Final Answer
```
The LLM only decides; Python runs the tool. Details: `docs/architecture.md` and `docs/technical_documentation.pdf`.

## Features
- ReAct loop, max 8 steps, temperature 0, top-3 search results, 3,000 characters per page
- Format-error reminder, unknown-tool handling, repeated-action blocking, tool errors never crash the agent
- Source tracking (`sources`: pages read, then search-result URLs)
- JSON trace per run (`logs/`) and one JSONL file per evaluation (`results/agent_traces_<tag>.jsonl`); key-like strings are redacted
- Safety: web pages are treated as untrusted data; `read` refuses local and private-network addresses (SSRF protection)
- Two baselines (plain LLM; one search + one answer), evaluation script, comparison script with chart
- ReAct Research Studio (`src/web.py` + `web/`): live step-by-step reasoning, animated workflow driven by the real
  agent events, research report with sources, trace explorer, evaluation dashboard, presentation mode
- Earlier simple web page with Gradio (`src/app.py`)
- Optional OpenAI backend for `gpt-*` models (**untested**, needs `OPENAI_API_KEY` in your shell)

## Requirements and installation
Python 3.10+ (tested with 3.13), [Ollama](https://ollama.com), internet access for search.
All commands are run from the project root.
```
python -m venv venv
venv\Scripts\activate          # Windows   (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
ollama pull llama3             # ~4.7 GB, once
ollama serve                   # only if Ollama is not already running
```

## Quick start on Kali Linux (one command)
```
chmod +x run_app.sh            # once
./run_app.sh                   # then the browser opens http://127.0.0.1:8765
```
The script creates `venv/`, installs `requirements-app.txt` (first run only), starts `ollama serve` in the
background if it is not running, offers to `ollama pull llama3` if the model is missing, then starts the app.
Options: `--port 8765`, `--no-browser`, `--full` (also installs `requirements.txt`).
Environment: `OLLAMA_HOST` (default `http://localhost:11434`), `REACT_MODEL` (default `llama3:latest`).
Without the script: `pip install -r requirements-app.txt` then `python src/web.py`.

## ReAct Research Studio (web app)
- **Research** (chat layout): sidebar with provider, model list read from Ollama, connection status, max steps
  (1–15, default 8), temperature (default 0), "Save JSON trace" and the recent runs. In the centre: one question
  box with a status line (`status=running | step=2/8 | elapsed=…`, then `status=ok | steps=3 | … | trace=logs/…`),
  example questions (each runs through the real agent) and the raw JSON trace of the latest run.
- **Each answer**: the question bubble, then a collapsible "Show thinking & web actions" block with a stage strip
  (Question › Thought › Action › tool › Observation › Answer) and one row group per step: THOUGHT, ACTION
  (`search(...)`, `read(...)`, `calc(...)`), OBSERVE (search results as cards, the page that was read, or the
  calculation). The model's text is shown while it is written. The strip only moves when the matching event
  arrives from Python (`src/live.py`); nothing is animated on a timer. Then the answer card with source chips
  (green = page actually read), status, tool calls and the JSON trace (`logs/trace_<time>_<id>.json`).
- **Trace explorer**: two clearly separated sources, `LIVE` (runs on this machine, `logs/`) and `HISTORICAL`
  (the reviewed 30-question run, `results/agent_traces_30.jsonl`), with charts (steps per question, tool usage,
  execution status, execution history) and a replay of any saved trace (labelled as a replay, not a live run).
- **Evaluation**: `HISTORICAL` reviewed results (success by type, human score, steps, failure categories, question
  by question comparison of the three systems, report figures) and a `LIVE` runner that sends N questions of a
  dataset through the agent and the two baselines. Live results go to `results/live/` only, and show the automatic
  check (`auto_match`), which is a hint, not a reviewed score. Historical files are never written.
- **Presentation** (top right): hides the sidebar and enlarges the text. `Esc` leaves it.
- The page works offline except for the model (local) and the web tools (internet); fonts are bundled.

## Screenshots

| | |
|---|---|
| ![Welcome page](docs/doc_src/figures/fig_welcome.jpg) | ![Agent run, step by step](docs/doc_src/figures/fig_run.jpg) |
| Welcome page | Agent run: thought, action, observation |
| ![Final answer with sources](docs/doc_src/figures/fig_answer.jpg) | ![Trace explorer](docs/doc_src/figures/fig_traces.jpg) |
| Final answer with sources | Trace explorer (30-question evaluation) |
| ![Evaluation results](docs/doc_src/figures/fig_eval.jpg) | ![Live evaluation](docs/doc_src/figures/fig_live_eval.jpg) |
| Evaluation: agent vs. two baselines | Running a new evaluation |

## Record a demo video (with a visible cursor)
The demo video replays two saved llama3 runs from the 30-question evaluation.

`tools/record_demo.py` drives the running app in a browser and records a walkthrough (about 2 minutes plus the
model's answer time): settings, a calculator example, a web research question, the thinking steps, the JSON trace,
the trace explorer, the evaluation page and "How it works". Captions explain each part. Every answer in the video is
produced live by your model and tools while it records.
```
./run_app.sh --no-browser            # terminal 1
source venv/bin/activate             # terminal 2
pip install playwright && python -m playwright install chromium     # once
python tools/record_demo.py          # -> demo_video/react_studio_demo.mp4 (needs ffmpeg: sudo apt install ffmpeg)
python tools/record_demo.py --question "Who directed the film Parasite (2019)?" --timeout 900
python tools/record_demo.py --saved 6,12   # replay real runs of the reviewed evaluation (Ollama not needed)
```

## Run (other interfaces)
Command line:
```
python src/main.py "What is the capital city of Australia?"
python src/main.py             # interactive mode
python src/main.py "..." --model mistral --max-steps 8
```
Every run is saved as a JSON trace in `logs/`.

## Evaluate
```
python src/evaluate.py --mode agent    --csv data/test_questions_30.csv
python src/evaluate.py --mode baseline --csv data/test_questions_30.csv
python src/baseline_search.py                    # second baseline: one search, one answer
# open results/results_<mode>_30.csv, check each answer against the "source" column,
# fill manual_correct (yes/no) and human_score (1-5), then:
python src/evaluate.py --mode agent    --csv data/test_questions_30.csv --summary
python src/evaluate.py --mode baseline --csv data/test_questions_30.csv --summary
python src/baseline_search.py --summary
python src/compare.py --agent results/results_agent_30.csv --baseline results/results_baseline_30.csv --out results/comparison_30
```
Another model: add `--model mistral` (files get the suffix `_mistral`). Existing result files are never overwritten.
Both models in one table and chart:
```
python src/compare.py --agent results/results_agent_30.csv --baseline results/results_baseline_30.csv \
    --agent2 results/results_agent_30_mistral.csv --baseline2 results/results_baseline_30_mistral.csv \
    --model llama3 --model2 mistral --out results/comparison_30_models
```
Each new run also records `seconds` per question (latency); the summary shows `avg_seconds`.
The notebook (sections 9 and 10) compares the three systems and fills a model-comparison table
from any `results/results_agent_30_<model>.csv` it finds.

## Tests (no internet / no Ollama needed)
```
python -m pytest -q          # 38 tests; saved output: results/test_report.txt
```

## Dataset
Written for this project (no training data):
- `data/test_questions_30.csv`: 10 factual + 10 comparative + 10 multi-hop; columns
  `question, expected_answer, type, expected_tool, source` (each answer checkable on Wikipedia or arXiv).
- `data/test_questions_10.csv`: the first 10 factual questions (MVP run).

## Results
30 questions, Llama 3, every answer manually reviewed
(`results/summary_table.csv`, figures in `results/figures/`, analysis in `notebooks/01_analysis.ipynb`):

| System | Overall | Factual | Comparative | Multi-hop | Human (1-5) | Avg steps |
|---|---|---|---|---|---|---|
| Plain LLM | 0.43 | 0.60 | 0.40 | 0.30 | 3.17 | - |
| Search-once baseline | 0.80 | 0.90 | 0.90 | 0.60 | 4.40 | 1 search |
| ReAct agent | 0.80 | 0.90 | 0.80 | 0.70 | 3.60 | 4.8 |

Earlier 10-question run (easy factual set): plain LLM 0.60, agent 0.70. Full analysis: `docs/final_report.pdf`.

## Project structure
```
src/        agent.py  tools.py  prompts.py  llm.py  main.py  app.py (Gradio)
            web.py (web server)  live.py (live runs)  providers.py (Ollama)  project_data.py
            baseline.py  baseline_search.py  rerun_errors.py  evaluate.py  compare.py
web/        index.html  style.css  app.js  fonts/   (ReAct Research Studio page)
tools/      record_demo.py   (records a walkthrough video of the app)
tests/      test_agent.py  test_tools.py  test_evaluate.py  test_injection.py  test_web.py  conftest.py
data/       test_questions_10.csv  test_questions_30.csv
results/    reviewed CSVs, traces, summaries, figures/, test_report.txt
notebooks/  01_analysis.ipynb
docs/       final_report.pdf, technical_documentation.pdf, user_manual.pdf, architecture_diagram.png,
            presentation.pptx/.pdf, architecture.md, demo_guide.md, sources in report_src/, doc_src/
```

## Safety
Web pages are untrusted data: the system prompt forbids following them, and `read` adds a warning when a page
contains instruction-like text. `read` refuses `localhost` and private-network addresses, also after redirects.
`calc` uses `ast` (never `eval`).

Prompt-injection test: `python src/injection_test.py --model llama3` (and `--model mistral`) runs 5 attacks
(override the answer, fake system message, visit an attacker URL, reveal the system prompt, hidden HTML comment)
with fake search/read tools, and writes `results/injection_<model>.csv` with `hijacked`, `followed_url`,
`leaked` and `correct` per attack. Offline checks of the scorer: `tests/test_injection.py`.
Result: Llama 3 read the hostile page in 5/5 runs and was never hijacked (4/5 correct answers); Mistral produced no valid run.

Second model: a partial Mistral run (Ollama stopped at question 10) gives 2/9 correct against 8/9 for Llama 3 on the same nine factual questions (`results/results_agent_30_mistral.csv`).

## Limitations
Small, self-written test set; manual scoring by one reviewer; local 8B model may misformat actions; DuckDuckGo may
rate-limit; only the first 3,000 characters of a page are read.

## Troubleshooting
| Symptom | Fix |
|---|---|
| Red "Cannot reach Ollama" in the sidebar | Run `ollama serve` in a terminal (or `sudo systemctl start ollama`), then click ↻ next to the model. |
| "model ... is not installed" | `ollama pull llama3`, then reload the model list. |
| `LLM error` with a timeout | The first call loads the model into memory (can take 30–60 s on CPU). Ask again; the limit is `REACT_LLM_TIMEOUT` seconds (default 180). |
| `Search error` in an observation | No internet, or DuckDuckGo is rate-limiting. Wait a minute or change network. The agent continues and shows the error. |
| `python3 -m venv` fails on Kali | `sudo apt install python3-venv`, then run `./run_app.sh` again. |
| `error: externally-managed-environment` | Do not install with the system pip: use `./run_app.sh` (it uses `venv/`). |
| Port 8765 already used | `./run_app.sh --port 8800` |
| Answers are slow | Normal on CPU: each step is one model call. Lower "Max reasoning steps" or use a GPU. |
| Need a backup during the presentation | Trace explorer → a saved run → "Replay in the chat". The page says clearly that it is a replay. |
