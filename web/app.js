/* ReAct Research Studio: front end.
   Every step shown on the Research page comes from an event sent by the Python agent while it runs
   (see src/live.py). Nothing is simulated: if the model or a tool fails, the failure is shown. */
"use strict";

// ---------------------------------------------------------------- helpers
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const html = (s) => { const t = document.createElement("template"); t.innerHTML = s.trim(); return t.content.firstElementChild; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function domain(u) { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } }
function linkify(text) {
  return esc(text).replace(/(https?:\/\/[^\s<)\]"']+)/g, (u) => `<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`);
}
async function getJSON(url) {
  const r = await fetch(url);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
async function streamPost(url, body, onEvent) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) { const j = await res.json().catch(() => ({})); throw new Error(j.error || res.statusText); }
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i); buf = buf.slice(i + 1);
      if (line.trim()) onEvent(JSON.parse(line));
    }
  }
}
let toastTimer;
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.add("hidden"), 3200);
}
function jsonHighlight(obj) {
  return esc(JSON.stringify(obj, null, 2)).replace(
    /(&quot;(?:\\.|[^&]|&(?!quot;))*?&quot;)(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?)/g,
    (m, str, colon, bool, num) => str ? (colon ? `<span class="jk">${str}</span>${colon}` : `<span class="js">${str}</span>`)
      : bool ? `<span class="jb">${bool}</span>` : `<span class="jn">${num}</span>`);
}
const TOOL_ICON = { search: "⌕", read: "▤", calc: "∑" };
const STATUS = {
  ok: ["ok", "Answered with tools"], answered_without_tools: ["warn", "Answered without tools"],
  max_steps: ["bad", "Step limit reached"], llm_error: ["bad", "LLM error"], stopped: ["warn", "Stopped"],
};
const statusInfo = (s) => STATUS[s] || ["warn", s || "unknown"];
const dotClass = (s) => ({ ok: "ok", bad: "bad", warn: "warn" }[statusInfo(s)[0]]);

// ---------------------------------------------------------------- settings
const S = { config: null, status: null, run: null, timer: null, view: "research" };
const DEFAULTS = { provider: "ollama", model: "", maxSteps: 8, temperature: 0, saveTrace: true };
let settings = Object.assign({}, DEFAULTS, JSON.parse(localStorage.getItem("react-settings") || "{}"));
function saveSettings() { localStorage.setItem("react-settings", JSON.stringify(settings)); updateChip(); }
function updateChip() {
  $("#modelChip").textContent = `${settings.model || "no model"} · ${settings.provider}`;
  $("#maxStepsNum").value = settings.maxSteps; $("#maxSteps").value = settings.maxSteps;
  $("#temperatureNum").value = Number(settings.temperature).toFixed(1); $("#temperature").value = settings.temperature;
}

async function checkStatus() {
  const conn = $("#conn");
  conn.className = "conn"; $(".conn-text", conn).textContent = "Checking Ollama…";
  let st;
  try { st = await getJSON(`/api/status?provider=${encodeURIComponent(settings.provider)}`); }
  catch (e) { st = { ok: false, models: [], error: String(e) }; }
  S.status = st;
  const sel = $("#model");
  const models = st.models.length ? st.models : [settings.model || S.config.default_model];
  if (settings.model && !models.includes(settings.model)) models.unshift(settings.model);
  sel.innerHTML = models.map((m) => `<option>${esc(m)}</option>`).join("");
  if (!settings.model || !models.includes(settings.model)) {
    settings.model = models.includes(S.config.default_model) ? S.config.default_model
      : (models.find((m) => m.startsWith("llama3")) || models[0]);
  }
  sel.value = settings.model;
  if (new URLSearchParams(location.search).has("replay")) {   // video of saved runs: no model is called
    conn.className = "conn"; $(".conn-text", conn).textContent = "Replay mode: saved llama3 runs, no live model call";
    saveSettings(); return;
  }
  if (st.ok) {
    conn.className = "conn ok";
    const has = st.models.includes(settings.model);
    $(".conn-text", conn).textContent = `Connected${st.version ? " · v" + st.version : ""} · ${st.models.length} model(s)` +
      (has ? "" : " · selected model not installed");
    if (!has) conn.className = "conn bad";
  } else {
    conn.className = "conn bad";
    $(".conn-text", conn).textContent = st.error || "Ollama is not reachable";
  }
  saveSettings();
}

function initSettings() {
  $("#provider").innerHTML = S.config.providers.map((p) => `<option value="${esc(p.name)}">${esc(p.label)}</option>`).join("");
  $("#provider").value = settings.provider;
  $("#maxSteps").value = settings.maxSteps;
  $("#temperature").value = settings.temperature;
  $("#saveTrace").checked = settings.saveTrace;
  $("#provider").onchange = (e) => { settings.provider = e.target.value; checkStatus(); };
  $("#model").onchange = (e) => { settings.model = e.target.value; checkStatus(); };
  const clamp = (v, lo, hi, d) => (isNaN(v) ? d : Math.max(lo, Math.min(hi, v)));
  $("#maxSteps").oninput = $("#maxStepsNum").onchange = (e) => { settings.maxSteps = clamp(Math.round(+e.target.value), 1, 15, 8); saveSettings(); };
  $("#temperature").oninput = $("#temperatureNum").onchange = (e) => { settings.temperature = clamp(+e.target.value, 0, 1, 0); saveSettings(); };
  $$(".mini[data-reset]").forEach((b) => (b.onclick = () => { if (b.dataset.reset === "steps") settings.maxSteps = 8; else settings.temperature = 0; saveSettings(); }));
  $("#saveTrace").onchange = (e) => { settings.saveTrace = e.target.checked; saveSettings(); };
  $("#btnRefreshModels").onclick = checkStatus;
  $("#btnReset").onclick = () => {
    settings = Object.assign({}, DEFAULTS, { model: S.config.default_model });
    $("#maxSteps").value = 8; $("#temperature").value = 0; $("#saveTrace").checked = true; $("#provider").value = "ollama";
    checkStatus(); toast("Settings reset to the project defaults");
  };
  updateChip();
}

// ---------------------------------------------------------------- navigation
function showView(name) {
  S.view = name;
  $$(".view").forEach((v) => v.classList.toggle("hidden", v.id !== "view-" + name));
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  if (name === "traces") loadTraces();
  if (name === "eval") loadEval();
  $(".main").scrollTop = 0;
}

// ---------------------------------------------------------------- observation rendering (shared)
function parseSearch(obs) {
  const out = []; const re = /^\s*(\d+)\.\s(.*)\n\s*URL:\s*(\S*)\n\s*Snippet:\s*([\s\S]*?)(?=\n\s*\d+\.\s|$)/gm;
  let m; while ((m = re.exec(obs))) out.push({ title: m[2].trim(), url: m[3].trim(), snippet: m[4].trim() });
  return out;
}
function obsHTML(entry, readUrls) {
  const obs = entry.observation || "";
  if (entry.action === "invalid_output")
    return `<div class="muted small">The reply did not follow the Thought/Action format. The agent sent this reminder:</div><pre class="obs-raw">${esc(obs)}</pre>`;
  if (entry.tool === "search") {
    const res = parseSearch(obs);
    if (!res.length) return `<pre class="obs-raw">${esc(obs)}</pre>`;
    return `<div class="results">${res.map((r) => {
      const opened = readUrls.has(r.url);
      return `<div class="result${opened ? " opened" : ""}" data-url="${esc(r.url)}">
        <div class="rt">${esc(r.title)}${opened ? '<span class="pill">opened by agent</span>' : ""}</div>
        <div class="ru"><a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.url)}</a></div>
        <div class="rs">${esc(r.snippet)}</div></div>`;
    }).join("")}</div>`;
  }
  if (entry.tool === "read") {
    const warn = obs.startsWith("WARNING");
    return `<div class="src">▤ <a href="${esc(entry.tool_input)}" target="_blank" rel="noopener noreferrer">${esc(entry.tool_input)}</a>
      ${warn ? '<span class="pill warn">instruction-like text flagged</span>' : ""}</div><pre class="obs-raw">${esc(obs.replace(/^WARNING:[^\n]*\n/, ""))}</pre>`;
  }
  if (entry.tool === "calc" && !/error/i.test(obs))
    return `<div class="calc-box"><span>${esc(entry.tool_input)}</span><span class="eq">=</span><span class="res">${esc(obs)}</span></div>`;
  return `<pre class="obs-raw">${esc(obs)}</pre>`;
}
function stepRows(entry, readUrls = new Set()) {
  let r = "";
  if (entry.thought) r += `<div class="trow"><span class="lbl l-thought">Thought</span><div>${esc(entry.thought)}</div></div>`;
  if (entry.action === "final_answer") {
    r += `<div class="trow"><span class="lbl l-action">Action</span><div class="mono">Final Answer</div></div>`;
  } else {
    if (entry.tool) r += `<div class="trow"><span class="lbl l-action">Action</span><div class="mono">${esc(entry.tool)}(${esc(entry.tool_input)})</div></div>`;
    else r += `<div class="trow"><span class="lbl l-warn">Action</span><div class="muted">no valid action in the reply</div></div>`;
    const warn = /^(Unknown tool|You already did)/.test(entry.observation || "");
    r += `<div class="trow"><span class="lbl ${warn ? "l-warn" : "l-obs"}">Observe</span><div class="obs-box">${obsHTML(entry, readUrls)}</div></div>`;
  }
  return `<div class="tstep" data-step="${entry.step}"><div class="tnum">${entry.step}</div><div class="tbody">${r}</div></div>`;
}
function stepCard(entry, readUrls = new Set()) { return html(`<div class="trace-card">${stepRows(entry, readUrls)}</div>`); }
function readSet(trace) { return new Set((trace || []).filter((e) => e.tool === "read").map((e) => e.tool_input)); }
function openJSON(obj, name) {
  $("#modalTitle").textContent = name;
  $("#modalBody").innerHTML = jsonHighlight(obj);
  const a = $("#modalDownload"); a.href = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" })); a.download = name;
  $("#modal").classList.remove("hidden");
}

// ---------------------------------------------------------------- research chat
const STAGES = [["question", "Question"], ["thought", "Thought"], ["action", "Action"], ["tool", "Tool"], ["obs", "Observation"], ["final", "Answer"]];
function setStatus(t) { $("#statusbox").textContent = t; }

function newExchange(question, tag = "") {
  $("#hero").classList.add("hidden");
  const el = html(`<div class="exchange">
    <div class="u-row">${tag}<div class="u-bubble">${esc(question)}</div></div>
    <div class="a-row"><div class="avatar">R</div><div class="a-col">
      <details class="think" open><summary><span class="sum-title">Show thinking &amp; web actions</span><span class="sum-meta"><span class="spinner"></span> starting</span></summary>
        <div class="strip">${STAGES.map(([k, l]) => `<span class="stg" data-k="${k}">${l}</span>`).join('<i class="arr">›</i>')}<span class="loopc"></span></div>
        <div class="tsteps"></div></details>
      <div class="answer-card hidden"></div>
    </div></div></div>`);
  $("#chat").appendChild(el);
  el.scrollIntoView({ behavior: "smooth", block: "start" });
  return { el, reads: new Set(), searches: 0, steps: 0, ranTool: null, t0: performance.now() };
}
function stage(x, k, state = "active") {
  $$(".stg.active", x.el).forEach((s) => { s.classList.remove("active"); s.classList.add("done"); });
  const s = $(`.stg[data-k="${k}"]`, x.el);
  if (s) { s.classList.remove("done", "fail", "warn"); s.classList.add(state); }
}
function meta(x, text, spin = true) { $(".sum-meta", x.el).innerHTML = (spin ? '<span class="spinner"></span> ' : "") + esc(text); }

// apply one agent event to an exchange (live runs and replays of saved traces use the same code)
function applyEvent(x, ev, maxSteps) {
  const box = $(".tsteps", x.el);
  switch (ev.type) {
    case "run_start": stage(x, "question"); meta(x, "question sent to the model"); break;
    case "thinking": {
      x.steps = ev.step; stage(x, "thought");
      if (ev.step > 1) $(".loopc", x.el).textContent = `↻ loop ${ev.step - 1}`;
      box.insertAdjacentHTML("beforeend", `<div class="tstep live" data-step="${ev.step}"><div class="tnum">${ev.step}</div><div class="tbody">
        <div class="trow"><span class="lbl l-thought">Thinking</span><pre class="mono caret"></pre></div></div></div>`);
      meta(x, `step ${ev.step}/${maxSteps} · the model is thinking`);
      break;
    }
    case "token": { const pre = $(`.tstep[data-step="${ev.step}"] pre`, x.el); if (pre) pre.textContent += ev.text; break; }
    case "tool_start": {
      x.ranTool = ev.step; stage(x, "action"); stage(x, "tool");
      $('.stg[data-k="tool"]', x.el).textContent = `${TOOL_ICON[ev.tool] || ""} ${ev.tool}`;
      if (ev.tool === "search") x.searches++;
      const st = $(`.tstep[data-step="${ev.step}"] .tbody`, x.el);
      if (st) st.innerHTML = (ev.thought ? `<div class="trow"><span class="lbl l-thought">Thought</span><div>${esc(ev.thought)}</div></div>` : "") +
        `<div class="trow"><span class="lbl l-action">Action</span><div class="mono">${esc(ev.tool)}(${esc(ev.arg)})</div></div>
         <div class="trow"><span class="lbl l-obs">Observe</span><div class="muted"><span class="spinner"></span> running ${esc(ev.tool)}…</div></div>`;
      if (ev.tool === "read") {
        x.reads.add(ev.arg);
        $$(".result", x.el).forEach((r) => { if (r.dataset.url === ev.arg && !r.classList.contains("opened")) {
          r.classList.add("opened"); $(".rt", r).insertAdjacentHTML("beforeend", '<span class="pill">opened by agent</span>'); } });
      }
      meta(x, `step ${ev.step}/${maxSteps} · running ${ev.tool}`);
      break;
    }
    case "step": {
      const e = ev.entry, old = $(`.tstep[data-step="${e.step}"]`, x.el), node = html(stepRows(e, x.reads));
      old ? old.replaceWith(node) : box.appendChild(node);
      if (e.action === "final_answer") stage(x, "final");
      else if (x.ranTool === e.step) stage(x, "obs");
      else { stage(x, "action", "warn"); stage(x, "obs", "warn"); }
      break;
    }
    case "final": {
      const r = ev.result, [cls, label] = statusInfo(r.status);
      $$(".tstep.live", x.el).forEach((s) => s.classList.remove("live"));
      $$(".stg.active", x.el).forEach((s) => { s.classList.remove("active"); s.classList.add("done"); });
      stage(x, "final", cls === "bad" ? "fail" : cls === "warn" ? "warn" : "done");
      const secs = r.elapsed_seconds != null ? `${r.elapsed_seconds}s` : "";
      const nSearch = (r.tools_used || []).filter((t) => t === "search").length;
      meta(x, `· ${r.steps} steps · ${nSearch} searches${secs ? " · " + secs : ""}`, false);
      if (!x.keepOpen) $(".think", x.el).open = false;
      const reads = readSet(r.trace);
      const chips = (r.sources || []).slice(0, 6).map((u) => `<a class="src-chip${reads.has(u) ? " read" : ""}" href="${esc(u)}" target="_blank" rel="noopener noreferrer" title="${esc(u)}">${esc(domain(u))}</a>`).join("");
      let note = "";
      if (r.status === "llm_error") note = `Check that Ollama is running (<code>ollama serve</code>) and that <code>${esc(r.model)}</code> is installed.`;
      if (r.status === "answered_without_tools") note = "Answered from the model's memory, without a tool: not grounded in a web observation.";
      if (r.status === "max_steps") note = "The step limit was reached before a final answer. Open the thinking above to see where it got stuck.";
      const ac = $(".answer-card", x.el);
      ac.className = "answer-card s-" + cls;
      ac.innerHTML = `<div class="ans">${linkify(r.answer)}</div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
        ${note ? `<div class="ans-note">${note}</div>` : ""}
        <div class="ans-foot"><span class="status ${cls}">${esc(label)}</span>
          <span class="muted small">${(r.tools_used || []).length} tool call(s) · ${esc(r.model)}</span>
          <button class="mini-btn" data-a="json">{ } trace</button><button class="mini-btn" data-a="copy">copy</button></div>`;
      $('[data-a="json"]', ac).onclick = () => openJSON(r, ev.trace_name || "trace.json");
      $('[data-a="copy"]', ac).onclick = () => navigator.clipboard.writeText(r.answer).then(() => toast("Answer copied"));
      setRaw(r, ev.trace_name);
      return `status=${r.status} | steps=${r.steps} | elapsed=${secs || "n/a"}${ev.trace_name ? ` | trace=logs/${ev.trace_name}` : ""}`;
    }
    case "error": {
      const ac = $(".answer-card", x.el); ac.className = "answer-card s-bad";
      ac.innerHTML = `<div class="ans">Server error: ${esc(ev.message)}</div>`; meta(x, "error", false);
      break;
    }
  }
}
function setRaw(obj, name) {
  $("#rawJson").innerHTML = jsonHighlight(obj);
  $("#rawDownload").href = URL.createObjectURL(new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" }));
  $("#rawDownload").download = name || "trace.json";
  S.lastJson = obj;
}
function setRunning(on) {
  const b = $("#btnAsk");
  b.textContent = on ? "■ Stop" : "Ask ↑"; b.classList.toggle("stop", on);
  $$(".ex").forEach((e) => (e.disabled = on));
}

async function startResearch(question) {
  question = (question || "").trim();
  if (!question) { toast("Type a question first"); return; }
  if (S.run) return;
  if (S.status && !S.status.ok) toast("Ollama looks unreachable: the run will show the real error");
  showView("research");
  $("#q").value = "";
  const x = newExchange(question);
  S.run = { id: null, x };
  setRunning(true);
  const max = settings.maxSteps;
  clearInterval(S.timer);
  S.timer = setInterval(() => setStatus(`status=running | step=${x.steps}/${max} | elapsed=${((performance.now() - x.t0) / 1000).toFixed(1)}s`), 100);
  let finalLine = null;
  try {
    await streamPost("/api/research", { question, provider: settings.provider, model: settings.model, max_steps: max,
      temperature: settings.temperature, save_trace: settings.saveTrace }, (ev) => {
      if (ev.type === "run_start") S.run.id = ev.run_id;
      const line = applyEvent(x, ev, max);
      if (ev.type === "final" || ev.type === "error") finalLine = line || "status=error";
    });
  } catch (e) {
    applyEvent(x, { type: "error", message: e.message + " (is the server still running?)" }, max); finalLine = "status=error";
  }
  clearInterval(S.timer);
  setStatus(finalLine || "status=interrupted (the connection closed before the end)");
  S.run = null; setRunning(false);
  loadHistory();
}

// saved trace (history, trace explorer): shown in the chat, labelled; optional animated replay
async function showSavedRun(result, label, traceName, replay = false) {
  if (S.run) { toast("Wait for the current run to finish"); return; }
  showView("research");
  const x = newExchange(result.question, `<span class="saved-tag">${esc(label)}</span>`);
  x.keepOpen = true;
  const max = result.max_steps || 8;
  const events = [{ type: "run_start" }];
  for (const e of result.trace || []) {
    events.push({ type: "thinking", step: e.step });
    if (e.tool && !/^(Unknown tool|You already did)/.test(e.observation || "")) events.push({ type: "tool_start", step: e.step, tool: e.tool, arg: e.tool_input, thought: e.thought });
    events.push({ type: "step", entry: e });
  }
  events.push({ type: "final", result, trace_name: traceName });
  let line;
  for (const ev of events) { line = applyEvent(x, ev, max) || line; if (replay) await sleep(ev.type === "step" ? 800 : 400); }
  setStatus((replay ? "replay of a saved trace | " : "saved trace | ") + line);
}

async function loadHistory() {
  let runs = [];
  try { runs = await getJSON("/api/live/runs"); } catch { /* server down */ }
  const ul = $("#history");
  if (!runs.length) { ul.innerHTML = '<li class="muted small">No runs yet.</li>'; return; }
  ul.innerHTML = "";
  runs.slice(0, 15).forEach((r) => {
    const li = html(`<li class="run" title="${esc(r.saved_at)} · ${esc(r.status)}"><span class="st ${dotClass(r.status)}"></span><span class="q">${esc(r.question)}</span></li>`);
    li.onclick = async () => showSavedRun(await getJSON(`/api/live/trace?name=${encodeURIComponent(r.name)}`), "saved run, not re-run", r.name);
    ul.appendChild(li);
  });
}

// ---------------------------------------------------------------- charts (plain SVG)
const C = { lav: "#9b84e0", lav3: "#c9b8f5", pink: "#e2799f", pink3: "#f9b6cf", mint: "#4fbf93", mint3: "#9fe0c4", peach: "#f39a5e", peach3: "#ffc79e", ink3: "#8f88a8", red: "#d9536f" };
const SYS_COLOR = { "Plain LLM": C.pink3, "Search once": C.mint, "ReAct agent": C.lav };
const STATUS_COLOR = { ok: C.mint, answered_without_tools: C.peach3, max_steps: C.pink, llm_error: C.red, stopped: C.peach };
function chartCard(title, cap, svg, legend = "", wide = false) {
  return `<div class="chart-card${wide ? " wide" : ""}"><h4>${esc(title)}</h4><div class="cap">${esc(cap)}</div>${svg}${legend}</div>`;
}
function legendHTML(items) { return `<div class="legend">${items.map(([l, c]) => `<span><i style="background:${c}"></i>${esc(l)}</span>`).join("")}</div>`; }
function barChart(data, { h = 150, max, fmt = (v) => v, showValues = true } = {}) {
  const W = 320, pad = 18, n = data.length || 1, bw = (W - pad * 2) / n;
  max = max || Math.max(1, ...data.map((d) => d.value));
  let s = `<svg viewBox="0 0 ${W} ${h + 30}">`;
  s += `<line x1="${pad}" y1="${h}" x2="${W - pad}" y2="${h}" stroke="#ebe4f7"/>`;
  data.forEach((d, i) => {
    const bh = Math.max(2, (d.value / max) * (h - 18)), x = pad + i * bw + bw * 0.15, w = bw * 0.7;
    s += `<rect x="${x}" y="${h - bh}" width="${w}" height="${bh}" rx="${Math.min(6, w / 2)}" fill="${d.color || C.lav}"><title>${esc(d.title || d.label + ": " + fmt(d.value))}</title></rect>`;
    if (showValues && n <= 12) s += `<text x="${x + w / 2}" y="${h - bh - 4}" text-anchor="middle">${esc(fmt(d.value))}</text>`;
    if (n <= 12 || i % Math.ceil(n / 15) === 0) s += `<text x="${x + w / 2}" y="${h + 13}" text-anchor="middle">${esc(d.label)}</text>`;
  });
  return s + "</svg>";
}
function groupedBars(groups, series, { h = 160, max = 1, fmt = (v) => v } = {}) {
  const W = 640, pad = 24, gw = (W - pad * 2) / groups.length, bw = (gw * 0.75) / series.length;
  let s = `<svg viewBox="0 0 ${W} ${h + 32}"><line x1="${pad}" y1="${h}" x2="${W - pad}" y2="${h}" stroke="#ebe4f7"/>`;
  groups.forEach((g, gi) => {
    series.forEach((se, si) => {
      const v = g.values[se.name]; if (v == null) return;
      const bh = Math.max(2, (v / max) * (h - 20)), x = pad + gi * gw + gw * 0.125 + si * bw;
      s += `<rect x="${x}" y="${h - bh}" width="${bw - 4}" height="${bh}" rx="6" fill="${se.color}"><title>${esc(se.name)} · ${esc(g.label)}: ${esc(fmt(v))}</title></rect>`;
      s += `<text x="${x + (bw - 4) / 2}" y="${h - bh - 4}" text-anchor="middle">${esc(fmt(v))}</text>`;
    });
    s += `<text x="${pad + gi * gw + gw / 2}" y="${h + 16}" text-anchor="middle" style="font-weight:700">${esc(g.label)}</text>`;
  });
  return s + "</svg>";
}
function donut(data) {
  const total = data.reduce((a, d) => a + d.value, 0) || 1, R = 52, r = 32, cx = 80, cy = 66;
  let a0 = -Math.PI / 2, s = `<svg viewBox="0 0 320 132">`;
  data.forEach((d) => {
    if (!d.value) return;
    const a1 = a0 + (d.value / total) * Math.PI * 2 - (data.filter((x) => x.value).length > 1 ? 0.0001 : 0.001);
    const large = a1 - a0 > Math.PI ? 1 : 0, p = (ang, rad) => `${cx + rad * Math.cos(ang)} ${cy + rad * Math.sin(ang)}`;
    s += `<path d="M${p(a0, R)} A${R} ${R} 0 ${large} 1 ${p(a1, R)} L${p(a1, r)} A${r} ${r} 0 ${large} 0 ${p(a0, r)} Z" fill="${d.color}"><title>${esc(d.label)}: ${d.value}</title></path>`;
    a0 = a1;
  });
  s += `<text x="${cx}" y="${cy + 2}" text-anchor="middle" style="font-size:18px;font-weight:800;fill:#2f2a47">${total === 1 && !data.some((d) => d.value) ? 0 : data.reduce((a, d) => a + d.value, 0)}</text>`;
  data.forEach((d, i) => {
    s += `<rect x="160" y="${15 + i * 20}" width="12" height="12" rx="3" fill="${d.color}"/><text x="178" y="${25 + i * 20}" style="font-size:13px">${esc(d.label)} · ${d.value}</text>`;
  });
  return s + "</svg>";
}
function hbars(data, { max } = {}) {
  max = max || Math.max(1, ...data.map((d) => d.value));
  const rowH = 24; let s = `<svg viewBox="0 0 320 ${data.length * rowH + 6}">`;
  data.forEach((d, i) => {
    const w = (d.value / max) * 150;
    s += `<text x="0" y="${i * rowH + 15}" style="font-size:12.5px">${esc(d.label)}</text>
      <rect x="140" y="${i * rowH + 4}" width="${Math.max(3, w)}" height="15" rx="6" fill="${d.color || C.peach3}"/>
      <text x="${146 + w}" y="${i * rowH + 15}" style="font-weight:700">${d.value}</text>`;
  });
  return s + "</svg>";
}
function runCharts(runs, live) {
  if (!runs.length) return `<div class="empty" style="grid-column:1/-1">No ${live ? "live runs yet: ask a question on the Research page" : "data"}.</div>`;
  const toolCount = {}; runs.forEach((r) => (r.tools_used || []).forEach((t) => (toolCount[t] = (toolCount[t] || 0) + 1)));
  const st = {}; runs.forEach((r) => (st[r.status] = (st[r.status] || 0) + 1));
  const ordered = live ? [...runs].reverse() : runs;
  let out = chartCard("Steps per question", live ? "oldest → newest run" : "question number in the dataset",
    barChart(ordered.map((r, i) => ({ label: String(i + 1), value: r.steps, color: STATUS_COLOR[r.status] || C.ink3, title: `${r.question} · ${r.steps} steps · ${r.status}` }))));
  out += chartCard("Tool usage distribution", "all tool calls of these runs",
    donut(["search", "read", "calc"].map((t, i) => ({ label: t, value: toolCount[t] || 0, color: [C.lav, C.mint, C.peach][i] }))));
  out += chartCard("Execution status", "how each run ended",
    donut(Object.entries(st).map(([k, v]) => ({ label: statusInfo(k)[1], value: v, color: STATUS_COLOR[k] || C.ink3 }))));
  if (live) {
    out += chartCard("Execution history", "time per run in seconds, oldest → newest",
      barChart(ordered.map((r, i) => ({ label: String(i + 1), value: r.elapsed_seconds || 0, color: C.pink3, title: `${r.saved_at} · ${r.elapsed_seconds ?? "?"} s` })), { fmt: (v) => Math.round(v) }));
  } else {
    out += chartCard("Tool calls per question", "number of tools called (failed attempts not counted)",
      barChart(ordered.map((r, i) => ({ label: String(i + 1), value: (r.tools_used || []).length, color: C.pink3, title: r.question }))));
  }
  return out;
}

// ---------------------------------------------------------------- trace explorer page
async function selectTraceSource(src, selectName) {
  S.traceSrc = src;
  $$("#traceTabs .tab").forEach((t) => t.classList.toggle("active", t.dataset.src === src));
  const note = $("#traceNote");
  const list = $("#runList"); list.innerHTML = '<div class="empty">Loading…</div>';
  $("#runDetail").innerHTML = '<div class="empty">Select a run on the left.</div>';
  if (src === "live") {
    note.className = "source-note live";
    note.innerHTML = "<b>LIVE</b> · runs made on this machine with the web app or <code>src/main.py</code>, read from <code>logs/trace_*.json</code>.";
    const runs = await getJSON("/api/live/runs"); S.liveRuns = runs;
    $("#traceCharts").innerHTML = runCharts(runs, true);
    list.innerHTML = runs.length ? "" : '<div class="empty">No live run yet.</div>';
    runs.forEach((r) => {
      const it = html(`<div class="run-item"><span class="st ${dotClass(r.status)}" style="width:9px;height:9px;border-radius:50%;margin-top:5px"></span>
        <div><div>${esc(r.question)}</div><div class="meta">${esc(r.saved_at)} · ${r.steps} steps · ${esc((r.tools_used || []).join(", ") || "no tool")}</div></div></div>`);
      it.onclick = async () => { $$(".run-item").forEach((x) => x.classList.remove("sel")); it.classList.add("sel");
        renderTraceDetail(await getJSON(`/api/live/trace?name=${encodeURIComponent(r.name)}`), "live", r.name); };
      list.appendChild(it);
      if (selectName && r.name === selectName) it.click();
    });
  } else {
    note.className = "source-note hist";
    note.innerHTML = "<b>HISTORICAL</b> · the reviewed evaluation of the report (<code>results/agent_traces_30.jsonl</code>, Llama 3, 30 questions). Read only: nothing here was produced now.";
    const files = await getJSON("/api/history/traces");
    const f = files.find((x) => x.name === "agent_traces_30.jsonl") || files[0];
    if (!f) { list.innerHTML = '<div class="empty">No trace file found.</div>'; return; }
    $("#traceCharts").innerHTML = runCharts(f.runs, false);
    list.innerHTML = "";
    f.runs.forEach((r) => {
      const it = html(`<div class="run-item"><span class="st ${dotClass(r.status)}" style="width:9px;height:9px;border-radius:50%;margin-top:5px"></span>
        <div><div><b>${r.index + 1}.</b> ${esc(r.question)}</div><div class="meta">${r.steps} steps · ${esc((r.tools_used || []).join(", ") || "no tool")} · ${esc(r.status)}</div></div></div>`);
      it.onclick = async () => { $$(".run-item").forEach((x) => x.classList.remove("sel")); it.classList.add("sel");
        renderTraceDetail(await getJSON(`/api/history/trace?file=${encodeURIComponent(f.name)}&index=${r.index}`), "hist", `${f.name} #${r.index + 1}`); };
      list.appendChild(it);
      if (selectName && r.question === selectName) { it.click(); it.scrollIntoView({ block: "center" }); }
    });
  }
}
function renderTraceDetail(t, src, name) {
  const d = $("#runDetail"); d.innerHTML = "";
  const [cls, label] = statusInfo(t.status);
  const head = html(`<div class="detail-head"><span class="badge ${src === "live" ? "live" : "hist"}">${src === "live" ? "LIVE" : "HISTORICAL"}</span>
    <h3>${esc(t.question)}</h3>
    <div class="meta-grid"><span>status <span class="status ${cls}">${esc(label)}</span></span><span>steps <b>${t.steps}</b></span>
      <span>tools <b>${esc((t.tools_used || []).join(", ") || "none")}</b></span><span>model <b>${esc(t.model)}</b></span>
      ${t.saved_at ? `<span>saved <b>${esc(t.saved_at)}</b></span>` : ""}${t.elapsed_seconds != null ? `<span>time <b>${t.elapsed_seconds} s</b></span>` : ""}
      <span>sources <b>${(t.sources || []).length}</b></span></div>
    <div class="answer" style="font-size:19px;margin:8px 0">${linkify(t.answer)}</div>
    <div class="rep-actions"><button class="btn-ghost" data-a="json">{ } Raw JSON</button><button class="btn-ghost" data-a="replay">↻ Replay in the chat</button></div></div>`);
  head.querySelector('[data-a="json"]').onclick = () => openJSON(t, name.replace(/[^\w.#-]+/g, "_"));
  head.querySelector('[data-a="replay"]').onclick = () => showSavedRun(t,
    (src === "live" ? "SAVED LIVE RUN" : "HISTORICAL TRACE from the reviewed evaluation") + " · replay of the stored steps, not a new run", src === "live" ? name : null, true);
  d.appendChild(head);
  const reads = readSet(t.trace);
  const steps = html('<div class="steps"></div>');
  (t.trace || []).forEach((e) => steps.appendChild(stepCard(e, reads)));
  d.appendChild(steps);
}
async function loadTraces() { if (!S.tracesLoaded) { S.tracesLoaded = true; } await selectTraceSource(S.traceSrc || "live"); }

// ---------------------------------------------------------------- evaluation page
const pct = (v) => (v == null || v === "" ? "n/a" : Math.round(v * 100) + "%");
async function loadEval() {
  if (!S.evalLoaded) {
    S.evalLoaded = true;
    const [ov, ds] = await Promise.all([getJSON("/api/history/overview"), getJSON("/api/datasets")]);
    S.overview = ov; renderHistoricalEval(ov);
    $("#evDataset").innerHTML = ds.map((d) => `<option value="${esc(d.name)}">${esc(d.name)} · ${d.questions} questions</option>`).join("");
    if (ds.some((d) => d.name === "test_questions_30.csv")) $("#evDataset").value = "test_questions_30.csv";
  }
  loadLiveEvals();
}
function renderHistoricalEval(ov) {
  const st = ov.summary_table.map((r) => ({ ...r, success_rate: +r.success_rate, human_score: +r.human_score, avg_steps: r.avg_steps ? +r.avg_steps : null }));
  const systems = ["Plain LLM", "Search once", "ReAct agent"];
  const overall = Object.fromEntries(st.filter((r) => r.type === "overall").map((r) => [r.system, r]));
  $("#kpis").innerHTML = systems.filter((s) => overall[s]).map((s) => `<div class="kpi"><div class="kn">${esc(s)}</div>
    <div class="kv" style="color:${s === "ReAct agent" ? "#5f49a8" : s === "Search once" ? "#237556" : "#a83c66"}">${pct(overall[s].success_rate)}</div>
    <div class="ks">success on ${Math.round(overall[s].questions)} questions · human score ${overall[s].human_score.toFixed(2)}/5${overall[s].avg_steps ? " · " + overall[s].avg_steps + " steps on average" : ""}</div></div>`).join("");
  const types = ["factual", "comparative", "multi-hop"];
  const series = systems.map((s) => ({ name: s, color: SYS_COLOR[s] }));
  const groups = types.map((t) => ({ label: t, values: Object.fromEntries(st.filter((r) => r.type === t).map((r) => [r.system, r.success_rate])) }));
  const hgroups = types.map((t) => ({ label: t, values: Object.fromEntries(st.filter((r) => r.type === t).map((r) => [r.system, r.human_score])) }));
  const agent = (ov.files.find((f) => f.name === "results_agent_30.csv") || { rows: [] }).rows;
  const fails = {}; agent.forEach((r) => { if (r.failure_category) fails[r.failure_category] = (fails[r.failure_category] || 0) + 1; });
  let charts = chartCard("Success rate by question type", "manually reviewed answers (manual_correct = yes)",
    groupedBars(groups, series, { max: 1, fmt: pct }), legendHTML(systems.map((s) => [s, SYS_COLOR[s]])), true);
  charts += chartCard("Human score (1–5)", "average quality score given by the reviewer",
    groupedBars(hgroups, series, { max: 5, fmt: (v) => v.toFixed(1) }), legendHTML(systems.map((s) => [s, SYS_COLOR[s]])), true);
  charts += chartCard("Agent steps per question", "green = correct, pink = wrong (reviewed)",
    barChart(agent.map((r, i) => ({ label: String(i + 1), value: +r.steps, color: r.manual_correct === "yes" ? C.mint3 : C.pink, title: `${r.question} · ${r.steps} steps · ${r.manual_correct}` }))));
  charts += chartCard("Why the agent failed", "failure category of each wrong or problematic answer",
    hbars(Object.entries(fails).sort((a, b) => b[1] - a[1]).map(([k, v], i) => ({ label: k, value: v, color: [C.pink3, C.peach3, C.lav3, C.mint3][i % 4] }))));
  $("#evalCharts").innerHTML = charts;

  // question table: the three reviewed files joined on the question text
  const byName = (n) => (ov.files.find((f) => f.name === n) || { rows: [] }).rows;
  const plain = new Map(byName("results_baseline_30.csv").map((r) => [r.question, r]));
  const once = new Map(byName("results_baseline_search_30.csv").map((r) => [r.question, r]));
  S.qrows = agent.map((r, i) => ({ i: i + 1, q: r.question, type: r.type, agent: r, plain: plain.get(r.question), once: once.get(r.question) }));
  const filters = [["all", "All"], ["factual", "Factual"], ["comparative", "Comparative"], ["multi-hop", "Multi-hop"], ["agentwrong", "Agent wrong"], ["agentwins", "Agent right, plain LLM wrong"]];
  $("#qFilters").innerHTML = filters.map(([k, l]) => `<button class="filter${k === "all" ? " on" : ""}" data-f="${k}">${esc(l)}</button>`).join("");
  $$("#qFilters .filter").forEach((b) => (b.onclick = () => { $$("#qFilters .filter").forEach((x) => x.classList.remove("on")); b.classList.add("on"); renderQTable(b.dataset.f); }));
  renderQTable("all");
  $("#figGrid").innerHTML = ov.figures.map((f) => `<img loading="lazy" src="/api/figure?name=${encodeURIComponent(f)}" alt="${esc(f)}" title="${esc(f)}">`).join("");
}
const mark = (r) => !r || !r.manual_correct ? '<span class="mark u">–</span>' : r.manual_correct === "yes" ? '<span class="mark y">✓</span>' : '<span class="mark n">✗</span>';
function renderQTable(f) {
  const rows = S.qrows.filter((r) => f === "all" || r.type === f || (f === "agentwrong" && r.agent.manual_correct === "no")
    || (f === "agentwins" && r.agent.manual_correct === "yes" && r.plain && r.plain.manual_correct === "no"));
  const t = $("#qTable");
  t.innerHTML = `<div class="qrow headr"><span>#</span><span>Question</span><span>Type</span><span class="c">Plain</span><span class="c">Search once</span><span class="c">Agent</span></div>`;
  rows.forEach((r) => {
    const row = html(`<div class="qrow"><span>${r.i}</span><span>${esc(r.q)}</span><span class="type-tag ${esc(r.type)}">${esc(r.type)}</span>
      <span class="c">${mark(r.plain)}</span><span class="c">${mark(r.once)}</span><span class="c">${mark(r.agent)}</span></div>`);
    row.onclick = () => {
      const open = row.nextElementSibling && row.nextElementSibling.classList.contains("qdetail");
      $$(".qdetail", t).forEach((x) => x.remove());
      if (open) return;
      const card = (title, x, extra = "") => x ? `<div class="qd-card"><h5>${title} ${mark(x)}</h5><div class="ans">${esc(x.model_answer)}</div>
        <div class="muted small">human score ${esc(x.human_score || "–")}/5${x.steps && title === "ReAct agent" ? " · " + x.steps + " steps · " + esc(x.tools_used) : ""}</div>
        <div class="small">${esc(x.notes || "")}</div>${extra}</div>` : `<div class="qd-card"><h5>${title}</h5><div class="muted">not in this run</div></div>`;
      const det = html(`<div class="qdetail"><div style="grid-column:1/-1" class="small"><b>Expected answer:</b> ${esc(r.agent.expected_answer)}
        · <b>expected tool:</b> ${esc(r.agent.expected_tool)}${r.agent.failure_category ? ` · <b>failure category:</b> ${esc(r.agent.failure_category)}` : ""}</div>
        ${card("Plain LLM", r.plain)}${card("Search once", r.once)}${card("ReAct agent", r.agent, '<button class="btn-ghost" style="margin-top:8px" data-a="trace">❖ Open the agent trace</button>')}</div>`);
      det.querySelector('[data-a="trace"]').onclick = (e) => { e.stopPropagation(); showView("traces"); selectTraceSource("hist", r.q); };
      row.after(det);
    };
    t.appendChild(row);
  });
}
async function loadLiveEvals() {
  const evals = await getJSON("/api/live/evals");
  $("#evSaved").innerHTML = evals.length ? `<h4 style="margin:6px 0">Saved live evaluations (results/live/)</h4>` +
    evals.map((e) => `<div class="saved-eval"><h5>${esc(e.name)} <span class="muted small">· ${e.rows.length} answers · not reviewed</span></h5>
      <div class="sum-chips">${Object.values((e.summary || {}).systems || {}).map((s) => `<span class="sum-chip"><b>${esc(s.label)}</b> · auto-match ${pct(s.auto_match_rate)}
      · ${s.avg_seconds} s/question${s.avg_steps != null ? " · " + s.avg_steps + " steps" : ""}</span>`).join("")}</div></div>`).join("")
    : '<div class="muted small">No live evaluation yet.</div>';
}
const SYS_LABEL = { agent: "ReAct agent", plain: "Plain LLM", search_once: "Search once" };
async function runEval() {
  if (S.evalRun) return;
  const systems = $$(".live-block .checks input:checked").map((c) => c.value);
  if (!systems.length) { toast("Choose at least one system"); return; }
  const limit = Math.max(1, Math.min(30, +$("#evLimit").value || 3));
  S.evalRun = {};
  $("#btnEval").disabled = true; $("#btnEvalStop").classList.remove("hidden");
  const live = $("#evLive");
  live.innerHTML = `<div class="qtable"><div class="qrow headr"><span>#</span><span>System</span><span>Question</span><span>Answer</span><span class="c">Auto check</span><span class="c">Time</span></div></div>`;
  const status = $("#evStatus");
  status.innerHTML = '<span class="spinner"></span> Starting…';
  try {
    await streamPost("/api/evaluate", { dataset: $("#evDataset").value, systems, limit, provider: settings.provider, model: settings.model }, (ev) => {
      if (ev.type === "eval_start") { S.evalRun.id = ev.run_id; S.evalRun.n = ev.questions; }
      if (ev.type === "eval_progress") status.innerHTML = `<span class="spinner"></span> Question ${ev.index}/${S.evalRun.n} · ${esc(SYS_LABEL[ev.system])} is working on: ${esc(ev.question)}`;
      if (ev.type === "eval_row") {
        const r = ev.row;
        $(".qtable", live).appendChild(html(`<div class="qrow"><span>${ev.index}</span><span><b>${esc(SYS_LABEL[r.system])}</b><div class="muted small">${esc(r.status)}${r.system === "agent" ? " · " + r.steps + " steps" : ""}</div></span>
          <span>${esc(r.question)}<div class="muted small">expected: ${esc(r.expected_answer)}</div></span><span>${esc(r.model_answer)}</span>
          <span class="c">${r.auto_match === "yes" ? '<span class="mark y">✓</span>' : '<span class="mark n">✗</span>'}</span><span class="c">${r.seconds} s</span></div>`));
      }
      if (ev.type === "eval_stopped") status.textContent = "Stopped by the user. The answers so far are saved.";
      if (ev.type === "eval_done") {
        status.innerHTML = `Done · ${ev.rows} answers saved to <code>results/live/${esc(ev.file)}</code>. The auto check only looks for the expected answer in the text: review the CSV by hand before reporting a success rate.`;
      }
      if (ev.type === "error") status.textContent = "Error: " + ev.message;
    });
  } catch (e) { status.textContent = "Request failed: " + e.message; }
  S.evalRun = null; $("#btnEval").disabled = false; $("#btnEvalStop").classList.add("hidden");
  loadLiveEvals();
}

// ---------------------------------------------------------------- start
async function init() {
  S.config = await getJSON("/api/config");
  initSettings();
  $("#examples").innerHTML = S.config.examples.map((e) => `<button class="ex" data-q="${esc(e.q)}" title="${esc(e.tag)}">${esc(e.q)}</button>`).join("");
  $$(".ex").forEach((b) => (b.onclick = () => startResearch(b.dataset.q)));
  $("#btnAsk").onclick = async () => {
    if (S.run) { if (S.run.id) { await fetch("/api/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_id: S.run.id }) }); toast("Stopping after the current model call…"); } return; }
    startResearch($("#q").value);
  };
  $("#q").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!S.run) startResearch($("#q").value); } });
  $("#btnCopyJson").onclick = () => S.lastJson && navigator.clipboard.writeText(JSON.stringify(S.lastJson, null, 2)).then(() => toast("JSON copied"));
  $("#btnEval").onclick = runEval;
  $("#btnEvalStop").onclick = () => S.evalRun && S.evalRun.id && fetch("/api/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_id: S.evalRun.id }) });
  $("#btnNew").onclick = () => { if (S.run) return toast("Wait for the current run to finish");
    showView("research"); $("#chat").innerHTML = ""; $("#hero").classList.remove("hidden"); setStatus("status=idle"); $("#q").value = ""; $("#q").focus(); };
  $$(".nav-item").forEach((b) => (b.onclick = () => showView(b.dataset.view)));
  $$("#traceTabs .tab").forEach((t) => (t.onclick = () => selectTraceSource(t.dataset.src)));
  $("#btnRefreshHistory").onclick = loadHistory;
  $("#btnToggleSide").onclick = () => document.body.classList.toggle("side-hidden");
  $("#btnPresent").onclick = () => document.body.classList.toggle("present");
  $("#modalClose").onclick = () => $("#modal").classList.add("hidden");
  $("#modal").onclick = (e) => { if (e.target.id === "modal") $("#modal").classList.add("hidden"); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { $("#modal").classList.add("hidden"); document.body.classList.remove("present"); } });
  checkStatus(); loadHistory();
  setInterval(() => { if (!S.run) checkStatus(); }, 20000);
}
init().catch((e) => { document.body.insertAdjacentHTML("afterbegin", `<div class="toast">Cannot reach the server: ${esc(e.message)}</div>`); });
