"""Web interface of the ReAct agent (Gradio).

Usage (from the project root):   python src/app.py      then open http://127.0.0.1:7860

The page shows every Thought -> Action -> Observation step as soon as it happens, then the
final answer, its status and its sources. Each run is also saved as a JSON trace in logs/.
"""
import os
import queue
import threading
from datetime import datetime

import gradio as gr

from agent import react, save_trace

EXAMPLES = [
    "What is the capital city of Burkina Faso?",
    "Which river is longer: the Danube or the Rhine?",
    "What is the currency of the country that hosted the 2016 Summer Olympics?",
    "Compute 17% of 2350.",
]


def format_step(entry):
    """Turn one trace entry into a short Markdown block for the page."""
    lines = [f"**Step {entry['step']}**"]
    if entry.get("thought"):
        lines.append(f"- *Thought:* {entry['thought']}")
    if entry.get("action") == "final_answer":
        lines.append(f"- *Final Answer:* **{entry['final_answer']}**")
    elif entry.get("action") == "invalid_output":
        lines.append("- *The model's reply had the wrong format; it was asked again.*")
    elif entry.get("action"):
        lines.append(f"- *Action:* `{entry['action']}`")
    if entry.get("observation"):
        obs = entry["observation"]
        obs = obs[:600] + (" ..." if len(obs) > 600 else "")
        lines.append(f"- *Observation:* {obs}")
    return "\n".join(lines)


def run_agent(question, model, max_steps):
    """Run the agent in a background thread and yield the page content after every step."""
    question = (question or "").strip()
    if not question:
        yield "Please type a question.", ""
        return
    steps_q = queue.Queue()
    holder = {}

    def worker():
        try:
            holder["result"] = react(question, model=model, max_steps=int(max_steps),
                                     verbose=False, on_step=steps_q.put)
        except Exception as e:                      # never crash the page
            holder["error"] = str(e)
        steps_q.put(None)                           # end marker

    threading.Thread(target=worker, daemon=True).start()
    shown = []
    while True:
        entry = steps_q.get()
        if entry is None:
            break
        shown.append(format_step(entry))
        yield "\n\n".join(shown), "*Running...*"

    if "error" in holder:
        yield "\n\n".join(shown), f"**Error:** {holder['error']}"
        return
    result = holder["result"]
    os.makedirs("logs", exist_ok=True)
    path = "logs/trace_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json"
    save_trace(result, path)
    sources = "\n".join(f"- {u}" for u in result["sources"][:5]) or "- (none)"
    summary = (f"### Answer\n{result['answer']}\n\n"
               f"**Status:** {result['status']} | **Steps:** {result['steps']} | "
               f"**Tools:** {', '.join(result['tools_used']) or 'none'}\n\n"
               f"**Sources:**\n{sources}\n\n*Trace saved to `{path}`*")
    yield "\n\n".join(shown) or "(no steps)", summary


def build_app():
    """Create the Gradio page."""
    with gr.Blocks(title="ReAct Web Research Agent", analytics_enabled=False) as demo:
        gr.Markdown("# ReAct Web Research Agent\n"
                    "Local Llama 3 (Ollama) with three tools: **search**, **read**, **calc**. "
                    "The reasoning is shown step by step (Thought → Action → Observation).")
        with gr.Row():
            question = gr.Textbox(label="Question", scale=4,
                                  placeholder="e.g. Which river is longer: the Danube or the Rhine?")
            ask = gr.Button("Ask", variant="primary", scale=1)
        with gr.Row():
            model = gr.Textbox(label="Ollama model", value="llama3")
            max_steps = gr.Slider(1, 8, value=8, step=1, label="Max steps")
        gr.Examples(EXAMPLES, inputs=question)
        with gr.Row():
            steps_box = gr.Markdown(label="Reasoning")
            answer_box = gr.Markdown(label="Result")
        ask.click(run_agent, [question, model, max_steps], [steps_box, answer_box])
        question.submit(run_agent, [question, model, max_steps], [steps_box, answer_box])
    return demo


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # run from the project root
    build_app().launch()
