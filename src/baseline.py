"""Baseline: the plain LLM answers WITHOUT any tool."""
from llm import chat
from prompts import BASELINE_PROMPT


def plain_answer(question, model="llama3"):
    """Ask the LLM directly (no search, no read, no calc)."""
    prompt = BASELINE_PROMPT.format(question=question)
    return chat([{"role": "user", "content": prompt}], model=model).strip()
