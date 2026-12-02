// QwenCoder Lab page. Reads /api/runs from scripts/lab_ui.py, or the data embedded by
// `lab_ui.py --export`. Model output is only ever set with textContent, never parsed as HTML.
"use strict";
(() => {
  const POLL_MS = 2000;
  const LIST_EVERY = 5;                       // refresh the run list every 5th poll
  const SUITES = {
    standards_tasks: ["Standards pack", "Payment and banking standards with published test data, graded by running the model's code."],
    humaneval_subset: ["HumanEval 0–19", "Problems 0 to 19 of OpenAI's HumanEval, graded with each problem's own tests."],
  };
  const embedded = document.getElementById("lab-data");
  const STATIC = embedded ? JSON.parse(embedded.textContent) : null;
  const state = { runs: [], id: null, run: null, snap: null, open: new Set(), seen: new Set(),
                  follow: !location.hash, polls: 0, timer: null, error: null, updated: null };

  // --- helpers -------------------------------------------------------------------------
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) {
      if (kid == null || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }
  const $ = (sel) => document.querySelector(sel);
  const num = (x) => typeof x === "number" && isFinite(x);
  const pct = (x) => (num(x) ? `${Math.round(x * 100)}%` : "–");
  const gb = (bytes) => (num(bytes) ? `${(bytes / 1e9).toFixed(1)} GB` : "–");
  function clock(sec) {
    if (!num(sec) || sec < 0) return "–";
    sec = Math.round(sec);
    const hh = Math.floor(sec / 3600), mm = Math.floor((sec % 3600) / 60), ss = sec % 60;
    return hh ? `${hh}:${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}` : `${mm}:${String(ss).padStart(2, "0")}`;
  }
  function span(sec) {
    if (!num(sec)) return "–";
    if (sec < 60) return `${sec.toFixed(sec < 10 ? 1 : 0)} s`;
    if (sec < 3600) return `${Math.round(sec / 60)} min`;
    return `${Math.floor(sec / 3600)} h ${Math.round((sec % 3600) / 60)} min`;
  }
  function when(iso) {
    const t = Date.parse(iso || "");
    if (!isFinite(t)) return iso || "–";
    return new Date(t).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }
  function codeOf(answer) {
    const m = /```(?:python|py)?\s*\n([\s\S]*?)```/i.exec(answer || "");
    return m ? m[1].replace(/\s+$/, "") : null;
  }
  function stamp(id) {                         // 20261202-104133 -> 2 Dec 2026, 10:41
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})$/.exec(id);
    return m ? when(`${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6]}`) : id;
  }

  // --- data ----------------------------------------------------------------------------
  async function getJSON(url) {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
    return r.json();
  }
  async function loadList() {
    if (STATIC) return STATIC.runs.map((r) => ({ id: r.id, kind: r.kind, status: r.status,
      done: r.progress && r.progress.done, planned: r.progress && r.progress.planned }));
    return (await getJSON("api/runs")).runs;
  }
  async function loadRun(id) {
    if (STATIC) return STATIC.runs.find((r) => r.id === id) || null;
    return getJSON(`api/runs/${encodeURIComponent(id)}`);
  }

  // --- header --------------------------------------------------------------------------
  function renderSelect() {
    const sel = $("#run-select");
    sel.replaceChildren(...state.runs.map((r) => {
      const what = r.kind === "snap" ? "snap measurement"
        : `evals · ${r.done ?? "?"}/${r.planned ?? "?"}${r.status === "running" ? " · live" : r.status === "stopped" ? " · stopped" : ""}`;
      return h("option", { value: r.id, selected: r.id === state.id }, `${stamp(r.id)} · ${what}`);
    }));
    sel.hidden = state.runs.length === 0;
  }
  function renderStatus(run) {
    const el = $("#status");
    el.hidden = !run;
    if (!run) return;
    const label = { running: "Live", done: STATIC ? "Finished" : "Done", stopped: "Stopped" }[run.status] || run.status;
    el.className = `pill ${run.status === "running" ? "live" : run.status === "stopped" ? "stopped" : ""}`;
    el.textContent = label;
  }
  function tick() {
    const run = state.run, el = $("#timer");
    const start = run && run.kind === "evals" && Date.parse((run.manifest || run.summary || {}).started || "");
    if (!isFinite(start)) { el.hidden = true; return; }
    const end = run.summary && run.summary.finished ? Date.parse(run.summary.finished)
      : run.status === "running" ? Date.now() : NaN;
    el.hidden = false;
    el.textContent = isFinite(end) ? clock((end - start) / 1000) : "–";
    el.title = run.status === "running" ? "Time since the run started" : "Run time";
  }
  function renderBar(p) {
    const bar = $("#bar"), v = p && p.planned ? Math.min(100, Math.round((100 * p.done) / p.planned)) : 0;
    bar.firstElementChild.style.width = `${v}%`;
    bar.setAttribute("aria-valuenow", String(v));
  }

  // --- eval run ------------------------------------------------------------------------
  function tile(k, v, s, cls) {
    return h("div", { class: `tile ${cls || ""}` }, h("div", { class: "k" }, k), h("div", { class: "v" }, v), s ? h("div", { class: "s" }, s) : null);
  }
  function nextCell(p) {
    for (const t of p.tasks) {
      const i = t.runs.indexOf("pending");
      if (i >= 0) return { id: t.id, run: i, of: t.runs.length };
    }
    return null;
  }
  function overview(run) {
    const p = run.progress, m = run.manifest || run.summary || {}, s = run.summary;
    const graded = p.passed + p.failed;
    const settings = [
      m.model, `${m.runs ?? "?"} runs per task`, `k = ${m.k ?? "?"}`,
      num(m.temperature) ? `temperature ${m.temperature}` : null,
      m.sampling && num(m.sampling.top_p) ? `top_p ${m.sampling.top_p}` : null,
      m.sampling && num(m.sampling.top_k) ? `top_k ${m.sampling.top_k}` : null,
      m.sampling && num(m.sampling.repeat_penalty) ? `repeat penalty ${m.sampling.repeat_penalty}` : null,
      m.repair ? `${m.repair} repair round${m.repair > 1 ? "s" : ""} (one failing case shown)` : null,
      m.allow_exec ? `code graded in the VM, ${m.memory_mb ?? "?"} MiB limit` : "code not run (no --allow-exec)",
    ].filter(Boolean).join(" · ");
    const left = run.status === "running"
      ? tile("Time left", p.eta_seconds != null ? `~${span(p.eta_seconds)}` : "–", "at the median answer time")
      : tile("Run time", s && s.finished && m.started ? clock((Date.parse(s.finished) - Date.parse(m.started)) / 1000) : "–",
             run.status === "stopped" ? "stopped before the end" : "start to summary");
    const section = h("section", { class: "panel" },
      h("h1", null, "Eval run ", h("span", { class: "muted" }, stamp(run.id))),
      h("p", { class: "lede" }, settings),
      h("div", { class: "tiles" },
        tile("Answers", `${p.done} / ${p.planned}`, `${pct(p.planned ? p.done / p.planned : 0)} done`),
        tile(s ? "Passed" : "Passed so far", graded ? pct(p.passed / graded) : "–",
             `${p.passed} of ${graded} graded${p.ungraded ? `, ${p.ungraded} not graded` : ""}`,
             graded ? (p.passed / graded >= 0.5 ? "ok" : "bad") : ""),
        tile("Median answer", span(p.median_seconds), "request to full answer"),
        tile("Speed", num(p.median_tokens_per_second) ? `${p.median_tokens_per_second}` : "–", "completion tokens / s, median"),
        left));
    if (run.status === "running") {
      const next = nextCell(p), last = run.answers[run.answers.length - 1];
      const verdict = last && (last.passed === true ? h("span", { class: "ok" }, "passed")
        : last.passed === false ? h("span", { class: "bad" }, "failed") : h("span", null, "not graded"));
      section.append(h("div", { class: "now", "aria-live": "polite" },
        next ? h("span", null, "Working on ", h("b", null, next.id), ` · answer ${next.run + 1} of ${next.of}`) : h("span", null, "Writing the summary…"),
        last ? h("span", { class: "muted" }, `Last: ${last.id}, answer ${last.run + 1}, `, verdict, ` in ${span(last.seconds)}`) : null));
    } else if (run.status === "stopped") {
      section.append(h("div", { class: "notice" },
        "No new answer for over 15 minutes and no summary.json: this run stopped before the end. The answers below are the ones it wrote."));
    }
    return section;
  }

  function passAt(row, s, k) {                 // from summary.json when the run is done
    const sum = s && (s.tasks || []).find((t) => t.id === row.id);
    return sum ? [sum["pass@1"], sum[`pass@${k}`], sum[`pass^${k}`], sum.status] : null;
  }
  function cells(row, next, fresh) {
    return h("span", { class: "cellrow", role: "img",
      "aria-label": `${row.id}: ${row.runs.filter((x) => x === "pass").length} passed, ${row.runs.filter((x) => x === "fail").length} failed, ${row.runs.filter((x) => x === "pending").length} to go` },
      row.runs.map((st, i) => {
        const isNext = next && next.id === row.id && next.run === i;
        const key = `${row.id}#${i}`;
        return h("span", { class: `cell ${isNext ? "next" : st} ${fresh.has(key) ? "new" : ""}`, title: `answer ${i + 1}: ${isNext ? "in progress" : st}` });
      }));
  }
  function answerCard(a) {
    const st = a.passed === true ? "pass" : a.passed === false ? "fail" : "ungraded";
    const code = codeOf(a.answer);
    const pre = h("pre", null, h("code", null, code ?? (a.answer || "")));
    let full = false;
    const toggle = code != null ? h("button", { class: "linkbtn", type: "button", onclick: () => {
      full = !full;
      pre.firstChild.textContent = full ? a.answer : code;
      toggle.textContent = full ? "Show code only" : "Show the full answer";
    } }, "Show the full answer") : null;
    const detail = detailOf(a.detail);
    let repair = null;
    if (a.first) {                              // the answer was repaired: show what the first try did
      const firstCode = codeOf(a.first.answer) ?? (a.first.answer || "");
      const firstPre = h("pre", { hidden: true }, h("code", null, firstCode));
      const show = h("button", { class: "linkbtn", type: "button", onclick: () => {
        firstPre.hidden = !firstPre.hidden;
        show.textContent = firstPre.hidden ? "Show the first try" : "Hide the first try";
      } }, "Show the first try");
      repair = h("div", { class: "repair" },
        h("div", { class: "repairhead" }, h("span", null, `First try failed; after ${a.attempts - 1} repair round${a.attempts > 2 ? "s" : ""} with one failing case shown:`), show),
        detailOf(a.first.detail), firstPre);
    }
    const label = { pass: a.first ? "Passed after repair" : "Passed", fail: a.first ? "Failed after repair" : "Failed", ungraded: "Not graded" }[st];
    return h("article", { class: `ans ${st}` },
      h("div", { class: "anshead" },
        h("span", { class: `pill ${st}` }, label),
        h("h3", null, `Answer ${a.run + 1}`),
        h("span", { class: "facts" }, `${span(a.seconds)} · ${a.completion_tokens ?? "?"} tokens`),
        toggle),
      repair, detail, pre);
  }
  function detailOf(d) {
    if (Array.isArray(d) && d.length && d.every((c) => c && typeof c === "object")) {
      return h("ul", { class: "cases" }, d.map((c) => h("li", null,
        h("span", { class: `mark ${c.ok ? "ok" : "bad"}` }, c.ok ? "✓" : "✕"),
        h("span", null, c.case === "humaneval" ? "HumanEval check()" : `(${(c.case || []).map((x) => JSON.stringify(x)).join(", ")})`),
        c.got != null ? h("span", { class: "got" }, `→ ${c.got}`) : null)));
    }
    if (d && typeof d === "string") return h("div", { class: "why" }, d);
    if (d && typeof d === "object") return h("div", { class: "why" }, JSON.stringify(d));
    return null;
  }
  function pack(run, suite, rows, next, fresh) {
    const [title, about] = SUITES[suite] || [suite || "Tasks", ""];
    const s = run.summary, k = (run.manifest || s || {}).k || 3;
    const all = rows.flatMap((r) => r.runs);
    const count = (x) => all.filter((y) => y === x).length;
    const P = count("pass"), F = count("fail"), U = count("ungraded"), T = all.length || 1;
    const showCat = rows.some((r) => r.category && r.category !== "humaneval");
    const repairRun = ((run.manifest || s || {}).repair || 0) > 0;
    const firstTry = (row) => {                  // share of answers that passed at the first try
      const own = run.answers.filter((a) => a.id === row.id && a.passed != null);
      return own.length ? own.filter((a) => (a.first ? a.first.passed : a.passed) === true).length / own.length : null;
    };
    const table = h("table", null,
      h("colgroup", null, h("col", { class: "c-task" }), h("col", { class: "c-cells" }), h("col"), repairRun ? h("col") : null, h("col"), h("col", { class: "opt" }), h("col", { class: "opt" })),
      h("thead", null, h("tr", null, h("th", null, "Task"), h("th", { class: "cells" }, "Answers"), h("th", null, "Passed"),
        repairRun ? h("th", { title: "pass@1 before any repair" }, "First try") : null,
        h("th", { title: repairRun ? "pass@1 after repair" : null }, "pass@1"), h("th", { class: "opt" }, `pass@${k}`), h("th", { class: "opt" }, `pass^${k}`))),
      h("tbody", null, rows.flatMap((row) => {
        const open = state.open.has(row.id);
        const final = passAt(row, s, k);
        const soFar = row.graded ? row.passes / row.graded : null;
        const btn = h("button", { class: "taskbtn", type: "button", "aria-expanded": String(open), onclick: () => {
          state.open.has(row.id) ? state.open.delete(row.id) : state.open.add(row.id);
          render();
        } }, row.id);
        const tr = h("tr", { class: open ? "open" : "" },
          h("td", null, btn, showCat && row.category ? h("span", { class: "cat" }, row.category) : null),
          h("td", { class: "cells" }, cells(row, next, fresh)),
          h("td", { class: "num" }, row.graded ? `${row.passes}/${row.graded}` : "–"),
          repairRun ? h("td", { class: "num" }, firstTry(row) != null ? pct(firstTry(row)) : "–") : null,
          final && final[0] != null ? h("td", { class: "num" }, pct(final[0]))
            : h("td", { class: "num sofar", title: final && final[3] ? final[3] : "so far" }, soFar != null ? pct(soFar) : "–"),
          h("td", { class: "num opt" }, final ? pct(final[1]) : "–"),
          h("td", { class: "num opt" }, final ? pct(final[2]) : "–"));
        if (!open) return [tr];
        const answers = run.answers.filter((a) => a.id === row.id).sort((a, b) => a.run - b.run);
        return [tr, h("tr", { class: "detail" }, h("td", { colspan: repairRun ? "7" : "6" },
          h("div", { class: "answers" }, answers.length ? answers.map(answerCard) : h("p", { class: "muted" }, "No answer yet."))))];
      })));
    return h("section", { class: "panel" },
      h("div", { class: "packhead" },
        h("div", null, h("h2", null, title), h("p", { class: "muted small", style: "margin:0" }, `${rows.length} tasks · ${about}`)),
        h("div", { class: "score" }, P + F ? pct(P / (P + F)) : "–", h("small", null, s ? "pass@1, all answers" : "passed so far"))),
      h("div", { class: "seg", role: "img", "aria-label": `${P} passed, ${F} failed, ${U} not graded, ${T - P - F - U} to go` },
        h("span", { class: "p", style: `width:${(100 * P) / T}%` }), h("span", { class: "f", style: `width:${(100 * F) / T}%` }),
        h("span", { class: "u", style: `width:${(100 * U) / T}%` })),
      h("div", { class: "legend" },
        h("span", null, h("i", { style: "background:var(--ok)" }), `${P} passed`),
        h("span", null, h("i", { style: "background:var(--bad)" }), `${F} failed`),
        U ? h("span", null, h("i", { style: "background:var(--warn)" }), `${U} not graded`) : null,
        h("span", null, h("i", { style: "background:var(--bar)" }), `${T - P - F - U} to go`),
        h("span", null, "Click a task to read its answers.")),
      table);
  }

  // --- snap measurement ----------------------------------------------------------------
  function snapPanel(snap) {
    const m = snap.metrics || {}, speed = m.speed || {};
    const version = ((m.snap_list || "").split("\n")[1] || "").trim().split(/\s+/).slice(1, 3).join(" rev ");
    const engine = /engine:\s*(\S+)/.exec(m.snap_status || "");
    const disk = Object.values(m.disk_bytes || {}).reduce((a, b) => a + b, 0);
    const rss = (m.server_processes || []).reduce((a, p) => a + (p.rss_kib || 0), 0) * 1024;
    const total = (m.machine && m.machine.memory_kib && m.machine.memory_kib.MemTotal || 0) * 1024;
    return h("section", { class: "panel" },
      h("h2", null, "Snap on this machine ", h("span", { class: "muted" }, stamp(snap.id))),
      h("p", { class: "lede" }, "What the qwen3-coder snap needs: disk, memory and generation speed, from measure_snap.py."),
      h("div", { class: "tiles" },
        tile("Speed", num(speed.median_tokens_per_second) ? `${speed.median_tokens_per_second}` : "–", "completion tokens / s, median"),
        tile("Answer time", span(speed.median_seconds), `median of ${(speed.requests || []).length} requests`),
        tile("Server memory", rss ? gb(rss) : "–", total ? `of ${gb(total)} in the VM` : "resident"),
        tile("Disk", disk ? gb(disk) : "–", "snap and its data")),
      h("dl", { class: "kv", style: "margin-top:16px" },
        h("dt", null, "Snap"), h("dd", null, version || "–"),
        h("dt", null, "Engine"), h("dd", null, engine ? engine[1] : "–"),
        h("dt", null, "Model"), h("dd", null, speed.model || "–"),
        h("dt", null, "Machine"), h("dd", null, `${(m.machine || {}).system || "–"}, ${(m.machine || {}).cpus ?? "?"} CPUs`)));
  }

  function empty() {
    return h("section", { class: "panel" },
      h("h1", null, "No runs yet"),
      h("p", null, "Runs appear here as soon as they start. In the Ubuntu VM, from the repo folder:"),
      h("code", { class: "cmd" }, "python3 scripts/measure_snap.py --base-url http://localhost:8340/v1 --requests 5\npython3 scripts/run_evals.py    --base-url http://localhost:8340/v1 --runs 5 --k 3 --allow-exec"),
      h("p", { class: "muted small" }, "This page reads results/ only. It refreshes every 2 seconds while a run is live."));
  }

  // --- render loop ---------------------------------------------------------------------
  function render() {
    const main = $("#main"), run = state.run;
    renderSelect();
    renderStatus(run);
    tick();
    if (state.error) {
      main.replaceChildren(h("section", { class: "panel" }, h("p", { class: "error" }, state.error)));
      return;
    }
    if (!run) { renderBar(null); main.replaceChildren(empty()); return footer(); }
    const parts = [];
    if (run.kind === "evals") {
      const p = run.progress, next = run.status === "running" ? nextCell(p) : null;
      const fresh = new Set();
      run.answers.forEach((a) => { const key = `${a.id}#${a.run}`; if (!state.seen.has(key)) { fresh.add(key); state.seen.add(key); } });
      if (fresh.size === run.answers.length) fresh.clear();       // first draw: no pop on every cell
      renderBar(p);
      parts.push(overview(run));
      const suites = [];
      for (const t of p.tasks) if (!suites.includes(t.suite)) suites.push(t.suite);
      for (const suite of suites) parts.push(pack(run, suite, p.tasks.filter((t) => t.suite === suite), next, fresh));
      if (state.snap) parts.push(snapPanel(state.snap));
    } else {
      renderBar({ done: 1, planned: 1 });
      parts.push(snapPanel(run));
    }
    main.replaceChildren(...parts);
    footer();
  }
  function footer() {
    const foot = $("#foot");
    if (STATIC) {
      foot.textContent = `Snapshot of finished runs, exported ${when(STATIC.generated)} with scripts/lab_ui.py --export.`;
    } else {
      const live = state.run && state.run.status === "running";
      foot.textContent = `Reading results/ on this machine through scripts/lab_ui.py · updated ${state.updated ? state.updated.toLocaleTimeString() : "–"}${live ? " · refreshing every 2 s" : ""}`;
    }
  }

  async function select(id, push) {
    state.id = id;
    state.seen = new Set();
    state.open = new Set();
    if (push) history.replaceState(null, "", `#run=${encodeURIComponent(id)}`);
    await refresh(false);
  }
  async function refresh(withList) {
    try {
      if (withList || !state.runs.length) {
        state.runs = await loadList();
        const newestEvals = state.runs.find((r) => r.kind === "evals");
        if (state.follow && newestEvals && newestEvals.id !== state.id) state.id = newestEvals.id;
        if (!state.id && state.runs[0]) state.id = state.runs[0].id;
        const snapEntry = state.runs.find((r) => r.kind === "snap");
        state.snap = snapEntry ? await loadRun(snapEntry.id) : null;
      }
      state.run = state.id ? await loadRun(state.id) : null;
      const entry = state.run && state.runs.find((r) => r.id === state.run.id);
      if (entry && state.run.progress) Object.assign(entry, { status: state.run.status, done: state.run.progress.done, planned: state.run.progress.planned });
      state.error = null;
      state.updated = new Date();
    } catch (err) {
      state.error = `Could not read the runs: ${err.message}. Is scripts/lab_ui.py still running?`;
    }
    render();
  }
  function schedule() {
    if (STATIC) return;
    setTimeout(async () => {
      state.polls += 1;
      const live = state.run && state.run.status === "running";
      if (live || state.polls % LIST_EVERY === 0) await refresh(state.polls % LIST_EVERY === 0);
      schedule();
    }, POLL_MS);
  }

  $("#run-select").addEventListener("change", (e) => { state.follow = false; select(e.target.value, true); });
  window.addEventListener("hashchange", () => {
    const id = decodeURIComponent((location.hash.match(/run=([^&]+)/) || [])[1] || "");
    if (id && id !== state.id) { state.follow = false; select(id, false); }
  });
  state.timer = setInterval(tick, 1000);
  const fromHash = decodeURIComponent((location.hash.match(/run=([^&]+)/) || [])[1] || "");
  if (fromHash) state.id = fromHash;
  refresh(true).then(schedule);
})();
