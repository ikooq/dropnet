// Dropnet live demo: real FTC reports in an in-memory Relate database (WebAssembly), no server.
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x) => `${(100 * x).toFixed(1)}%`;
const fmt = (x) => Number(x || 0).toLocaleString("en-US");
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (d, year = false) => (d ? `${MON[+d.slice(5, 7) - 1]} ${+d.slice(8, 10)}${year ? ", " + d.slice(0, 4) : ""}` : "");
const dash = (n) => n.replace(/(\d{3})(\d{3})(\d{4})/, "$1-$2-$3");
const prefixOf = (b) => `${b.slice(0, 3)}-${b.slice(3, 6)}`;
const rangeOf = (b) => `${prefixOf(b)}-xxxx`;
const flagReports = (reports) => `${fmt(reports)} reports used for flagging (caller area code differs)`;
const rangeReports = (all, eligible) => `${fmt(all)} all reports${eligible == null ? "" : ` · ${flagReports(eligible)}`}`;
const LABEL = { DEBT: "Debt relief", IMPOSTER_GOV: "Impersonation", MEDICAL: "Medical", OTHER: "Other", DROPPED: "Dropped call",
  NONE: "No subject", WARRANTY: "Warranty", HOME: "Home improvement", TRAVEL: "Travel", PRIZES: "Prizes", ENERGY: "Energy",
  TECH: "Tech support", WORK: "Work from home" };
const DATA_V = 23;  // bump with the data files so browsers and the Pages cache fetch fresh copies
// Set this URL in the same release that publishes the verified, complete result.
const PUBLISHED_PREDICTION_RESULT = "prediction/result-2026-12-08.json?v=1";
const MIN_FLAG_NUMBERS = 5;
const GRAPH_IDLE_MS = 30_000;
const GRAPH_BUILD_LIMIT_MS = 120_000;
const GRAPH_UNAVAILABLE = "The graph could not load; the number check still works.";
const GRAPH_BROWSER = "The graph needs a newer browser; the number check still works.";
const VIEWER_UNAVAILABLE = "The graph drawing could not load; the number check still works. You can still open related ranges below.";
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
let data, cy, graphReady, graphFailed, requestGraph, lookupTrip, renderer, latestGraphRequest = 0;
let showPendingRange;

function updateReturnControls(id) {
  $(".graph-navigation").hidden = !lookupTrip;
  $("#return-range").hidden = !lookupTrip || lookupTrip.range === id;
  $("#return-range").textContent = lookupTrip?.replay ? "Back to first range" : "Back to checked range";
  $("#return-lookup").textContent = lookupTrip?.replay ? "Back to range verification" : "Back to number result";
}

function openFromLookup(range, id, trigger, replay = false) {
  lookupTrip = { range, trigger, replay };
  openPool(id, true);
}

$("#return-range").addEventListener("click", () => openPool(lookupTrip.range, true));
$("#return-lookup").addEventListener("click", () => {
  const target = lookupTrip?.trigger.isConnected ? lookupTrip.trigger : $("#num-in");
  target.focus();
});

function scrollToSection(id) {
  const section = document.getElementById(id);
  if (location.hash === `#${id}` && section && !section.hidden) section.scrollIntoView();
}

function whenNear(element, show) {
  const observer = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    observer.disconnect();
    show();
  }, { rootMargin: "240px" });
  observer.observe(element);
}

function showGraphFailure(message) {
  graphFailed = true;
  $("#engine").textContent = message;
  $("#graph-status").textContent = message;
}

function startGraph() {
  if (typeof Worker !== "function" || typeof WebAssembly !== "object") throw new Error(GRAPH_BROWSER);
  // Some browsers accept a second argument to Worker but ignore it entirely.
  let moduleOptionRead = false;
  let worker;
  try {
    worker = new Worker(new URL("graph-worker.js?v=8", import.meta.url), {
      get type() { moduleOptionRead = true; return "module"; },
    });
  } catch (error) {
    throw new Error(error.name === "NotSupportedError" ? GRAPH_BROWSER : GRAPH_UNAVAILABLE);
  }
  if (!moduleOptionRead) {
    worker.terminate();
    throw new Error(GRAPH_BROWSER);
  }
  const pending = new Map();
  let nextId = 0, failure;
  function fail() {
    if (failure) return;
    failure = new Error(GRAPH_UNAVAILABLE);
    worker.terminate();
    for (const { reject, timeout, deadline } of pending.values()) {
      clearTimeout(timeout);
      clearTimeout(deadline);
      reject(failure);
    }
    pending.clear();
    showGraphFailure(failure.message);
  }
  worker.addEventListener("message", ({ data: reply }) => {
    if (reply.type === "metadata") {
      if (data) return;
      data = reply.metadata;
      showPendingRange?.();
      renderLookupFlagDate();
      renderStatic();
      if (data.eval?.early_warning?.example) {
        if (location.hash === "#early") renderEarly();
        else {
          $("#early").hidden = false;
          whenNear($("#early"), renderEarly);
        }
      }
      scrollToSection("early");
      scrollToSection("prereg");
      return;
    }
    const request = pending.get(reply.id);
    if (!request) return;
    if (reply.type === "progress") {
      if (request.type === "build") {
        clearTimeout(request.timeout);
        request.timeout = setTimeout(fail, GRAPH_IDLE_MS);
      }
      return;
    }
    pending.delete(reply.id);
    clearTimeout(request.timeout);
    clearTimeout(request.deadline);
    if (reply.error) request.reject(new Error(reply.error));
    else request.resolve(reply.value);
  });
  worker.addEventListener("error", (event) => {
    event.preventDefault();
    fail();
  });
  worker.addEventListener("messageerror", fail);
  requestGraph = (type, values) => new Promise((resolve, reject) => {
    if (failure) { reject(failure); return; }
    const id = ++nextId;
    const timeout = setTimeout(fail, type === "build" ? GRAPH_IDLE_MS : 15_000);
    // A progressing download is different from an idle worker. Bound both cases.
    const deadline = type === "build" ? setTimeout(fail, GRAPH_BUILD_LIMIT_MS) : undefined;
    pending.set(id, { resolve, reject, timeout, deadline, type });
    try { worker.postMessage({ id, type, ...values }); }
    catch { fail(); }
  });
  return requestGraph("build", {
    url: new URL(`data/graph-browser.json?v=${DATA_V}`, location.href).href,
    fallbackUrl: new URL(`data/graph.json?v=${DATA_V}`, location.href).href,
  })
    .catch(() => { fail(); throw failure; });
}

async function q(cypher, params) {
  await graphReady;
  return requestGraph("query", { cypher, params });
}

function loadRenderer() {
  return renderer ??= new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = new URL("./vendor/cytoscape-3.30.2/cytoscape.min.js", import.meta.url).href;
    const finish = () => {
      clearTimeout(timeout);
      script.onload = script.onerror = null;
      const viewer = typeof window.cytoscape === "function" ? window.cytoscape : null;
      if (!viewer) {
        renderer = null;
        script.remove();
      }
      resolve(viewer);
    };
    const timeout = setTimeout(finish, 15_000);
    script.onload = script.onerror = finish;
    document.head.append(script);
  });
}
function hbar(label, value, max, ours) {
  return `<div class="hbar ${ours ? "ours" : ""}"><span>${label}</span><div class="track"><div class="fill"
    style="width:${Math.max(1, (100 * value) / max)}%"></div></div><span class="v">${pct(value)}</span></div>`;
}

function renderStatic() {
  const s = data.summary, ev = data.eval;
  $("#lede").innerHTML = `People reported <b>${fmt(s.reports)}</b> unwanted calls to the FTC between ${day(s.first_day)} and
    ${day(s.last_day, true)}. <b>${pct(s.single_report_numbers_share)}</b> of the numbers were reported only once. Dropnet groups complaints by number range to help analysts investigate patterns.`;
  if (ev) {
    const max = Math.max(ev.dropnet.coverage, ev.blocklist_all_seen.coverage);
    $("#eval-caption").innerHTML = `Rules learned from the ${fmt(ev.train_reports)} reports before ${day(ev.split_day)}, then
      tested on the ${fmt(ev.test_reports)} that came after.`;
    $("#eval-bars").innerHTML = hbar(`Every previously reported number`, ev.blocklist_all_seen.coverage, max)
      + hbar(`Numbers with 2+ reports`, ev.baseline.coverage, max)
      + (ev.dropnet_geographic ? hbar(`Dropnet: ${fmt(ev.dropnet_geographic.block_rules)} geographic ranges added`, ev.dropnet_geographic.coverage, max, true) : "")
      + (ev.naive_geographic ? hbar(`Simple count ranking: same range budget`, ev.naive_geographic.coverage, max) : "")
      + hbar(`Dropnet: geographic and toll-free ranges`, ev.dropnet.coverage, max, true);
    const rb = ev.robustness;
    $("#eval-note").innerHTML = `${fmt(ev.dropnet.new_numbers_caught)} later reports matched numbers not previously reported.${rb ? ` We repeated the test from ${rb.rolling_summary.splits} different start days: Dropnet matched at
      least ${rb.rolling_summary.min_lift.toFixed(1)} times as many reports every time, ${rb.rolling_summary.median_lift.toFixed(1)} times typically.` : ""}${ev.early_warning ? ` Replayed day by day, ${fmt(ev.early_warning.numbers_first_seen_after_flag)} numbers
      first appeared in a range that was already flagged, a median of ${ev.early_warning.days_first_complaint_to_flag.median} days after its first complaint.` : ""} The price: a range rule can affect up to
      10,000 numbers. FTC complaints lack independent labels for legitimate calls, so false-positive impact is unknown.`;
    if (ev.naive_geographic) {
      $("#simple-ranking-download").hidden = false;
      $("#eval-note").innerHTML += ` At the same geographic prefix budget, the simple count ranking matched ${pct(ev.naive_geographic.coverage)} of later complaints versus ${pct(ev.dropnet_geographic.coverage)} for Dropnet. The simple ranking covered more complaints in this hold-out; the graph adds context for manual review, not a measured coverage advantage. Neither method measures fraud or prevented calls. <a href="https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#post-hoc-control-on-the-published-forward-cohorts">The separate post-hoc forward control also favored the simple ranking.</a>`;
    }
  }
  $("#spoof-bars").innerHTML = data.profile.filter((p) => p.reports > 1000).sort((a, b) => b.neighbor_share - a.neighbor_share)
    .map((p) => hbar(esc(LABEL[p.subject] || p.label), p.neighbor_share, 1)).join("");
  $("#agent-note").textContent = "A historical agent experiment measured agreement with Dropnet's own labels and advice, not independently verified spoofing or correct blocking decisions.";
  $("#source").textContent = data.caution;
}

// one flagged range on a timeline: numbers appearing for the first time, before and after Dropnet flagged the range
const addDays = (d, k) => new Date(Date.parse(d + "T00:00:00Z") + k * 864e5).toISOString().slice(0, 10);
const daysBetween = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);
function renderEarly() {
  const ew = data.eval?.early_warning, ex = ew?.example;
  if (!ex) return;
  const before = ex.numbers - ex.numbers_after_flag;
  $("#early-story").innerHTML = `On <b>${day(ex.first_day)}</b> one number from ${esc(rangeOf(ex.block))} was reported.
    By <b>${day(ex.flag_day)}</b>, ${fmt(before)} different numbers from it had been reported by consumers outside the caller's
    area code, enough for Dropnet to flag the range. Over the next ${daysBetween(ex.flag_day, ex.last_day)} days,
    <b>${fmt(ex.numbers_after_flag)} more numbers</b> from the same range appeared in complaints for the first time.
    No list of numbers could have contained them, because nobody had reported them yet. The range was already flagged.`;
  $("#early-note").textContent = `This is the clearest case, picked as ${ex.selection}. Across all ${fmt(ew.ranges_flagged)} ranges
    flagged in the replay, ${fmt(ew.numbers_first_seen_after_flag)} numbers first appeared after their range was flagged, which took a median
    of ${ew.days_first_complaint_to_flag.median} days from the first complaint. Each day is judged with the previous days' complaints only.`;
  $("#early-cap").textContent = `New numbers from ${rangeOf(ex.block)} per filing day, ${day(ex.window[0])} to ${day(ex.window[1], true)}.
    Grey: before the range was flagged. Red: after.`;
  $("#early").hidden = false;
  const svgW = $("#early-svg").getBoundingClientRect().width || 640;
  const n = daysBetween(ex.window[0], ex.window[1]) + 1, W = Math.round(Math.min(640, Math.max(300, svgW))), H = W < 480 ? 240 : 300, top = 34, base = H - 28, left = 8, right = 8;
  const byDay = new Map(ex.days.map((d) => [d.day, d.new_numbers]));
  const max = Math.max(...ex.days.map((d) => d.new_numbers)), bw = (W - left - right) / n, y = (v) => base - ((base - top) * v) / max;
  const x = (d) => left + daysBetween(ex.window[0], d) * bw;
  let bars = "";
  for (let i = 0; i < n; i++) {
    const d = addDays(ex.window[0], i), v = byDay.get(d) || 0;
    if (!v) continue;
    bars += `<rect class="${d > ex.flag_day ? "after" : "before"}" x="${(x(d) + 1).toFixed(1)}" y="${y(v).toFixed(1)}"
      width="${Math.max(1, bw - 2).toFixed(1)}" height="${(base - y(v)).toFixed(1)}"><title>${day(d)}: ${v} new number${v > 1 ? "s" : ""}</title></rect>`;
  }
  const fx = x(ex.flag_day) + bw, sx = x(ex.first_day) + bw / 2;
  const ticks = [ex.window[0], ex.window[1]].map((d, i) => `<text class="tick" x="${i ? W - right : left}" y="${H - 8}"
    text-anchor="${i ? "end" : "start"}">${day(d)}</text>`).join("");
  $("#early-svg").setAttribute("viewBox", `0 0 ${W} ${H}`);
  $("#early-svg").innerHTML = `<line class="axis" x1="${left}" x2="${W - right}" y1="${base}" y2="${base}"/>${bars}
    <line class="flag" x1="${fx}" x2="${fx}" y1="${top - 22}" y2="${base}"/>
    <text class="flag-label" x="${fx + 6}" y="${top - 10}">Flagged ${day(ex.flag_day)}</text>
    <circle class="first" cx="${sx}" cy="${base + 7}" r="3.5"/><text class="tick" x="${sx}" y="${H - 8}" text-anchor="middle">${x(ex.first_day) - left > 60 ? "first report" : ""}</text>
    <text class="tick" x="${W - right}" y="${top - 10}" text-anchor="end">${max} a day at most</text>${ticks}`;
  $("#early-show").onclick = () => { check(ex.block + "0000", true); $(".hero").scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth" }); };
}
let earlyResize;
addEventListener("resize", () => {
  clearTimeout(earlyResize);
  if ($("#early-svg").hasChildNodes()) earlyResize = setTimeout(renderEarly, 200);
});

// the pre-registered forward test: frozen lists, fixed test set and pass marks; result shown once it exists
let predRanges;
const loadPredRanges = () => predRanges ??= fetch("prediction/ranges.txt?v=" + DATA_V).then((r) => {
  if (!r.ok) throw new Error(r.status);
  return r.text();
}).then((t) => new Set(t.split(/\r?\n/).map((l) => l.split("\t")[0]).filter(Boolean)));
async function renderPrereg() {
  const get = (u) => fetch(u).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const m = await get("prediction/manifest.json?v=" + DATA_V);
  if (!m) return;
  const res = PUBLISHED_PREDICTION_RESULT ? await get(PUBLISHED_PREDICTION_RESULT) : null;
  const fr = m.frozen, tr = m.training, toll = fr.ranges - fr.geographic_ranges;
  $("#prereg-lede").textContent = `Dropnet froze its lists and recorded the test and pass marks on ${day(m.frozen_on, true)}.
    The primary filing window starts after the training cutoff on ${day(tr.last_filing_day)} and includes some dates before
    the public freeze. The report also scores the later filing subset. Both use the frozen lists.`;
  $("#prereg-facts").innerHTML = [
    ["Frozen", day(m.frozen_on, true)],
    ["Learned from", `${fmt(tr.reports)} complaints in ${tr.files} daily files, ${day(tr.first_file)} to ${day(tr.last_file)}`],
    ["Frozen lists", `${fmt(fr.geographic_ranges)} geographic ranges, ${fmt(toll)} toll-free ranges, ${fmt(fr.numbers)} repeat numbers`],
    ["Test set", `complaints filed after ${day(tr.last_filing_day)}, in files published after ${day(tr.last_file)}`],
    ["FTC file cutoff", res ? `Dec 8, 2026 · ${fmt(res.filed_after_freeze.complaints)} complaints scored` : "Dec 8, 2026"],
  ].map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("");
  const f = res?.filed_after_freeze, c = res?.called_after_freeze;
  const seen = f && f.never_seen_numbers.complaints ? f.never_seen_numbers.in_a_frozen_geographic_range / f.never_seen_numbers.complaints : null;
  const verdicts = new Map((res?.hypotheses || []).map((h) => [h.id, h]));
  const matchRates = (cohort, id) => {
    if (!cohort?.complaints) return null;
    const { numbers_only, numbers_and_geographic_ranges } = cohort.hits;
    return `${pct(numbers_only / cohort.complaints)} → ${pct(numbers_and_geographic_ranges / cohort.complaints)}, ${verdicts.get(id)?.value}×`;
  };
  const tests = [
    ["H1", "Numbers + geographic ranges match at least 2× the complaints that numbers alone match", f,
      matchRates(f, "H1")],
    ["H2", "The same holds for complaints filed after the cutoff (Nov 18) with a valid call date after that cutoff", c,
      matchRates(c, "H2")],
    ["H3", "At least 10% of complaints about never-seen numbers fall in a frozen geographic range", f,
      seen !== null && pct(seen)],
  ];
  $("#prereg-tests").innerHTML = tests.map(([id, t, data, shown]) => {
    const verdict = verdicts.get(id)?.passed;
    const st = !data || verdict === undefined ? ["pending", "Awaiting verified result"]
      : verdict === null ? ["pending", "Not evaluable: denominator is zero"]
      : verdict ? ["pass", `Passed: ${shown}`] : ["fail", `Failed: ${shown}`];
    return `<li><span>${esc(t)}</span><b class="status ${st[0]}">${esc(st[1])}</b></li>`;
  }).join("");
  $("#prereg-proof").innerHTML = `SHA-256 of the frozen range list: <code>${fr.ranges_sha256.slice(0, 16)}…</code>
    <a href="https://github.com/ikooq/dropnet/tree/main/docs/prediction" target="_blank" rel="noopener">Lists, hashes and protocol</a>.
    ${res ? "The result is published, including any failed hypotheses." : "The result will be published after the Dec 8 file window closes and inputs are verified."}`;
  $("#prereg").hidden = false;
  scrollToSection("prereg");
}

const NUMBERING_QUERY = `MATCH (b:Block {npa_nxx: $block})<-[:USES_BLOCK]-(pool:Pool)
OPTIONAL MATCH (b)-[:HELD_BY]->(c:Carrier)-[:PART_OF]->(g:CarrierGroup)
OPTIONAL MATCH (b)<-[:PART_OF]-(s:SubBlock {id: $subblock})
  -[:ASSIGNED_TO]->(a:Carrier)-[:PART_OF]->(ag:CarrierGroup)
OPTIONAL MATCH (c)<-[:HELD_BY]-(other:Block)<-[:USES_BLOCK]-(p:Pool)
WHERE other.npa_nxx <> $block
RETURN pool.id AS pool, pool.subjects AS subjects, g.name AS holder, c.ocn AS ocn,
       ag.name AS assignee, a.ocn AS assignee_ocn,
       other.npa_nxx AS related_block, p.id AS related_pool
ORDER BY p.reports DESC, related_block`;

function numberingFor(block, subblock = "") {
  return q(NUMBERING_QUERY, { block, subblock });
}

const REPLAY_QUERY = `MATCH (:Pool)-[:USES_BLOCK]->(start:Block {npa_nxx: $start})
  -[:HELD_BY]->(c:Carrier {ocn: $ocn})<-[:HELD_BY]-(related:Block {npa_nxx: $related})<-[:USES_BLOCK]-(:Pool)
MATCH (c)-[:PART_OF]->(g:CarrierGroup)
RETURN DISTINCT start.npa_nxx AS start, c.ocn AS ocn, g.name AS holder, related.npa_nxx AS related`;

const REPLAY_ASSIGNMENTS_QUERY = `OPTIONAL MATCH (:Pool)-[:USES_BLOCK]->(start:Block {npa_nxx: $start})
OPTIONAL MATCH (start)-[:HELD_BY]->(startCarrier:Carrier)
OPTIONAL MATCH (:Pool)-[:USES_BLOCK]->(related:Block {npa_nxx: $related})
OPTIONAL MATCH (related)-[:HELD_BY]->(relatedCarrier:Carrier)
RETURN start.npa_nxx AS start, related.npa_nxx AS related,
       startCarrier.ocn AS start_ocn, relatedCarrier.ocn AS related_ocn`;

function explainReplayMismatch(start, related, ocn, row) {
  const missing = [!row?.start && prefixOf(start), !row?.related && prefixOf(related)].filter(Boolean);
  if (missing.length) return `Flagged range missing from this demo graph: ${missing.join(", ")}.`;
  const unassigned = [!row.start_ocn && prefixOf(start), !row.related_ocn && prefixOf(related)].filter(Boolean);
  if (unassigned.length) return `NANPA prefix assignment unavailable in this snapshot: ${unassigned.join(", ")}.`;
  if (row.start_ocn !== row.related_ocn) {
    return `The ranges have different prefix holders: ${prefixOf(start)} uses OCN ${row.start_ocn} and ${prefixOf(related)} uses OCN ${row.related_ocn}.`;
  }
  if (row.start_ocn !== ocn) return `Both ranges share OCN ${row.start_ocn}. The link claims OCN ${ocn}.`;
  return "The numbering records show the claimed OCN, but the graph did not verify the shared holder path.";
}

function replayUrl(start, related, ocn) {
  const url = new URL(location.pathname, location.origin);
  url.hash = `review=${start}.${related}.${ocn}`;
  return url.href;
}

function runInConsole(query, params) {
  $("#q-text").value = query;
  queryParams = params;
  $("#q-text").focus();
  run();
}

let latestReplay = 0;
async function renderReplay(focus = true) {
  const request = ++latestReplay;
  const panel = $("#replay-review");
  panel.hidden = !location.hash.startsWith("#review=");
  $(".hero .range").hidden = !panel.hidden;
  if (panel.hidden) return;
  ++latestLookup;
  $("#num-out").replaceChildren();
  $("#num-in").value = "";
  $("#num-status").textContent = "";
  lookupTrip = null;
  updateReturnControls();
  const actions = $("#replay-actions"), status = $("#replay-status"), retry = $("#replay-retry");
  actions.hidden = retry.hidden = true;
  $("#replay-claim").textContent = "";
  status.textContent = "Verifying in the browser graph…";
  if (focus) $("#replay-title").focus();
  const hint = /^#review=([2-9]\d{5})\.([2-9]\d{5})\.([A-Z0-9]{4})$/.exec(location.hash);
  if (!hint || hint[1] === hint[2]) {
    status.textContent = "This review link is invalid. Ask the sender to copy the review summary again.";
    return;
  }
  const [, start, related, ocn] = hint;
  const params = { start, related, ocn };
  $("#replay-claim").textContent = `${prefixOf(start)} → holder OCN ${ocn} ← ${prefixOf(related)}.`;
  try {
    const [row] = await q(REPLAY_QUERY, params);
    if (request !== latestReplay) return;
    if (!row) {
      const [assignments] = await q(REPLAY_ASSIGNMENTS_QUERY, { start, related });
      if (request === latestReplay) status.textContent = `This snapshot did not verify the shared holder. ${explainReplayMismatch(start, related, ocn, assignments)}`;
      return;
    }
    status.textContent = `Verified in Relate. Both flagged ranges share ${row.holder} (OCN ${row.ocn}) in this snapshot.`;
    for (const [button, range] of [["#replay-start", start], ["#replay-related", related]]) {
      const target = $(button);
      target.textContent = `Open range ${prefixOf(range)} in graph`;
      target.onclick = () => openFromLookup(`POOL-${start}`, `POOL-${range}`, target, true);
    }
    $("#replay-cypher").onclick = () => runInConsole(REPLAY_QUERY, params);
    actions.hidden = false;
  } catch {
    if (request !== latestReplay) return;
    status.textContent = "The graph could not verify the link. Try again when it is available.";
    retry.hidden = false;
  }
}

$("#replay-retry").addEventListener("click", () => {
  if (graphFailed) connectGraph();
  renderReplay();
});

function reviewPeer(block, matches) {
  // Prefer the published walkthrough when the live traversal includes that range.
  return (block === "771999" && matches.find((row) => row.related_block === "689999"))
    || matches.find((row) => row.related_pool);
}

let numberingPreview;
function loadNumberingPreview() {
  // The same file is fetched for every checked number. Related ranges still come from Cypher.
  if (numberingPreview) return numberingPreview;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10_000);
  numberingPreview = fetch(`data/numbering-preview.json?v=${DATA_V}`, { signal: controller.signal })
    .then((response) => {
      if (!response.ok) throw new Error("Numbering snapshot unavailable");
      return response.json();
    }).catch(() => { numberingPreview = null; }).finally(() => clearTimeout(timeout));
  return numberingPreview;
}

function reviewHolder(ocn, totals) {
  if (totals[ocn] == null) return;
  $("#review-decision [data-review-context]").textContent =
    `${fmt(totals[ocn])} flagged ranges share this prefix holder's OCN ${ocn}.`;
}

function renderNumbering(target, block, matches, subblock = "", live = true) {
  if (!matches.length) return;
  const [row] = matches;
  if (!row.holder && !subblock) return;
  const panel = $("#numbering-template").content.cloneNode(true);
  panel.querySelector("[data-prefix-holder]").innerHTML = `<b>Prefix holder · ${prefixOf(block)}</b><br>
    ${row.holder ? `${esc(row.holder)} (OCN ${esc(row.ocn)})` : "Assignment unavailable in this demo slice."}`;
  const assignee = panel.querySelector("[data-block-assignee]");
  assignee.hidden = !subblock;
  if (subblock) assignee.innerHTML = `<b>1,000-number block assignee · ${prefixOf(block)}-${subblock.slice(-1)}xxx</b><br>
    ${row.assignee ? `${esc(row.assignee)} (OCN ${esc(row.assignee_ocn)})` : "Assignment unavailable in this demo slice."}`;
  const peers = matches.filter((x) => x.related_pool);
  const related = panel.querySelector("[data-related-ranges]");
  if (row.ocn && live) {
    const peer = reviewPeer(block, matches);
    if (peer) {
      const path = panel.querySelector("[data-holder-path]");
      path.textContent = `${prefixOf(block)} → holder OCN ${row.ocn} ← ${prefixOf(peer.related_block)}. Both ranges are flagged.`;
      path.hidden = false;
    }
    const shown = new Set([block, ...peers.map((p) => p.related_block)]).size;
    const coverage = panel.querySelector("[data-ocn-coverage]");
    coverage.textContent =
      `Flagged ranges sharing OCN ${row.ocn}: ${fmt(shown)} of ${fmt(data.flaggedTotalsByOcn[row.ocn])} shown (the demo holds ${fmt(data.sliceRangeCount)} of ${fmt(data.summary.campaigns.pool)} flagged ranges)`;
    coverage.parentElement.hidden = false;
    const fullList = panel.querySelector("[data-full-ocn-list]");
    fullList.href = `data/flagged-ranges-by-ocn.csv?v=${DATA_V}`;
    fullList.parentElement.hidden = false;
    related.innerHTML = peers.length
      ? `<ul class="chips">${peers.map((p) => `<li><button type="button" data-pool="${esc(p.related_pool)}"${p === peer ? " data-featured-range" : ""}>${prefixOf(p.related_block)}</button></li>`).join("")}</ul>`
      : `<p class="quiet">No other flagged ranges with this OCN are included in the demo slice.</p>`;
  }
  for (const button of related.querySelectorAll("button")) {
    button.addEventListener("click", () => {
      if (subblock) openFromLookup(row.pool, button.dataset.pool, button);
      else openPool(button.dataset.pool, true);
    });
  }
  if (live) {
    const details = panel.querySelector("[data-numbering-query]");
    details.hidden = false;
    const params = { block, subblock };
    details.querySelector("code").textContent = NUMBERING_QUERY;
    details.querySelector("[data-run-numbering-query]").addEventListener("click", () => runInConsole(NUMBERING_QUERY, params));
  }
  target.replaceChildren(panel);
}

async function renderLookupNumbering(target, block, subblock, review) {
  const assignment = target.querySelector("[data-lookup-assignment]");
  const status = target.querySelector("[role=status]");
  const retry = target.querySelector("button[data-graph-retry]");
  let live = false;
  // Render the assignments without waiting for the WASM download, graph load or traversal.
  loadNumberingPreview().then((snapshot) => {
    if (!snapshot || live || !target.isConnected) return;
    const holder = snapshot.holders.find((row) => row.block === block);
    const assignee = snapshot.subblocks.find((row) => row.subblock === subblock);
    if (!holder && !assignee) return;
    review.assignment = { holder: holder?.carrier, ocn: holder?.ocn,
      assignee: assignee?.carrier, assignee_ocn: assignee?.ocn };
    renderNumbering(assignment, block, [review.assignment], subblock, false);
    reviewHolder(holder?.ocn, snapshot.flagged_totals_by_ocn);
  });
  async function traverse() {
    try {
      const matches = await numberingFor(block, subblock);
      if (!target.isConnected) return;
      live = true;
      if (matches.length) {
        review.assignment = matches[0];
        review.peer = reviewPeer(block, matches);
        renderNumbering(assignment, block, matches, subblock);
        addReviewContext(block, matches[0], assignment.querySelector("[data-featured-range], [data-full-ocn-list][href]"));
        if (review.peer) {
          const link = $("[data-review-replay]");
          link.href = replayUrl(block, review.peer.related_block, review.assignment.ocn);
          link.hidden = false;
        }
      }
      const restoreFocus = document.activeElement === retry;
      retry.hidden = true;
      status.textContent = matches.length ? "" : "This range is outside the browser graph slice.";
      if (restoreFocus) ($("#review-decision button") || status).focus();
    } catch (error) {
      if (!target.isConnected) return;
      const unsupported = error.message === GRAPH_BROWSER;
      status.textContent = unsupported ? GRAPH_BROWSER : GRAPH_UNAVAILABLE;
      retry.hidden = unsupported;
      retry.removeAttribute("aria-disabled");
    }
  }
  retry.addEventListener("click", () => {
    if (retry.hasAttribute("aria-disabled")) return;
    retry.setAttribute("aria-disabled", "true");
    status.textContent = "Loading the graph…";
    if (graphFailed) connectGraph();
    traverse();
  });
  await traverse();
}

function flagDateText(evidence) {
  return `Flagged on ${day(evidence.flag_day)}; ${fmt(evidence.numbers_first_seen_after_flag)} of ${fmt(evidence.all_numbers)} numbers were first reported after that day. Counts all reported numbers, including area-code matches.`;
}

function renderLookupFlagDate() {
  const target = $("#lookup-flag-date");
  if (!target || !data) return;
  const evidence = data.rangeFlags[target.dataset.block];
  if (evidence) target.textContent = flagDateText(evidence);
  else target.innerHTML = 'The flag date is in the <a href="https://github.com/ikooq/dropnet#run-locally">full app</a>.';
  target.hidden = false;
}

async function renderNetworkAndWhatIf() {
  const n = (data.networks || [])[0];
  if (n) {
    const el = $("#net-panel");
    el.hidden = false;
    el.innerHTML = `<h2>${n.pools} ranges with related complaint patterns</h2>
      <p class="quiet">Reports for these ranges share consumer area codes, filing days and complaint categories: ${fmt(n.reports)} reports
      in all. The links do not prove a common operator. Open one to see its numbers.</p>
      <ul class="chips">${n.members.map((m) => `<li><button data-id="${esc(m.id)}"><b>${esc(rangeOf(m.id.replace("POOL-", "")))}</b> ${flagReports(m.reports)}</button></li>`).join("")}</ul>`;
    el.querySelectorAll("button[data-id]").forEach((b) => b.addEventListener("click", () => { openPool(b.dataset.id); $(".pools").scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth" }); }));
  }
  const top = await q("MATCH (c:Pool) RETURN c.id AS id, c.reports AS r ORDER BY r DESC LIMIT 12");
  $("#whatif").innerHTML = `<h2>What if a carrier had blocked these ranges?</h2>
    <p class="quiet">Pick ranges and count reports whose caller IDs match them. These are filing dates, not necessarily call dates. The count runs as Cypher on this page.</p>
    <ul class="chips">${top.map((c, i) => `<li><label><input type="checkbox" value="${esc(c.id)}" ${i < 3 ? "checked" : ""}> <b>${esc(rangeOf(c.id.replace("POOL-", "")))}</b></label></li>`).join("")}</ul>
    <button class="go small" id="wi-go">Count matching reports</button><div id="wi-out"></div>`;
  $("#wi-go").addEventListener("click", async () => {
    const ids = [...document.querySelectorAll("#whatif input:checked")].map((x) => x.value);
    let r;
    try {
      [r] = await q(`MATCH (c:Pool) WHERE c.id IN $ids
                    RETURN count(c) AS rules, sum(c.reports) AS reports, sum(c.numbers) AS numbers`, { ids });
    } catch (error) { $("#wi-out").textContent = error.message; return; }
    $("#wi-out").innerHTML = r.rules ? `<p><b>${fmt(r.reports)}</b> eligible reports from <b>${fmt(r.numbers)}</b> different numbers
      matched ${r.rules} rule${r.rules === 1 ? "" : "s"}. A rule could affect up to ${fmt(r.rules * 10000)} numbers,
      some belonging to legitimate callers. Pool totals exclude area-code matches; this is not an estimate of all affected traffic.</p>`
      : `<p class="quiet">Pick at least one range.</p>`;
  });
}

async function renderList() {
  const pools = await q("MATCH (c:Pool) RETURN c.id AS id, c.numbers AS numbers, c.reports AS reports, c.all_reports AS all_reports, c.states AS states, c.toll_free AS tf ORDER BY reports DESC LIMIT 40");
  $("#list").innerHTML = pools.map((c) => `<li><button class="camp-card" data-id="${esc(c.id)}"><div class="id">${esc(rangeOf(c.id.replace("POOL-", "")))}</div>
    <div class="meta">${rangeReports(c.all_reports, c.reports)} · ${c.numbers} distinct numbers used for flagging, ${c.states} states${c.tf ? ", toll-free" : ""}</div></button></li>`).join("");
  $("#list").querySelectorAll(".camp-card").forEach((b) => b.addEventListener("click", () => openPool(b.dataset.id)));
  if (pools.length && !latestGraphRequest) openPool(pools[0].id);
}

$("#range-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("#range-in"), status = $("#range-input-status");
  const match = /^(\d{3})-?(\d{3})$/.exec(input.value.trim());
  if (!match) {
    input.setAttribute("aria-invalid", "true");
    status.textContent = "Enter six digits, for example 365-826.";
    input.focus();
    return;
  }
  input.removeAttribute("aria-invalid");
  status.textContent = "";
  lookupTrip = null;
  updateReturnControls();
  openPool(`POOL-${match[1]}${match[2]}`, true);
});

function openSharedRange() {
  const fragment = new URLSearchParams(location.hash.slice(1));
  const range = location.hash.startsWith("#range=") && fragment.get("range");
  const back = $("#return-queue");
  back.hidden = true;
  if (!/^\d{6}$/.test(range)) return false;
  const week = fragment.get("week"), budget = fragment.get("budget");
  if (week && /^\d{4}-\d{2}-\d{2}$/.test(week) && ["100", "500", "1000"].includes(budget)) {
    back.href = `triage/#${new URLSearchParams({ week, budget })}`;
    back.hidden = false;
  }
  $("#range-in").value = prefixOf(range);
  lookupTrip = null;
  updateReturnControls();
  openPool(`POOL-${range}`, true);
  return true;
}

async function openPool(id, focus = false) {
  const request = ++latestGraphRequest, status = $("#graph-status");
  const blk = id.replace("POOL-", "");
  const retry = $("#graph-range-retry"), head = $("#head"), numbering = $("#graph-numbering");
  retry.hidden = true;
  status.textContent = "Loading range…";
  head.replaceChildren();
  delete head.dataset.rangeState;
  numbering.replaceChildren();
  cy?.destroy();
  cy = null;
  $("#ftc-graph").hidden = true;
  $("#legend").replaceChildren();
  $("#graph-detail").textContent = "";
  updateReturnControls(id);
  const showRangeHeader = (c, source) => {
    const detail = `<span>${rangeReports(c.all_reports, c.reports)}</span><span>${c.numbers} distinct numbers used for flagging</span>
      <span>${c.states} states</span><span>${day(c.f)} to ${day(c.l)}</span>
      ${data.rangeFlags[blk] ? `<p class="range-flag-date">${esc(flagDateText(data.rangeFlags[blk]))}</p>` : ""}`;
    if (head.firstElementChild) {
      head.querySelectorAll(":scope > :not(h3)").forEach((element) => element.remove());
      head.insertAdjacentHTML("beforeend", detail);
    } else {
      head.innerHTML = `<h3 tabindex="-1">${esc(rangeOf(blk))}</h3>${detail}`;
      if (focus) focusRange();
    }
    head.dataset.rangeState = source;
  };
  showPendingRange = () => {
    const snapshot = data?.rangeHeaders[blk];
    if (!snapshot) return;
    showRangeHeader(snapshot, "preview");
    const holder = data.rangeHolders[blk];
    if (holder) renderNumbering(numbering, blk, [holder], "", false);
    status.textContent = "Snapshot details shown. Loading the live graph…";
  };
  showPendingRange();
  const render = loadRenderer();
  let c, matches, nums, states, subj;
  try {
    [[c], matches, nums, states, subj] = await Promise.all([
      q("MATCH (c:Pool {id: $id}) RETURN c.numbers AS numbers, c.reports AS reports, c.all_reports AS all_reports, c.states AS states, c.first_day AS f, c.last_day AS l", { id }),
      numberingFor(blk),
      q(`MATCH (:Pool {id: $id})-[:USES_BLOCK]->(b:Block)<-[:IN_BLOCK]-(n:Number) RETURN b.npa_nxx AS b, n.number AS n, n.reports AS r`, { id }),
      q(`MATCH (:Pool {id: $id})-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(n:Number)-[r:CALLED_INTO]->(s:State)
         RETURN n.number AS n, s.name AS s, r.reports AS c ORDER BY c DESC`, { id }),
      q(`MATCH (:Pool {id: $id})-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(n:Number)-[r:ABOUT]->(s:Subject)
         RETURN n.number AS n, s.code AS s, r.reports AS c`, { id }),
    ]);
    if (!c) throw new Error("This range is outside the browser graph slice.");
  } catch (error) {
    if (request === latestGraphRequest) {
      showPendingRange = null;
      status.textContent = error.message;
      if (graphFailed && error.message !== GRAPH_BROWSER) {
        retry.hidden = false;
        retry.onclick = () => { connectGraph(); openPool(id, true); };
      }
    }
    return;
  }
  if (request !== latestGraphRequest) return;
  showPendingRange = null;
  status.textContent = "Loading the graph drawing…";
  document.querySelectorAll("#list .camp-card").forEach((b) => b.classList.toggle("active", b.dataset.id === id));
  showRangeHeader(c, "live");
  const assignment = matches[0]?.ocn ? matches[0] : null;
  renderNumbering(numbering, blk, matches);

  const cytoscape = await render;
  if (request !== latestGraphRequest) return;
  if (!cytoscape) {
    status.textContent = VIEWER_UNAVAILABLE;
    return;
  }
  status.textContent = "";
  $("#ftc-graph").hidden = false;
  nums.sort((a, b) => b.r - a.r || a.n.localeCompare(b.n));
  const displayedNums = nums.slice(0, 20);
  const displayedSet = new Set(displayedNums.map((x) => x.n));
  states = states.filter((x) => displayedSet.has(x.n));
  subj = subj.filter((x) => displayedSet.has(x.n));
  const topStates = new Set(Object.entries(states.reduce((m, x) => ((m[x.s] = (m[x.s] || 0) + x.c), m), {}))
     .sort((a, b) => b[1] - a[1]).slice(0, 6).map(([s]) => s));
  const topSubjects = new Set(Object.entries(subj.reduce((m, x) => ((m[x.s] = (m[x.s] || 0) + x.c), m), {}))
    .sort((a, b) => b[1] - a[1]).slice(0, 4).map(([s]) => s));
  const C = { Block: css("--c-block"), Number: css("--c-number"), State: css("--c-state"), Subject: css("--c-subject"),
    Carrier: css("--clear"), RelatedRange: css("--focus") };
  const nodes = new Map(), edges = [];
  const add = (i, kind, label, w) => nodes.has(i) || nodes.set(i, { data: { id: i, kind, label, color: C[kind], w } });
  add("B" + blk, "Block", rangeOf(blk), 40);
  for (const x of displayedNums) {
    add("B" + x.b, "Block", rangeOf(x.b), 40);
    add("N" + x.n, "Number", x.n.slice(-4), 8 + Math.min(26, Math.sqrt(x.r) * 2));
    edges.push({ data: { id: `e${edges.length}`, source: "N" + x.n, target: "B" + x.b, type: "IN_BLOCK" } });
  }
  for (const x of states) if (topStates.has(x.s)) { add("S" + x.s, "State", x.s, 18); edges.push({ data: { id: `e${edges.length}`, source: "N" + x.n, target: "S" + x.s, type: "CALLED_INTO" } }); }
  for (const x of subj) if (topSubjects.has(x.s)) { add("T" + x.s, "Subject", LABEL[x.s] || x.s, 18); edges.push({ data: { id: `e${edges.length}`, source: "N" + x.n, target: "T" + x.s, type: "ABOUT" } }); }
  if (assignment) {
    const holder = "C" + assignment.ocn;
    add(holder, "Carrier", assignment.holder, 32);
    edges.push({ data: { id: `e${edges.length}`, source: "B" + blk, target: holder, type: "HELD_BY" } });
    for (const x of matches.filter((p) => p.related_pool).slice(0, 6)) {
      add(x.related_pool, "RelatedRange", prefixOf(x.related_block), 24);
      edges.push({ data: { id: `e${edges.length}`, source: x.related_pool, target: holder, type: "HELD_BY" } });
    }
  }
  cy = cytoscape({ container: $("#ftc-graph"), elements: [...nodes.values(), ...edges],
    style: [{ selector: "node", style: { "background-color": "data(color)", label: "data(label)", width: "data(w)", height: "data(w)",
        "font-size": 9, "font-family": "Archivo, sans-serif", color: css("--ink"), "text-valign": "bottom", "text-margin-y": 3 } },
      { selector: "node[kind = 'Block'], node[kind = 'State'], node[kind = 'Subject']", style: { shape: "round-rectangle", "font-size": 11, "font-weight": 700 } },
      { selector: "node[kind = 'Number'], node[kind = 'State'], node[kind = 'Subject']", style: { label: "" } },
      { selector: "edge", style: { width: 1, "line-color": css("--rule"), "curve-style": "haystack" } },
      { selector: "edge[type = 'HELD_BY']", style: { width: 2, "line-color": C.Carrier } },
      { selector: "edge[type = 'IN_BLOCK']", style: { width: 1.5, "line-color": css("--muted") } }],
    layout: { name: "cose", animate: false, nodeRepulsion: 14000, idealEdgeLength: 70, padding: 24 } });
  $("#graph-detail").textContent = "Select a state or category to see its name; select a number to check it.";
  cy.on("tap", "node[kind = 'State'], node[kind = 'Subject']", (e) => {
    const item = e.target.data();
    $("#graph-detail").textContent = `${item.kind === "State" ? "Consumer state" : "Complaint category"}: ${item.label}`;
  });
  cy.on("tap", "node[kind = 'Number']", (e) => { check(e.target.id().slice(1)); $(".hero").scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth" }); });
  cy.on("tap", "node[kind = 'RelatedRange']", (e) => openPool(e.target.id(), true));
  const legend = [["Range", C.Block], ["Reported number (tap to check)", C.Number], ["Consumer state", C.State], ["Complaint category", C.Subject]];
  if (assignment) legend.push(["Prefix holder (OCN)", C.Carrier], ["Shared OCN (tap to open)", C.RelatedRange]);
  $("#legend").innerHTML = legend
    .map(([l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join("");
}

function focusRange() {
  const heading = $("#head h3");
  heading.focus({ preventScroll: true });
  heading.scrollIntoView({ block: "start" });
}

// ---- the hero: one number, and the 10,000-number range it belongs to ----
// The same small preview is fetched for everyone. The full lookup always uses one fixed URL.
const PREVIEW_BLOCKS = new Set(["771999", "866771", "365826"]);
let previewLookup, fullLookup;
const totalReports = (rows) => rows.reduce((sum, [, r]) => sum + r.reports, 0);
async function fetchLookup(file) {
  const response = await fetch(`data/${file}?v=${DATA_V}`);
  if (!response.ok) throw new Error(`Lookup request failed: ${response.status}`);
  const text = await response.text();
  const line = text.slice(0, text.indexOf("\n"));
  const header = line.match(/^# dropnet lookup v1 (\d{4}-\d{2}-\d{2}) (\d{4}-\d{2}-\d{2}) /);
  if (!header) throw new Error("Lookup data is empty or invalid");
  const ineligible = new Set(line.match(/ \| ineligible: ([\d ]+)/)?.[1].split(" ") ?? []);
  return { text, first: header[1], last: header[2], ineligible };
}

async function loadLookup(block) {
  let source = PREVIEW_BLOCKS.has(block) && await (previewLookup ??= fetchLookup("lookup-preview.txt").catch(() => null));
  if (!source) source = await (fullLookup ??= fetchLookup("lookup.txt").catch((error) => {
    fullLookup = null;
    throw error;
  }));
  // Decode only the selected prefix rather than constructing 250,000 records on the UI thread.
  const flag = source.text.match(new RegExp(`^B ${block} (\\d+) (\\d+)\\r?$`, "m"));
  const rows = Array.from(source.text.matchAll(new RegExp(`^${block}(\\d{4}) (\\d+) ([spr1])\\r?$`, "gm")),
    ([, suffix, reports, code]) => [+suffix, { reports: +reports, code, eligible: code !== "s" && !source.ineligible.has(block + suffix) }]);
  return { rows, blockInfo: flag ? { numbers: +flag[1], reports: +flag[2] } : null,
    first: source.first, last: source.last, span: `${day(source.first)} and ${day(source.last, true)}` };
}

let dateQualityPromise = null;
function loadDateQuality(first, last) {
  return dateQualityPromise ??= fetch("data/date-quality.json?v=" + DATA_V).then((r) => {
    if (!r.ok) throw new Error(`Date quality request failed: ${r.status}`);
    return r.json();
  }).then((d) => {
    if (!d.issues || d.first_day !== first || d.last_day !== last || (data && d.reports !== data.summary.reports))
      throw new Error("Date quality data does not match the graph snapshot");
    return d.issues;
  }).catch((e) => { dateQualityPromise = null; throw e; });
}

const grid = { block: null, cells: null, focus: -1, animation: 0 };
function drawGrid(rows, block, focus, animate) {
  const cv = $("#grid"), ctx = cv.getContext("2d"), N = 100, s = cv.width / N;
  const animation = ++grid.animation;
  grid.block = block; grid.focus = focus;
  grid.cells = new Map(rows.map(([i, r]) => [i, r]));
  const col = { rep: css("--signal"), spoof: css("--clear"), dim: css("--dim"), paper: css("--paper"), ink: css("--ink") };
  const paintBase = () => {
    ctx.fillStyle = col.dim; ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.fillStyle = col.paper;
    for (let i = 1; i <= N; i++) {
      ctx.fillRect(i * s - 1, 0, 1, cv.height);
      ctx.fillRect(0, i * s - 1, cv.width, 1);
    }
  };
  const paint = (upto) => {
    for (let k = 0; k < upto; k++) {
      const [i, r] = rows[k];
      ctx.fillStyle = r.code === "s" ? col.spoof : col.rep;
      ctx.fillRect((i % N) * s, Math.floor(i / N) * s, s - 1, s - 1);
    }
  };
  const ring = () => {
    if (focus < 0) return;
    ctx.strokeStyle = col.ink; ctx.lineWidth = 2;
    ctx.strokeRect((focus % N) * s - 3, Math.floor(focus / N) * s - 3, s + 5, s + 5);
  };
  paintBase();
  if (!animate || reducedMotion || !rows.length) { paint(rows.length); ring(); return; }
  // the one moment of motion on the page: the reported numbers of this range light up
  rows.sort(() => Math.random() - 0.5);
  const t0 = performance.now(), dur = 650;
  (function step(t) {
    if (animation !== grid.animation) return;
    const k = Math.min(rows.length, Math.ceil(rows.length * Math.min(1, (t - t0) / dur)));
    paintBase(); paint(k);
    if (k < rows.length) requestAnimationFrame(step); else ring();
  })(t0);
}

function caption(L, block) {
  const { rows, blockInfo: b } = L;
  const reported = rows.length, spoof = rows.filter(([, r]) => r.code === "s").length;
  $("#grid-cap").innerHTML = reported
    ? `<b>${esc(rangeOf(block))}</b>: ${reported === 1 ? "1 of its 10,000 numbers was" : `${fmt(reported)} of its 10,000 numbers were`}
       reported. ${rangeReports(totalReports(rows), b?.reports)}.
       ${b ? "This range meets the complaint concentration threshold." : spoof === reported ? "Each reported number has an area-code match; this is not proof of spoofing." : "Too few numbers meet the threshold for a concentration."}`
    : `<b>${esc(rangeOf(block))}</b>: none of its 10,000 numbers were reported.`;
}

const VERDICT = {
  s: ["likely_spoofed", "Area-code match in reports", "The caller and consumer area codes match in each report. This may indicate spoofing, but it does not prove it or identify the caller."],
  p: ["pool", "In a range with concentrated complaints", "Several numbers in this range appear in complaints. This does not establish who made the calls or a common operator."],
  r: ["pool", "Reported again and again", "This number appears in three or more reports in the loaded window."],
  "1": ["", "Reported once", "One report is weak evidence on its own."],
};
let latestLookup = 0;
const resultFragment = (number) => `#n=${number}`;
const sharedNumber = () => /^#n=([2-9]\d{9})$/.exec(location.hash)?.[1];

function reviewSummary(range, lookup, hit, context) {
  const { rows, blockInfo, first, last } = lookup;
  const { assignment, peer } = context;
  const dates = data?.rangeFlags[range];
  const lines = [
    `Dropnet manual review · ${rangeOf(range)}`,
    `FTC complaint filings: ${first} to ${last}.`,
    blockInfo ? "Review lead: the range met the complaint concentration threshold."
      : "Below this range rule's threshold in this snapshot; this is not a finding that the number is safe.",
    `Range evidence: ${fmt(rows.length)} distinct reported numbers and ${fmt(totalReports(rows))} complaints. The checked number appears in ${fmt(hit?.reports)} complaints.`,
    "Range-wide action could affect up to 10,000 numbers. FTC complaint data have no independent legitimate-call labels, so false-positive impact cannot be estimated. Do not automatically block a range from this lead.",
  ];
  if (blockInfo) lines.push(`${fmt(blockInfo.numbers)} distinct numbers and ${fmt(blockInfo.reports)} complaints counted toward flagging.`);
  if (dates) lines.push(flagDateText(dates));
  if (assignment?.holder) lines.push(`Prefix holder: ${assignment.holder} (OCN ${assignment.ocn}), in the November 27, 2026 NANPA snapshot.`);
  if (assignment?.assignee) lines.push(`1,000-number block assignee: ${assignment.assignee} (OCN ${assignment.assignee_ocn}), in the November 27, 2026 NANPA snapshot.`);
  if (assignment?.holder || assignment?.assignee) lines.push(
    "Assignments on complaint dates are unverified. Porting and caller-ID spoofing mean neither company is necessarily the caller.",
  );
  if (peer) lines.push(
    `Follow-up lead: review ${prefixOf(peer.related_block)}. The live Cypher traversal found a flagged range sharing prefix-holder OCN ${assignment.ocn}.`,
    `Replay this shared-holder connection in Relate: ${replayUrl(range, peer.related_block, assignment.ocn)}`,
  );
  if (blockInfo && !peer) lines.push("No related range was verified in this browser result.");
  lines.push(
    $("#lookup-caution").content.textContent.trim(),
    "Complaint data and methodology: https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md",
  );
  if (assignment?.holder || assignment?.assignee) lines.push(
    "Numbering sources: https://github.com/ikooq/dropnet/blob/main/docs/EVIDENCE.md#numbering-data-and-queries",
  );
  return lines.join("\n");
}

function renderReviewDecision(output, range, lookup, hit, context) {
  const { rows, blockInfo } = lookup;
  const qualifying = blockInfo?.numbers ?? rows.filter(([, report]) => report.eligible).length;
  const threshold = `${fmt(qualifying)} distinct numbers had complaints where the caller and consumer area codes differ. The threshold is ${MIN_FLAG_NUMBERS}.`;
  output.querySelector("#lookup-dates").insertAdjacentHTML("beforebegin", `<section id="review-decision" class="review-decision" aria-labelledby="review-title">
    <h2 id="review-title">${blockInfo ? "Why this range is worth a manual review" : "Below this range rule's threshold"}</h2>
    ${blockInfo ? `<ul data-review-facts>
      <li>${threshold}</li>
      <li>${fmt(blockInfo.reports)} of ${fmt(totalReports(rows))} reports were used for flagging.</li>
      <li data-review-context>FTC complaints for the checked number: ${fmt(hit?.reports)}.</li>
      <li data-review-categories hidden></li>
    </ul>` : `<p>${threshold} This range is ${MIN_FLAG_NUMBERS - qualifying} short. This threshold does not show that a number is safe.</p>`}
    <p class="caution">A range-wide action could affect up to 10,000 numbers. Do not act on a whole range automatically from this lead.</p>
    <h3>Next steps</h3>
    <div class="review-actions">
      ${blockInfo ? '<a data-review-full href="https://github.com/ikooq/dropnet#run-locally">Inspect this range in the full app</a>' : ""}
      <a href="https://reportfraud.ftc.gov/" target="_blank" rel="noopener">Report the call to the FTC</a>
      <button type="button" data-copy-review>Copy review summary</button>
      <a data-review-replay hidden>Open range-only replay</a>
    </div>
    <p data-copy-status class="quiet" role="status"></p>
    <div class="review-summary" hidden>
      <label for="review-summary-text">Review summary</label>
      <textarea id="review-summary-text" readonly></textarea>
    </div>
  </section>`);
  const review = $("#review-decision");
  review.append($("#lookup-caution").content.cloneNode(true));
  review.querySelector("[data-copy-review]").addEventListener("click", async () => {
    const text = reviewSummary(range, lookup, hit, context);
    const status = review.querySelector("[data-copy-status]");
    try {
      await navigator.clipboard.writeText(text);
      status.textContent = "Review summary copied.";
    } catch {
      if (!review.isConnected) return;
      const field = review.querySelector("textarea");
      field.value = text;
      field.parentElement.hidden = false;
      field.focus();
      field.select();
      status.textContent = "Review summary selected. Copy it using your browser.";
    }
  });
}

function addReviewContext(range, assignment, peer) {
  const review = $("#review-decision");
  reviewHolder(assignment.ocn, data.flaggedTotalsByOcn);
  const categories = (assignment.subjects || []).map((code) => LABEL[code]).filter(Boolean);
  if (categories.length) {
    const fact = review.querySelector("[data-review-categories]");
    fact.textContent = `Leading complaint categories (${fmt(categories.length)}): ${categories.join(", ")}.`;
    fact.hidden = false;
  }
  const actions = review.querySelector(".review-actions");
  const open = document.createElement("button");
  open.type = "button";
  open.className = "go small";
  open.textContent = `Open range ${prefixOf(range)} in graph`;
  open.addEventListener("click", () => openFromLookup(assignment.pool, assignment.pool, open));
  actions.querySelector("[data-review-full]").replaceWith(open);
  if (peer) {
    const other = document.createElement("button");
    other.type = "button";
    other.textContent = "Look at the holder’s other ranges";
    other.addEventListener("click", () => peer.focus());
    open.after(other);
  }
}

function renderDateQuality(target, issue) {
  if (!issue) {
    target.innerHTML = '<p class="quiet">No date inconsistencies or missing dates were found for this number in the loaded snapshot.</p>';
    return;
  }
  let html = "";
  if (issue.call_after_filing) {
    html += `<div class="caution">Date warning: ${fmt(issue.call_after_filing)} complaint(s) have a reported call date later than filing. Source values are unchanged; cause unknown.<ul>${issue.examples.map((x) => `<li>Report ${esc(x.report_id)}: filed ${esc(x.filing_date)}, reported call ${esc(x.reported_call_date)}</li>`).join("")}</ul>Showing up to five examples.</div>`;
  }
  if (issue.missing || issue.invalid) html += `<div class="caution">Date check unavailable for ${fmt(issue.missing)} missing and ${fmt(issue.invalid)} invalid date pair(s).</div>`;
  target.innerHTML = html;
}

function enrichLookup(n, L, hit, review) {
  const range = n.slice(0, 6), subblock = n.slice(0, 7);
  const dates = $("#lookup-dates"), prereg = $("#lookup-prereg"), numbering = $("#lookup-numbering");
  if (hit) loadDateQuality(L.first, L.last).then((issues) => {
    if (dates.isConnected) renderDateQuality(dates, issues[n]);
  }).catch(() => {
    if (dates.isConnected) dates.innerHTML = '<div class="caution">Date-quality check is unavailable. Do not assume the reported dates are consistent.</div>';
  });
  loadPredRanges().then((frozen) => {
    if (prereg.isConnected && frozen.has(range)) prereg.innerHTML = '<p class="quiet">This range is on the list Dropnet froze on Nov 23 for its <a href="#prereg">pre-registered test</a>.</p>';
  }).catch(() => { /* The frozen list is optional here. */ });
  if (L.blockInfo) renderLookupNumbering(numbering, range, subblock, review);
  if (!hit && L.blockInfo) {
    const context = $("#lookup-flagging-context");
    const showContext = () => {
      if (context.isConnected && data?.eval) context.textContent = ` In our test, ${fmt(data.eval.dropnet.new_numbers_caught)} later complaints involved numbers absent from the training reports.`;
    };
    if (data) showContext();
    else graphReady.then(showContext, showContext);
  }
}

async function check(raw, example = false, focusResult = false) {
  const request = ++latestLookup;
  const n = String(raw).replace(/\D/g, "").replace(/^1(?=\d{10}$)/, "");
  const status = $("#num-status"), output = $("#num-out");
  if (!example) {
    lookupTrip = null;
    updateReturnControls();
    $("#return-queue").hidden = true;
  }
  if (!/^[2-9]\d{9}$/.test(n)) {
    status.textContent = "Enter a 10-digit US or Canadian number, like 866-771-6581.";
    output.textContent = status.textContent;
    return;
  }
  if (!example) {
    $("#num-in").value = dash(n);
    history.replaceState(null, "", resultFragment(n));
    if (!$("#replay-review").hidden) renderReplay(false);
    status.textContent = "Loading the complaint lookup…";
    output.textContent = status.textContent;
  }
  const range = n.slice(0, 6);
  let L;
  try { L = await loadLookup(range); } catch {
    if (request === latestLookup && !example) {
      status.textContent = "The list of reported numbers didn't load. Check your connection and try again.";
      output.textContent = status.textContent;
    }
    return;
  }
  if (request !== latestLookup) return;
  const focus = +n.slice(6), { rows, blockInfo: block } = L;
  const hit = rows.find(([suffix]) => suffix === focus)?.[1];
  drawGrid(rows, range, example ? -1 : focus, !example);
  caption(L, range);
  $("#range-preview").hidden = true;
  $("#range-grid").hidden = false;
  if (example) return;
  let cls = "", title, explanation;
  if (hit) {
    const verdict = VERDICT[hit.code] || VERDICT["1"];
    [cls, title] = verdict;
    explanation = `Reported ${fmt(hit.reports)} time${hit.reports > 1 ? "s" : ""} to the FTC between ${esc(L.span)}. ${verdict[2]}`;
  } else if (block) {
    cls = "pool";
    title = "Not reported in this window, but its range has concentrated complaints";
    explanation = `${fmt(block.numbers)} numbers from ${esc(rangeOf(range))} met the flagging criteria.<span id="lookup-flagging-context"></span>`;
  } else {
    title = "No reports for this number in the loaded window";
    explanation = `Between ${esc(L.span)}. ${rows.length ? `${fmt(rows.length)} other number${rows.length === 1 ? "" : "s"} in this range ${rows.length === 1 ? "was" : "were"} reported, but the range does not meet the flagging threshold. ` : "No numbers in this range were reported in the loaded window. "}That doesn't prove the call was safe.`;
  }
  output.innerHTML = `<p class="verdict ${cls}" tabindex="-1">${title}</p><p>${explanation}</p>
    ${rows.length ? `<p><b>${prefixOf(range)} range</b>: ${rangeReports(totalReports(rows), block?.reports)}.</p>` : ""}
    ${block && !/^(800|833|844|855|866|877|888)/.test(range) ? `<p id="lookup-flag-date" data-block="${range}" hidden></p>` : ""}
    <div id="lookup-numbering">${block ? `<div data-lookup-assignment></div>
      <p class="quiet" role="status" tabindex="-1">Loading the graph…</p>
      <button type="button" data-graph-retry hidden>Retry graph</button>` : ""}</div>
    <div id="lookup-dates">${hit ? '<p class="quiet">Checking reported dates…</p>' : ""}</div>
    <div id="lookup-prereg"></div>
    <p class="links"><a href="${resultFragment(n)}">Link to this result</a></p>`;
  const review = {};
  renderReviewDecision(output, range, L, hit, review);
  renderLookupFlagDate();
  status.textContent = `${dash(n)}. ${title}.${hit ? ` ${fmt(hit.reports)} FTC report${hit.reports === 1 ? "" : "s"}.` : ""}`;
  enrichLookup(n, L, hit, review);
  if (focusResult) output.querySelector(".verdict").focus();
}
$("#num-form").addEventListener("submit", (e) => { e.preventDefault(); check($("#num-in").value); });
$("#try-example").addEventListener("click", () => check("7719990716", false, true));
addEventListener("hashchange", () => {
  renderReplay();
  if (openSharedRange()) return;
  const shared = sharedNumber();
  if (shared) check(shared);
});

// hover and click on the range: every cell is a phone number
const tip = $("#grid-tip");
$("#grid").addEventListener("mousemove", (e) => {
  if (!grid.block) return;
  const r = e.target.getBoundingClientRect(), x = Math.floor(((e.clientX - r.left) / r.width) * 100), y = Math.floor(((e.clientY - r.top) / r.height) * 100);
  const i = y * 100 + x, rec = grid.cells.get(i), num = `${grid.block.slice(0, 3)}-${grid.block.slice(3)}-${String(i).padStart(4, "0")}`;
  tip.hidden = false;
  tip.style.left = `${e.clientX - r.left}px`; tip.style.top = `${e.clientY - r.top}px`;
  tip.textContent = rec ? `${num}: ${fmt(rec.reports)} report${rec.reports > 1 ? "s" : ""}${rec.code === "s" ? ", area-code match" : ""}` : `${num}: not reported`;
});
$("#grid").addEventListener("mouseleave", () => { tip.hidden = true; });
$("#grid").addEventListener("click", (e) => {
  if (!grid.block) return;
  const r = e.target.getBoundingClientRect(), x = Math.floor(((e.clientX - r.left) / r.width) * 100), y = Math.floor(((e.clientY - r.top) / r.height) * 100);
  check(grid.block + String(y * 100 + x).padStart(4, "0"));
});

const QUERIES = [
  ["Biggest ranges", "MATCH (c:Pool)-[:USES_BLOCK]->(b:Block)\nRETURN b.npa_nxx AS block, c.numbers AS numbers, c.reports AS reports\nORDER BY reports DESC LIMIT 10"],
  ["Ranges reaching the most states", "MATCH (c:Pool)-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(:Number)-[:CALLED_INTO]->(s:State)\nRETURN c.id AS pool, count(DISTINCT s) AS states ORDER BY states DESC LIMIT 10"],
  ["Scam types in these ranges", "MATCH (:Number)-[r:ABOUT]->(s:Subject)\nRETURN s.code AS scam_type, sum(r.reports) AS reports ORDER BY reports DESC"],
  ["Toll-free or local", "MATCH (c:Pool)\nRETURN c.toll_free AS toll_free, count(c) AS pools, sum(c.reports) AS reports"],
];
$("#q-samples").innerHTML = QUERIES.map(([l], i) => `<button data-i="${i}">${esc(l)}</button>`).join("");
$("#q-samples").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
  $("#q-text").value = QUERIES[b.dataset.i][1];
  queryParams = undefined;
  run();
}));
$("#q-text").value = QUERIES[0][1];
let latestQuery = 0, queryParams;
async function run() {
  const request = ++latestQuery, t0 = performance.now();
  const params = $("#q-params"), status = $("#q-meta");
  params.hidden = !queryParams;
  params.textContent = queryParams ? `Parameters: ${JSON.stringify(queryParams)}` : "";
  status.textContent = "Running query…";
  try {
    if (/\b(CREATE|MERGE|DELETE|SET|REMOVE|DROP)\b/i.test($("#q-text").value)) throw new Error("This console only reads. Remove CREATE, MERGE, SET, DELETE, REMOVE or DROP and run it again.");
    const rows = await q($("#q-text").value, queryParams);
    if (request !== latestQuery) return;
    const cols = rows.length ? Object.keys(rows[0]) : [];
    status.textContent = `${rows.length} ${rows.length === 1 ? "row" : "rows"} in ${(performance.now() - t0).toFixed(1)} ms`;
    $("#q-out").innerHTML = rows.length ? `<table class="grid"><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>`
      + rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(typeof r[c] === "object" ? JSON.stringify(r[c]) : r[c])}</td>`).join("")}</tr>`).join("")
      + "</tbody></table>" : `<p class="quiet">The query returned no rows.</p>`;
  } catch (e) {
    if (request !== latestQuery) return;
    status.textContent = "Query failed. See the error below.";
    $("#q-out").innerHTML = `<div class="err">${esc(e.message)}</div>`;
  }
}
$("#q-go").addEventListener("click", run);

async function renderCarriers() {
  const status = $("#carrier-status");
  try {
    const response = await fetch("data/carriers.json?v=" + DATA_V);
    if (!response.ok) throw new Error(response.status);
    const { carriers, caution } = await response.json();
    $("#carrier-caution").textContent = caution;
    $("#carrier-caution").hidden = false;
    if (!carriers.length) {
      status.textContent = "No carrier assignments are available in this snapshot.";
      return;
    }
    const rate = new Intl.NumberFormat("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    const totals = ["flagged", "ranges_held", "reports", "numbers", "ocns", "states"];
    $("#carrier-ranking tbody").innerHTML = carriers.map((c) => `<tr>
      <th scope="row">${esc(c.carrier)}</th>
      <td class="num carrier-rate">${c.flagged_per_100_ranges == null ? "—" : rate.format(c.flagged_per_100_ranges)}</td>
      ${totals.map((key) => `<td class="num">${fmt(c[key])}</td>`).join("")}
    </tr>`).join("");
    $("#carrier-ranking").hidden = false;
    status.hidden = true;
  } catch {
    status.textContent = "Carrier assignments could not be loaded.";
  }
}

function connectGraph() {
  graphFailed = false;
  $("#engine").textContent = "Loading the graph…";
  $("#graph-status").textContent = "";
  graphReady = Promise.resolve().then(startGraph);
  graphReady.then(({ nodes, rels, ms }) => {
    $("#engine").textContent = `Relate running in your browser: ${fmt(nodes)} nodes and ${fmt(rels)} relationships, built in ${fmt(ms)} ms`;
    const showError = () => { $("#graph-status").textContent = GRAPH_UNAVAILABLE; };
    whenNear($("#whatif"), () => renderNetworkAndWhatIf().catch(showError));
    whenNear($(".pools"), () => renderList().catch(showError));
    whenNear($(".console"), () => { if (!latestQuery) run(); });
  }).catch((error) => {
    showGraphFailure(error.message === GRAPH_BROWSER ? GRAPH_BROWSER : GRAPH_UNAVAILABLE);
  });
}

function boot() {
  const url = new URL(location.href);
  const legacyNumber = url.searchParams.get("n");
  if (url.searchParams.has("n")) {
    url.searchParams.delete("n");
    history.replaceState(null, "", url);
  }
  connectGraph();
  if (openSharedRange()) {
    graphReady.catch(() => {}).then(() => { renderCarriers(); renderPrereg(); });
    return;
  }
  loadNumberingPreview();
  renderCarriers();
  renderPrereg();
  if (location.hash.startsWith("#review=")) {
    renderReplay();
    return;
  }
  const shared = sharedNumber() || legacyNumber;
  if (shared) check(shared);
  else if (!["#early", "#prereg"].includes(location.hash)) previewLookup ??= fetchLookup("lookup-preview.txt").catch(() => null);
}

boot();
