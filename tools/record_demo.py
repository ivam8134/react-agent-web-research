"""Record a walkthrough video of ReAct Research Studio, with a visible mouse cursor.

The script drives the REAL app (start it first with ./run_app.sh): every answer in the video is
produced by your local model and the real tools while the video is being recorded.

Install once (inside the venv):
    pip install playwright
    python -m playwright install chromium
Record:
    python tools/record_demo.py                       # -> demo_video/react_studio_demo.mp4
    python tools/record_demo.py --question "Who directed the film Parasite (2019)?"
    python tools/record_demo.py --saved 9,6           # replay real runs of the reviewed evaluation (no Ollama)
Options: --url http://127.0.0.1:8765  --out demo_video  --timeout 600 (seconds to wait for one answer)
         --label "text shown at the top of every frame"   --chromium /path/to/chrome   --show (visible window)
The .mp4 needs ffmpeg (sudo apt install ffmpeg); without it the .webm recording is kept.
"""
import argparse
import os
import shutil
import subprocess
import time

from playwright.sync_api import sync_playwright

CURSOR_JS = r"""
(() => {
  if (window.__cursor) return; window.__cursor = true;
  const add = () => {
    const c = document.createElement('div');
    c.id = '__cursor';
    c.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 2l7 19 2.6-7.4L20 11z" fill="#2f2a47" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    c.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;transform:translate(-3px,-2px);transition:none';
    const ring = document.createElement('div');
    ring.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;border:3px solid #e2799f;opacity:0;transition:transform .35s, opacity .35s';
    document.body.append(c, ring);
    document.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    document.addEventListener('mousedown', e => {
      ring.style.left = e.clientX + 'px'; ring.style.top = e.clientY + 'px';
      ring.style.transition = 'none'; ring.style.transform = 'scale(.4)'; ring.style.opacity = '1';
      requestAnimationFrame(() => { ring.style.transition = 'transform .4s, opacity .4s'; ring.style.transform = 'scale(1.3)'; ring.style.opacity = '0'; });
    }, true);
    const cap = document.createElement('div');
    cap.id = '__caption';
    cap.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:2147483645;pointer-events:none;background:rgba(47,42,71,.88);color:#fff;font:600 15px system-ui,sans-serif;padding:9px 18px;border-radius:999px;opacity:0;transition:opacity .3s;max-width:80vw;text-align:center';
    document.body.append(cap);
    if (window.__label) {
      const l = document.createElement('div');
      l.textContent = window.__label;
      l.style.cssText = 'position:fixed;left:50%;top:6px;transform:translateX(-50%);z-index:2147483645;pointer-events:none;background:#ffe8d7;color:#a9551c;font:700 13px system-ui,sans-serif;padding:5px 14px;border-radius:999px;border:1px solid #ffc79e';
      document.body.append(l);
    }
  };
  if (document.body) add(); else document.addEventListener('DOMContentLoaded', add);
})();
"""


class Demo:
    def __init__(self, page):
        self.p = page
        self.x, self.y = 700, 450

    def caption(self, text, hold=1.2):
        self.p.evaluate("t => { const c = document.getElementById('__caption'); if (c) { c.textContent = t; c.style.opacity = t ? 1 : 0; } }", text)
        time.sleep(hold)

    def move_to(self, selector, nth=0, dx=0.5, dy=0.5):
        loc = self.p.locator(selector).nth(nth)
        loc.scroll_into_view_if_needed()
        time.sleep(0.3)
        box = loc.bounding_box()
        tx, ty = box["x"] + box["width"] * dx, box["y"] + box["height"] * dy
        self.p.mouse.move(tx, ty, steps=28)
        self.x, self.y = tx, ty
        time.sleep(0.25)
        return loc

    def click(self, selector, nth=0, pause=0.9):
        self.move_to(selector, nth)
        self.p.mouse.down(); time.sleep(0.08); self.p.mouse.up()
        time.sleep(pause)

    def type(self, selector, text):
        self.click(selector, pause=0.3)
        self.p.keyboard.type(text, delay=45)
        time.sleep(0.6)

    def scroll(self, dy, steps=12):
        for _ in range(steps):
            self.p.mouse.wheel(0, dy / steps)
            time.sleep(0.05)
        time.sleep(0.6)

    def wait_answers(self, n, timeout):
        self.p.wait_for_function(
            "n => document.querySelectorAll('#chat .answer-card:not(.hidden)').length >= n", arg=n, timeout=timeout * 1000)
        time.sleep(1.2)


def walkthrough(d, question, timeout):
    p = d.p
    d.caption("ReAct Research Studio: a ReAct agent with web search, page reading and a calculator", 2.5)
    d.move_to("#conn"); d.caption("The sidebar shows the Ollama connection and the installed model", 2)
    d.move_to("#model"); time.sleep(0.6)
    d.move_to("#maxSteps"); d.caption("Max reasoning steps and temperature (project defaults: 8 steps, temperature 0)", 2)
    d.move_to("#temperature"); time.sleep(0.6)

    d.caption("Example 1: a calculation. The model must choose the calc tool", 1.5)
    d.click(".ex >> nth=0", pause=0.5)
    d.caption("The model's text appears while it writes; Python then runs the chosen tool", 0.5)
    d.wait_answers(1, timeout)
    d.caption("Final answer with its status and the number of tool calls", 2)
    d.click("#chat .exchange >> nth=0 >> summary", pause=1)
    d.caption("Show thinking & web actions: every Thought, Action and Observation", 3)

    d.caption("Example 2: a research question that needs the web", 1.2)
    d.type("#q", question)
    p.keyboard.press("Enter")
    d.caption("Thought → Action → Observation, repeated until a final answer", 1)
    d.wait_answers(2, timeout)
    d.click("#chat .exchange >> nth=1 >> summary", pause=1)
    d.caption("Search results are shown as cards; a page the agent opened is marked", 1)
    d.move_to("#chat .exchange >> nth=1 >> .tsteps"); d.scroll(500); d.scroll(500)
    d.move_to("#chat .answer-card >> nth=1")
    d.caption("The answer comes with its sources (green = page actually read)", 2.5)
    d.move_to("#statusbox"); d.caption("Status line: steps, time and the saved JSON trace file", 2.5)

    d.click("#chat .answer-card >> nth=1 >> [data-a=json]", pause=1)
    d.caption("The complete JSON trace of this run", 2.5)
    d.move_to("#modalBody"); d.scroll(600); d.scroll(-600)
    d.click("#modalClose")

    d.click(".nav-item[data-view=traces]", pause=1.2)
    d.caption("Trace explorer, LIVE: the runs made on this machine", 2)
    d.click(".run-item", pause=1.2)
    d.scroll(500); d.scroll(-500)
    d.click("#traceTabs .tab[data-src=hist]", pause=1.5)
    d.caption("HISTORICAL: the 30 traces of the reviewed evaluation, kept separate from live runs", 2.5)
    d.click(".run-item >> nth=7", pause=1.2)
    d.scroll(600); d.scroll(-600)

    d.click(".nav-item[data-view=eval]", pause=1.5)
    d.caption("Evaluation: the reviewed results, agent vs plain LLM vs search once", 2.5)
    d.move_to(".kpi >> nth=2"); time.sleep(1)
    d.scroll(450); d.caption("Success rate and human score by question type", 2)
    d.scroll(450); d.caption("Steps per question and why the agent failed", 2)
    d.scroll(400)
    d.click("#qFilters .filter[data-f=agentwrong]", pause=1.2)
    d.caption("Question by question: the answers of the three systems side by side", 1)
    d.click("#qTable .qrow >> nth=1", pause=2.5)
    d.scroll(700); d.caption("A new evaluation can also be run live; its results are saved apart", 2.5)

    d.click(".nav-item[data-view=about]", pause=1.5)
    d.caption("How it works: the model decides, Python acts, the observation comes back", 3)
    d.scroll(500); time.sleep(1.5)
    d.click(".nav-item[data-view=research]", pause=1)
    d.caption("", 0.5)


def walkthrough_saved(d, indexes):
    """Same tour, but the research examples are REPLAYS of real runs saved in results/agent_traces_30.jsonl
    (the reviewed llama3 evaluation). No model is called; the page labels every replay as a stored trace."""
    p = d.p
    d.caption("ReAct Research Studio: a ReAct agent with web search, page reading and a calculator", 2.5)
    d.move_to("#maxSteps"); d.caption("Settings: model, max reasoning steps (8) and temperature (0)", 2)
    d.move_to("#temperature"); time.sleep(0.6)
    d.move_to("#examples"); d.caption("Example questions run through the agent; here we replay real saved llama3 runs", 2.5)
    for k, idx in enumerate(indexes):
        d.click(".nav-item[data-view=traces]", pause=1)
        if k == 0:
            d.caption("Trace explorer: every run is stored as JSON", 1.5)
        d.click("#traceTabs .tab[data-src=hist]", pause=1.5)
        if k == 0:
            d.caption("HISTORICAL: the 30 runs of the reviewed llama3 evaluation", 2)
        d.click(".run-item", nth=idx, pause=1.2)
        d.caption("Replay this real run step by step in the chat", 1)
        d.click("#runDetail [data-a=replay]", pause=0.5)
        d.caption("Thought → Action → Observation, exactly as llama3 produced it during the evaluation", 0.3)
        d.wait_answers(k + 1, 120)
        ex = f"#chat .exchange >> nth={k}"
        d.move_to(ex + " >> .tsteps"); d.caption("Every Thought, Action and Observation of the saved run", 1)
        d.scroll(450); d.scroll(450)
        d.move_to(f"#chat .answer-card >> nth={k}"); d.caption("The final answer with its sources (green = page actually read)", 2.5)
        d.move_to("#statusbox"); d.caption("Status line: status, number of steps", 1.8)
        if k == 0:
            d.click(f"#chat .answer-card >> nth={k} >> [data-a=json]", pause=1)
            d.caption("The complete JSON trace of this run", 2.5)
            d.move_to("#modalBody"); d.scroll(600); d.scroll(-600)
            d.click("#modalClose")

    d.click(".nav-item[data-view=eval]", pause=1.5)
    d.caption("Evaluation: the reviewed results, agent vs plain LLM vs search once", 2.5)
    d.move_to(".kpi >> nth=2"); time.sleep(1)
    d.scroll(450); d.caption("Success rate and human score by question type", 2)
    d.scroll(450); d.caption("Steps per question and why the agent failed", 2)
    d.scroll(400)
    d.click("#qFilters .filter[data-f=agentwrong]", pause=1.2)
    d.caption("Question by question: the answers of the three systems side by side", 1)
    d.click("#qTable .qrow >> nth=1", pause=2.5)
    d.scroll(700); d.caption("A new evaluation can also be run live; its results are saved apart", 2.5)
    d.click(".nav-item[data-view=about]", pause=1.5)
    d.caption("How it works: the model decides, Python acts, the observation comes back", 3)
    d.scroll(500); time.sleep(1.5)
    d.caption("", 0.5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://127.0.0.1:8765")
    ap.add_argument("--out", default="demo_video")
    ap.add_argument("--question", default="Which river is longer: the Danube or the Rhine?")
    ap.add_argument("--timeout", type=int, default=600, help="seconds to wait for one answer")
    ap.add_argument("--label", default="", help="text shown at the top of every frame")
    ap.add_argument("--chromium", default=None, help="path of a Chromium binary (optional)")
    ap.add_argument("--show", action="store_true", help="show the browser window while recording")
    ap.add_argument("--saved", default="", help="replay saved evaluation runs instead of asking live, e.g. --saved 9,6 "
                    "(row numbers from 0 in results/agent_traces_30.jsonl); Ollama is not needed")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    size = {"width": 1440, "height": 900}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not a.show, executable_path=a.chromium)
        ctx = browser.new_context(viewport=size, record_video_dir=a.out, record_video_size=size)
        ctx.add_init_script(f"window.__label = {a.label!r};" + CURSOR_JS)
        page = ctx.new_page()
        url = a.url + ("/?replay=1" if a.saved else "")
        page.goto(url)
        page.evaluate("() => { localStorage.clear(); }")
        page.reload()
        page.wait_for_selector("#examples .ex")
        time.sleep(1.5)
        try:
            if a.saved:
                walkthrough_saved(Demo(page), [int(i) for i in a.saved.split(",")])
            else:
                walkthrough(Demo(page), a.question, a.timeout)
        finally:
            video = page.video.path()
            ctx.close()
            browser.close()
    final = os.path.join(a.out, "react_studio_demo")
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "22", "-movflags", "+faststart", final + ".mp4"], check=True)
        os.remove(video)
        print("Saved", final + ".mp4")
    else:
        os.replace(video, final + ".webm")
        print("Saved", final + ".webm (install ffmpeg for .mp4)")


if __name__ == "__main__":
    main()
