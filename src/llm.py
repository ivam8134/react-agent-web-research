"""One place to call the LLM. Default backend: local Ollama (free, no key).

Optional backend: OpenAI models (names starting with "gpt-") when the `openai` package is
installed and the OPENAI_API_KEY environment variable is set. The key is never stored in the
repository. NOTE: the OpenAI branch has NOT been tested in this project (no key was available).
"""
import os


def chat(messages, model="llama3", stop=None, temperature=0.0):
    """Send a list of {"role", "content"} messages and return the text reply (temperature 0 by default)."""
    if model.startswith("gpt-"):
        from openai import OpenAI                       # optional dependency
        if not os.environ.get("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY is not set (export it in your shell, never in the code).")
        resp = OpenAI().chat.completions.create(model=model, messages=messages,
                                                temperature=temperature, stop=stop)
        return resp.choices[0].message.content or ""
    import ollama
    options = {"temperature": float(temperature)}
    if stop:
        options["stop"] = stop
    return ollama.chat(model=model, messages=messages, options=options)["message"]["content"]
