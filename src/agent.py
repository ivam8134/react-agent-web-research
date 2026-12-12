"""The ReAct agent: Thought -> Action -> Observation -> ... -> Final Answer."""
import json
import re
from datetime import datetime

from llm import chat
from prompts import SYSTEM_PROMPT, FORMAT_REMINDER
from tools import TOOLS

URL_RE = re.compile(r'https?://[^\s)>\]"\']+')
SECRET_RE = re.compile(r'(sk-[A-Za-z0-9_\-]{10,}|api[_-]?key\s*[=:]\s*\S+)', re.I)


def ask_llm(messages, model):
    """Send the conversation to the LLM and return its text reply.
    The stop word 'Observation:' prevents the model from inventing observations."""
    return chat(messages, model=model, stop=["Observation:"])


def clean_answer(text):
    """Remove format leftovers ('I now know the final answer.', 'Thought:') from a final answer."""
    text = re.sub(r'(?i)i now know the final answer\.?', '', text)
    text = re.sub(r'(?im)^\s*(thought|final answer)\s*:\s*', '', text)
    return " ".join(text.split()).strip()


def parse_output(text):
    """Read the model output. Returns a dict with kind = 'final', 'action' or 'invalid'."""
    action = re.search(r'Action:\s*(\w+)\((.*)\)\s*$', text, re.MULTILINE)
    finals = list(re.finditer(r'Final Answer:\s*', text, re.I))
    thought = re.search(r'Thought:\s*(.+)', text)
    thought = thought.group(1).strip() if thought else ""

    # If both exist, the one that comes first wins.
    if action and (not finals or action.start() < finals[0].start()):
        arg = action.group(2).strip().strip('"').strip("'")
        return {"kind": "action", "thought": thought, "tool": action.group(1), "arg": arg}
    if finals:
        # the model sometimes writes "Final Answer:" twice: the LAST one is the real answer
        answer = clean_answer(text[finals[-1].end():])
        if answer:
            return {"kind": "final", "thought": thought, "answer": answer}
    return {"kind": "invalid", "thought": thought}


def extract_urls(text):
    """Return the URLs written in a text (used to record the sources of an answer)."""
    return [u.rstrip('.,;') for u in URL_RE.findall(text)]


def redact(text):
    """Hide anything that looks like an API key before it is written to a log file."""
    return SECRET_RE.sub("[REDACTED]", text)


def react(question, model="llama3", max_steps=8, chat_fn=None, verbose=True, on_step=None,
          on_event=None):
    """Run the ReAct loop. Returns a dict: answer, status, steps, tools_used, sources, trace.
    chat_fn can replace the LLM (used by the tests).
    on_step, if given, is called with each trace entry as soon as it is complete (used by the web app).
    on_event, if given, is called as on_event(kind, data) at two moments inside a step, so a live
    view can show what the agent is doing right now: "thinking" (the LLM is called) and
    "tool_start" (the parsed action is about to be executed by Python)."""
    emit = on_event or (lambda kind, data: None)
    chat_fn = chat_fn or ask_llm
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "Question: " + question}]
    trace, tools_used, done_actions = [], [], set()
    read_urls, seen_urls = [], []                       # sources: pages read / pages returned by search
    answer, status = "Max steps reached. No reliable answer.", "max_steps"

    if verbose:
        print(f"\nQUESTION: {question}")

    for step in range(1, max_steps + 1):
        if verbose:
            print(f"\n--- Step {step}/{max_steps} ---")
        emit("thinking", {"step": step})
        try:
            text = chat_fn(messages, model)
        except Exception as e:                          # Ollama not running, model missing...
            answer, status = f"LLM error: {e}", "llm_error"
            break

        parsed = parse_output(text)
        entry = {"step": step, "thought": parsed["thought"], "action": None,
                 "tool": None, "tool_input": None, "observation": None}

        if parsed["kind"] == "final":                   # the model is done
            answer = parsed["answer"]
            status = "ok" if tools_used else "answered_without_tools"
            entry["action"] = "final_answer"
            entry["final_answer"] = answer
            trace.append(entry)
            if on_step:
                on_step(entry)
            if verbose:
                print(f"Thought : {parsed['thought']}")
                print(f"FINAL ANSWER: {answer}")
            break

        if parsed["kind"] == "invalid":                 # wrong format: ask again
            observation = FORMAT_REMINDER
            entry["action"] = "invalid_output"
        else:
            tool, arg = parsed["tool"], parsed["arg"]
            entry.update(action=f'{tool}("{arg}")', tool=tool, tool_input=arg)
            if tool not in TOOLS:                       # unknown tool name
                observation = f"Unknown tool '{tool}'. Available tools: search, read, calc."
            elif (tool, arg) in done_actions:           # same action again = loop
                observation = "You already did this exact action. Try something different or give the Final Answer."
            else:
                done_actions.add((tool, arg))
                tools_used.append(tool)
                emit("tool_start", {"step": step, "thought": parsed["thought"], "tool": tool, "arg": arg})
                if verbose:
                    print(f"Thought : {parsed['thought']}")
                    print(f"Action  : {tool}(\"{arg}\")")
                try:
                    observation = TOOLS[tool](arg)      # Python runs the tool
                except Exception as e:                  # a tool must never crash the agent
                    observation = f"Tool error: {e}"
                if tool == "read" and arg.startswith("http"):
                    read_urls.append(arg)
                elif tool == "search":
                    seen_urls.extend(extract_urls(observation))

        entry["observation"] = observation
        trace.append(entry)
        if on_step:
            on_step(entry)
        if verbose:
            print("Observation:", observation[:500] + ("..." if len(observation) > 500 else ""))

        # give the observation back to the model for the next decision
        messages.append({"role": "assistant", "content": text})
        messages.append({"role": "user", "content": "Observation: " + observation})

    if verbose and status == "max_steps":
        print("\n" + answer)
    sources = list(dict.fromkeys(read_urls + seen_urls))    # pages read first, no duplicates
    return {"question": question, "model": model, "answer": answer, "status": status,
            "steps": len(trace), "tools_used": tools_used, "sources": sources, "trace": trace}


def save_trace(result, path):
    """Save one run (question, every step, final answer, sources, status) as a readable JSON file."""
    result = dict(result, saved_at=datetime.now().isoformat(timespec="seconds"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(redact(json.dumps(result, ensure_ascii=False, indent=2)))


def append_trace_jsonl(result, path):
    """Append one run as ONE line of a JSONL file (all questions of an evaluation in one file)."""
    result = dict(result, saved_at=datetime.now().isoformat(timespec="seconds"))
    with open(path, "a", encoding="utf-8") as f:
        f.write(redact(json.dumps(result, ensure_ascii=False)) + "\n")
