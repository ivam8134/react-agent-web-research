"""Command-line interface of the ReAct agent.
Usage:  python src/main.py "Your question"      or      python src/main.py   (interactive)"""
import argparse
import os
from datetime import datetime

from agent import react, save_trace


def check_ollama(model):
    """Check that Ollama is running and the model is installed. Return True/False."""
    try:
        import ollama
        names = [m.get("model", m.get("name", "")) for m in ollama.list().get("models", [])]
    except Exception as e:
        print(f"Cannot reach Ollama: {e}")
        print("Fix: install it from https://ollama.com, then run:  ollama serve")
        return False
    if not any(n.startswith(model) for n in names):
        print(f"Model '{model}' is not installed. Run:  ollama pull {model}")
        return False
    return True


def run_one(question, model, max_steps):
    """Run the agent on one question and save its JSON trace in logs/."""
    result = react(question, model=model, max_steps=max_steps)
    os.makedirs("logs", exist_ok=True)
    path = "logs/trace_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json"
    save_trace(result, path)
    print(f"\n[status: {result['status']} | steps: {result['steps']} | trace saved: {path}]")


def main():
    parser = argparse.ArgumentParser(description="ReAct web-research agent (local LLM)")
    parser.add_argument("question", nargs="?", help="question to ask")
    parser.add_argument("--model", default="llama3")
    parser.add_argument("--max-steps", type=int, default=8)
    args = parser.parse_args()

    if not check_ollama(args.model):
        return
    if args.question:
        run_one(args.question, args.model, args.max_steps)
    else:
        while True:                                     # interactive mode
            q = input("\nQuestion (empty to quit): ").strip()
            if not q:
                break
            run_one(q, args.model, args.max_steps)


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # run from the project root
    main()
