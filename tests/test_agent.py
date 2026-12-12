"""Tests of the ReAct loop with a FAKE LLM (no Ollama needed). They test the loop logic, not the real model."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from agent import react, parse_output


def fake_llm(replies):
    """Return a chat function that gives the replies one by one."""
    it = iter(replies)
    return lambda messages, model: next(it)


def test_parse():
    assert parse_output('Thought: x\nAction: calc("2+2")')["tool"] == "calc"
    assert parse_output("Final Answer: 4")["kind"] == "final"
    assert parse_output("blah")["kind"] == "invalid"

def test_calc_then_final():
    llm = fake_llm(['Thought: compute\nAction: calc("0.17*2350")', "Thought: done\nFinal Answer: 399.5"])
    r = react("17% of 2350?", chat_fn=llm, verbose=False)
    assert r["answer"] == "399.5" and r["status"] == "ok" and r["steps"] == 2
    assert r["trace"][0]["observation"] == "399.5"

def test_unknown_tool_and_invalid_output():
    llm = fake_llm(['Action: hack("x")', "I do not know", "Final Answer: unknown"])
    r = react("q", chat_fn=llm, verbose=False)
    assert "Unknown tool" in r["trace"][0]["observation"]
    assert r["trace"][1]["action"] == "invalid_output"

def test_max_steps_stops_loop():
    llm = lambda messages, model: 'Thought: again\nAction: calc("1+1")'
    r = react("q", max_steps=4, chat_fn=llm, verbose=False)
    assert r["status"] == "max_steps" and r["steps"] == 4
    assert "already did" in r["trace"][1]["observation"]   # repeated action detected

def test_answer_without_tools_is_flagged():
    r = react("q", chat_fn=fake_llm(["Final Answer: Paris"]), verbose=False)
    assert r["status"] == "answered_without_tools"

def test_llm_error_is_handled():
    def broken(messages, model): raise ConnectionError("Ollama down")
    r = react("q", chat_fn=broken, verbose=False)
    assert r["status"] == "llm_error"


def test_on_step_callback_receives_every_step():
    """The web app relies on on_step being called once per trace entry, in order."""
    replies = iter(['Thought: compute.\nAction: calc("2+2")',
                    'Thought: I now know the final answer.\nFinal Answer: 4'])
    seen = []
    result = react("What is 2+2?", chat_fn=lambda m, model: next(replies), verbose=False,
                   on_step=seen.append)
    assert [e["step"] for e in seen] == [1, 2]
    assert seen[-1]["final_answer"] == "4" and result["answer"] == "4"
