"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

async function api(path, opts) {
  const r = await fetch(path, opts);
  const body = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(body?.detail || body || r.statusText);
  return body;
}
const post = (path, data) => api(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(data) });

/* ---------------------------------------------------------------- tabs */
const tabs = [...document.querySelectorAll(".tabs [role='tab']")];
function showTab(name) {
  for (const tab of tabs) {
    const selected = tab.dataset.tab === name;
    tab.classList.toggle("active", selected);
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    const panel = document.getElementById(tab.getAttribute("aria-controls"));
    panel.classList.toggle("active", selected);
    panel.hidden = !selected;
  }
  if (name === "real" && ftcCy) setTimeout(() => ftcCy.resize() && ftcCy.fit(undefined, 24), 0);
  history.replaceState(null, "", `#${name}`);
}
tabs.forEach((tab) => tab.addEventListener("click", () => showTab(tab.dataset.tab)));
$(".tabs").addEventListener("keydown", (event) => {
  const current = tabs.indexOf(event.target);
  const next = { ArrowRight: (current + 1) % tabs.length, ArrowLeft: (current + tabs.length - 1) % tabs.length,
    Home: 0, End: tabs.length - 1 }[event.key];
  if (current < 0 || next === undefined) return;
  event.preventDefault();
  showTab(tabs[next].dataset.tab);
  tabs[next].focus();
});
$(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  showTab("real");
  $("#num-in").focus();
});

/* ---------------------------------------------------------------- query */
const QUERIES = [
  ["Largest complaint ranges", `MATCH (p:FtcCampaign {kind: 'pool'})-[:USES_BLOCK]->(b:Block)
RETURN b.npa_nxx AS range, p.reports AS reports, p.numbers AS distinct_numbers
ORDER BY reports DESC, range LIMIT 15`],
  ["Operators by flagged ranges", `MATCH (:FtcCampaign {kind: 'pool'})-[:USES_BLOCK]->(b:Block)-[:HELD_BY]->(c:Carrier)
RETURN c.ocn AS ocn, c.name AS holder, count(DISTINCT b) AS flagged_ranges
ORDER BY flagged_ranges DESC, ocn LIMIT 15`],
  ["Ranges sharing the 217-834 holder", `MATCH (:Block {npa_nxx: '217834'})-[:HELD_BY]->(c:Carrier)<-[:HELD_BY]-(b:Block)
MATCH (b)<-[:USES_BLOCK]-(p:FtcCampaign {kind: 'pool'})
WHERE b.npa_nxx <> '217834'
OPTIONAL MATCH (b)-[:IN_RATE_CENTER]->(rc:RateCenter)
RETURN b.npa_nxx AS related_range, c.ocn AS ocn, c.name AS holder, rc.name AS rate_center, p.reports AS reports
ORDER BY reports DESC, related_range LIMIT 15`],
  ["Assignments within a range", `MATCH (b:Block {npa_nxx: '201201'})<-[:PART_OF]-(s:SubBlock)-[:ASSIGNED_TO]->(c:Carrier)
RETURN s.id AS thousands_block, c.ocn AS ocn, c.name AS assignee ORDER BY thousands_block`],
];
$("#q-samples").innerHTML = QUERIES.map(([l], i) => `<button data-i="${i}">${esc(l)}</button>`).join("");
$("#q-samples").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { $("#q-text").value = QUERIES[b.dataset.i][1]; runQuery(); }));
$("#q-text").value = QUERIES[0][1];
async function runQuery() {
  const t0 = performance.now();
  try {
    const r = await post("api/ftc/cypher", { statement: $("#q-text").value });
    $("#q-meta").textContent = `${r.rows.length} rows · ${Math.round(performance.now() - t0)} ms round-trip${r.truncated ? " · truncated" : ""}`;
    $("#q-out").innerHTML = r.rows.length ? `<table class="grid"><thead><tr>${r.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>` +
      r.rows.map((row) => `<tr>${r.columns.map((c) => `<td class="mono">${esc(typeof row[c] === "object" ? JSON.stringify(row[c]) : row[c])}</td>`).join("")}</tr>`).join("") +
      "</tbody></table>" : `<p class="muted">No rows.</p>`;
  } catch (e) { $("#q-meta").textContent = ""; $("#q-out").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
}
$("#q-go").addEventListener("click", runQuery);

/* ------------------------------------------------------- real FTC data */
let ftcCy = null, ftcCampaigns = [], ftcSplit = null;
const pct = (x) => `${(100 * x).toFixed(1)}%`;
const fmtNum = (n) => String(n).replace(/(\d{3})(\d{3})(\d{4})/, "$1-$2-$3");
function hbar(label, value, max, ours) {
  return `<div class="hbar ${ours ? "ours" : ""}"><span>${label}</span><div class="track"><div class="fill"
    style="width:${Math.max(1, (100 * value) / max)}%"></div></div><span class="v">${pct(value)}</span></div>`;
}

const carrierCount = new Intl.NumberFormat("en-US");
const carrierRate = new Intl.NumberFormat("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const carrierTotals = ["flagged", "ranges_held", "reports", "numbers", "ocns", "states"];

function showCarrierCaution(caution) {
  const note = $("#carrier-caution");
  note.textContent = caution;
  note.hidden = false;
}

async function loadCarriers() {
  const status = $("#carrier-status");
  try {
    const { carriers, caution } = await api("api/ftc/carriers?limit=15");
    showCarrierCaution(caution);
    if (!carriers.length) {
      status.textContent = "No carrier assignments are available in this snapshot.";
      return;
    }
    $("#carrier-ranking tbody").innerHTML = carriers.map((c) => `<tr class="clickable">
      <th scope="row"><button type="button" data-carrier="${esc(c.carrier)}" aria-controls="carrier-detail">${esc(c.carrier)}</button></th>
      <td class="num carrier-rate">${c.flagged_per_100_ranges == null ? "—" : carrierRate.format(c.flagged_per_100_ranges)}</td>
      ${carrierTotals.map((key) => `<td class="num">${carrierCount.format(c[key])}</td>`).join("")}
    </tr>`).join("");
    $("#carrier-ranking").hidden = false;
    status.hidden = true;
  } catch {
    status.textContent = "Carrier assignments could not be loaded.";
  }
}

let carrierRequest = 0;
$("#carrier-ranking tbody").addEventListener("click", async (event) => {
  const button = event.target.closest("tr")?.querySelector("button[data-carrier]");
  if (!button) return;
  const request = ++carrierRequest;
  const output = $("#carrier-detail");
  const name = button.dataset.carrier;
  $("#carrier-ranking [aria-current]")?.removeAttribute("aria-current");
  button.setAttribute("aria-current", "true");
  output.textContent = `Loading ${name}…`;
  try {
    const { carrier, ranges, subjects, caution } = await api(`api/ftc/carriers/${encodeURIComponent(name)}`);
    if (request !== carrierRequest) return;
    showCarrierCaution(caution);
    const subjectList = subjects.length
      ? `<ul>${subjects.map((s) => `<li>${esc(s.subject)} · ${carrierCount.format(s.reports)} reports</li>`).join("")}</ul>`
      : '<p class="muted">No complaint subjects in the listed ranges.</p>';
    const rangeList = ranges.length
      ? `<div class="carrier-scroll" role="region" aria-label="Flagged carrier ranges" tabindex="0">
        <table class="grid carrier-ranges"><thead><tr>
          <th scope="col">Range</th><th scope="col">Rate center</th><th scope="col">State</th>
          <th scope="col" class="num">Reports</th><th scope="col" class="num">Reported numbers</th><th scope="col">OCN</th>
        </tr></thead><tbody>${ranges.map((r) => `<tr>
          <th scope="row">${esc(r.block.slice(0, 3))}-${esc(r.block.slice(3))}</th>
          <td>${esc(r.rate_center || "—")}</td><td>${esc(r.state || "—")}</td>
          <td class="num">${carrierCount.format(r.reports)}</td><td class="num">${carrierCount.format(r.numbers)}</td>
          <td>${esc(r.ocn)}</td>
        </tr>`).join("")}</tbody></table></div>`
      : '<p class="muted">No flagged ranges for this holder.</p>';
    output.innerHTML = `<h3>${esc(carrier)}</h3><h4>Top complaint subjects in these ranges</h4>${subjectList}
      <h4>Flagged ranges</h4>${rangeList}`;
  } catch {
    if (request !== carrierRequest) return;
    output.textContent = `The flagged ranges for ${name} could not be loaded.`;
  }
  output.focus();
});

async function loadReal() {
  let s;
  try { s = await api("api/ftc/summary"); } catch (e) {
    $("#real-lede").textContent = e.message; return false;
  }
  const stats = [["FTC reports", s.reports], ["reported numbers", s.numbers], ["flagged ranges", s.campaigns.pool || 0]];
  $("#stats").innerHTML = stats.map(([label, count]) => `<div class="stat"><b>${count.toLocaleString()}</b><span>${label}</span></div>`).join("");
  $("#real-lede").innerHTML = `<b>${s.reports.toLocaleString()}</b> real complaints about unwanted calls, filed with the US
    Federal Trade Commission between ${esc(s.first_day)} and ${esc(s.last_day)}, live in one Relate file. Most reported numbers appeared only once; ranges offer another way to explore patterns.`;
  $("#real-kpis").innerHTML = [[s.reports.toLocaleString(), "reports"], [s.numbers.toLocaleString(), "reported numbers"],
    [pct(s.single_report_numbers_share), "numbers reported only once"], [pct(s.neighbor_share), "area codes match"],
    [(s.campaigns.pool || 0).toLocaleString(), "flagged ranges found"]].map(([v, l]) => `<div class="kpi"><b>${v}</b><span>${l}</span></div>`).join("");
  const ev = s.eval;
  if (ev) {
    ftcSplit = ev.split_day;
    const max = Math.max(ev.dropnet.coverage, ev.blocklist_all_seen.coverage);
    $("#eval-caption").innerHTML = `Rules learned from reports before ${esc(ev.split_day)} (${ev.train_reports.toLocaleString()}),
      scored on the ${ev.test_reports.toLocaleString()} reports that came after. Share of later-filed reports matching each rule set (not necessarily calls after the split):`;
    $("#eval-bars").innerHTML = hbar(`Every previously reported number (${ev.blocklist_all_seen.rules.toLocaleString()} rules)`, ev.blocklist_all_seen.coverage, max)
      + hbar(`Numbers with ≥2 reports (${ev.baseline.rules.toLocaleString()})`, ev.baseline.coverage, max)
      + (ev.dropnet_geographic ? hbar(`<b>Dropnet</b>, flagged geographic ranges only (+${ev.dropnet_geographic.block_rules.toLocaleString()})`, ev.dropnet_geographic.coverage, max, true) : "")
      + (ev.naive_geographic ? hbar(`Simple count ranking: same range budget`, ev.naive_geographic.coverage, max) : "")
      + hbar(`<b>Dropnet</b>, all flagged ranges incl. toll-free (+${ev.dropnet.block_rules.toLocaleString()})`, ev.dropnet.coverage, max, true)
      + `<p class="muted">${ev.dropnet.new_numbers_caught.toLocaleString()} matching reports involved numbers absent from training. A
        range-wide action could affect up to 10,000 possible numbers (${(ev.dropnet.numbers_blocked / 1e6).toFixed(1)} M across these rules vs
        ${ev.baseline.numbers_blocked.toLocaleString()} for repeat numbers). FTC complaints lack independent labels for legitimate calls, so false-positive impact is unknown.</p>`;
    if (ev.naive_geographic) {
      $("#eval-bars").innerHTML += `<p class="muted">At the same geographic prefix budget, the simple count ranking matched
        <b>${pct(ev.naive_geographic.coverage)}</b> of later complaints versus <b>${pct(ev.dropnet_geographic.coverage)}</b> for Dropnet.
        The simple ranking covered more complaints in this hold-out; the graph adds context for manual review, not a measured coverage advantage.
        Neither method measures fraud or prevented calls.</p>`;
    }
  }
  const prof = s.profile.filter((p) => p.reports > 1000).sort((a, b) => b.neighbor_share - a.neighbor_share);
  $("#spoof-bars").innerHTML = prof.map((p) => hbar(esc(p.label), p.neighbor_share, 1)).join("");
  const nets = await api("api/ftc/networks");
  if (nets.length) {
    const n = nets[0];
    $("#net-panel").style.display = "";
    $("#net-panel").innerHTML = `<h2>${n.pools} ranges with related complaint patterns</h2>
      <p class="muted">Reports share consumer area codes, filing days and categories at least 10 times per pair. This does not prove a common operator. The graph connects the flagged ranges through their numbers, reports and consumer area codes.</p>
      <p><b>${n.reports.toLocaleString()}</b> reports · <b>${(n.numbers || 0).toLocaleString()}</b> reported numbers</p>
      <div class="whatif-pick">${n.members.map((m) => `<label data-id="${esc(m.id)}" style="cursor:pointer">${esc(m.id.replace("POOL-", ""))} · ${m.reports.toLocaleString()}</label>`).join("")}</div>`;
    $("#net-panel").querySelectorAll("label[data-id]").forEach((l) => l.addEventListener("click", () => openFtc(l.dataset.id)));
  }
  ftcCampaigns = await api("api/ftc/campaigns?limit=40&kind=pool");
  $("#ftc-list").innerHTML = ftcCampaigns.map((c) => `<button class="camp-card" data-id="${esc(c.id)}">
    <div class="id">${esc(fmtRange(c.id.replace("POOL-", "")))}-xxxx</div>
    <div class="meta">${c.numbers} numbers · ${c.reports.toLocaleString()} reports · ${c.states} states</div>
    <div class="meta">${esc((c.subjects || []).join(", "))}${c.toll_free ? " · toll-free" : ""}</div></button>`).join("");
  $("#ftc-list").querySelectorAll(".camp-card").forEach((b) => b.addEventListener("click", () => openFtc(b.dataset.id)));
  const initial = ftcCampaigns.find((c) => !c.toll_free) || ftcCampaigns[0];
  if (initial && !latestGraphRequest) await openFtc(initial.id);
  return true;
}
let latestGraphRequest = 0, lookupTrip;
const fmtRange = (block) => `${block.slice(0, 3)}-${block.slice(3)}`;

async function showFlagDate(target, campaign) {
  try {
    const { rows } = await post("api/ftc/cypher", { params: { campaign }, statement: `
      MATCH (p:FtcCampaign {id: $campaign})-[:USES_BLOCK]->(:Block)<-[:IN_BLOCK]-(n:Number)<-[:FROM_NUMBER]-(r:Report)
      WHERE p.kind = 'pool' AND p.toll_free = false
      WITH n, min(r.day) AS first_seen, min(CASE WHEN r.neighbor THEN null ELSE r.day END) AS first_eligible
      RETURN collect(first_seen) AS first_seen, collect(first_eligible) AS first_eligible
    ` });
    const [dates] = rows;
    const flag = dates?.first_eligible.filter(Boolean).sort()[4];
    if (!flag || !target.isConnected) return;
    const after = dates.first_seen.filter((day) => day > flag).length;
    const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
    target.textContent = `Flagged on ${day.format(new Date(flag))}; ${carrierCount.format(after)} of ${carrierCount.format(dates.first_seen.length)} numbers were first reported after that day.`;
    target.hidden = false;
  } catch {
    if (!target.isConnected) return;
    target.textContent = "The flag date could not be loaded.";
    target.hidden = false;
  }
}

function updateReturnControls(id) {
  $("#ftc-navigation").hidden = !lookupTrip;
  const back = $("#return-range");
  back.hidden = !lookupTrip || lookupTrip.range === id;
  back.dataset.rangeCampaign = lookupTrip?.range || "";
}

$("#return-lookup").addEventListener("click", () => {
  const target = lookupTrip?.trigger.isConnected ? lookupTrip.trigger : $("#num-in");
  target.focus();
});

async function openFtc(id) {
  const request = ++latestGraphRequest;
  const g = await api(`api/ftc/campaigns/${id}/graph`);
  if (request !== latestGraphRequest) return false;
  updateReturnControls(id);
  document.querySelectorAll("#ftc-list .camp-card").forEach((b) => b.classList.toggle("active", b.dataset.id === id));
  const k = g.campaign, blk = id.replace("POOL-", "");
  $("#ftc-head").innerHTML = `<h2 tabindex="-1">${esc(fmtRange(blk))}-xxxx</h2>
    <span class="badge">${k.numbers} numbers</span><span class="badge">${k.reports.toLocaleString()} reports</span>
    <span class="badge">${k.states} states</span><span class="badge">${esc(k.first_day || "")} → ${esc(k.last_day || "")}</span>
    <span class="spacer"></span><a class="case-download" href="api/ftc/campaigns/${esc(id)}/export">Download case (.rl)</a>
    <p id="ftc-flag-date" class="muted" hidden></p>`;
  if (!k.toll_free) showFlagDate($("#ftc-flag-date"), id);
  const C = { Block: css("--c-cashout"), Number: css("--c-card"), State: css("--c-phone"), Subject: css("--c-persona"),
    Carrier: "#11726a", RateCenter: "#836736", RelatedBlock: "#42679c" };
  // Readability: only the busiest numbers carry a label; state / scam-type labels are short and sit on a backdrop.
  const topNums = new Set(g.nodes.filter((n) => n.kind === "Number").sort((a, b) => (b.reports || 0) - (a.reports || 0)).slice(0, 8).map((n) => n.id));
  const short = (n) => n.kind === "Subject" ? (n.label.length > 22 ? n.label.slice(0, 20) + "…" : n.label)
    : n.kind === "Number" ? (topNums.has(n.id) ? n.label : "") : n.label;
  const els = [...g.nodes.map((n) => ({ data: { id: n.id, label: short(n), kind: n.kind, color: C[n.kind], w: n.kind === "Number" ? 8 + Math.min(22, Math.sqrt(n.reports || 1) * 1.6) : 16, raw: n } })),
    ...g.edges.map((e, i) => ({ data: { id: `f${i}`, source: e.source, target: e.target, type: e.type } }))];
  if (ftcCy) ftcCy.destroy();
  ftcCy = cytoscape({ container: $("#ftc-graph"), elements: els,
    style: [{ selector: "node", style: { "background-color": "data(color)", label: "data(label)", width: "data(w)", height: "data(w)", "font-size": 8, color: css("--ink"), "text-valign": "bottom", "text-margin-y": 2 } },
      { selector: "node[kind = 'Block']", style: { shape: "round-rectangle", width: 40, height: 40, "font-weight": 700, "font-size": 11 } },
      { selector: "node[kind = 'State'], node[kind = 'Subject'], node[kind = 'Carrier'], node[kind = 'RateCenter'], node[kind = 'RelatedBlock']", style: { shape: "round-rectangle", "font-size": 8,
        "text-background-color": css("--panel"), "text-background-opacity": 0.85, "text-background-padding": 2 } },
      { selector: "edge", style: { width: 0.6, "line-color": css("--line"), "curve-style": "haystack", opacity: 0.6 } },
      { selector: "edge[type = 'IN_BLOCK']", style: { width: 1.6, "line-color": C.Block, opacity: 0.8 } },
      { selector: "edge[type = 'HELD_BY'], edge[type = 'IN_RATE_CENTER']", style: { width: 1.6, "line-color": C.Carrier, opacity: 0.8 } }],
    layout: { name: "cose", animate: false, nodeRepulsion: 40000, idealEdgeLength: 110, nodeOverlap: 20, padding: 30 } });
  ftcCy.on("tap", "node[kind = 'Number']", (e) => assess(e.target.data("raw").number));
  ftcCy.on("tap", "node[kind = 'RelatedBlock']", (e) => openFtc(e.target.data("raw").campaign));
  const legend = [["Block (NPA-NXX)", C.Block], ["Reported number", C.Number], ["Victim state", C.State], ["Complaint category", C.Subject]];
  if (g.numbering?.ocn) legend.push(["Code holder", C.Carrier]);
  if (g.numbering?.rate_center) legend.push(["Rate center", C.RateCenter]);
  if (g.numbering?.related.length) legend.push(["Shared OCN (select to open range)", C.RelatedBlock]);
  $("#ftc-legend").innerHTML = legend
    .map(([l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join("") + "<span>node size = reports</span>";
  $("#ftc-numbering").hidden = !g.numbering;
  $("#ftc-numbering").textContent = g.numbering ? [
    g.numbering.ocn && `Code holder: ${g.numbering.holder} (OCN ${g.numbering.ocn}).`,
    g.numbering.rate_center && `Rate center: ${g.numbering.rate_center}.`,
    "Shared OCN describes a numbering assignment. It does not establish who placed a call."
  ].filter(Boolean).join(" ") : "";
  $("#ftc-related").innerHTML = g.numbering?.related.length ? `<div class="range-links">
    <span>Flagged ranges sharing OCN ${esc(g.numbering.ocn)}</span>
    ${g.numbering.related.map((r) => `<button type="button" data-range-campaign="${esc(r.campaign)}">${esc(fmtRange(r.block))}</button>`).join("")}
    <span class="muted" role="status"></span></div>` : "";
  const picks = [k, ...ftcCampaigns.filter((c) => c.id !== id).slice(0, 11)];
  $("#ftc-whatif").innerHTML = `<b>How many later-filed reports match these ranges?</b>
    <div class="whatif-pick">${picks.map((c) => `<label><input type="checkbox" value="${esc(c.id.replace("POOL-", ""))}" ${c.id === id ? "checked" : ""}> ${esc(c.id.replace("POOL-", ""))}</label>`).join("")}</div>
    <button class="primary" id="whatif-go">Run what-if</button> <span class="muted">Runs inside a Relate transaction, then rolls back — nothing is written.</span>
    <div id="whatif-out"></div>`;
  $("#whatif-go").addEventListener("click", async () => {
    const blocks = [...document.querySelectorAll(".whatif-pick input:checked")].map((x) => x.value);
    try {
      const r = await post("api/ftc/whatif", { blocks, since_day: ftcSplit });
      $("#whatif-out").innerHTML = `<p>Reports filed from ${esc(ftcSplit || "the first day")}: <b>${r.reports_stopped.toLocaleString()}</b> from
        <b>${r.numbers_with_reports_in_period.toLocaleString()}</b> reported numbers matched ${r.applied_rules} block rule${r.rules > 1 ? "s" : ""}
        (each block covers 10,000 numbers); ${r.campaigns_touched.length} campaigns touched.
        ${r.spoofed_reports_in_scope ? `<br><span class="muted">${r.spoofed_reports_in_scope.toLocaleString()} matching reports had matching area codes; this does not prove spoofing.</span>` : ""}</p>`;
    } catch (e) { $("#whatif-out").innerHTML = `<div class="err">${esc(e.message)}</div>`; }
  });
  return true;
}

async function followRange(event) {
  const button = event.target.closest("button[data-range-campaign]");
  if (!button) return;
  const status = button.parentElement.querySelector("[role='status']");
  status.textContent = "Loading range…";
  try {
    if (await openFtc(button.dataset.rangeCampaign)) {
      if (button.closest("#num-out")) {
        lookupTrip = { range: button.dataset.rangeCampaign, trigger: button };
        updateReturnControls(lookupTrip.range);
      }
      const target = (button.hasAttribute("data-review-related") && $("#ftc-related button")) || $("#ftc-head h2");
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: "start" });
    }
    status.textContent = "";
  } catch {
    status.textContent = "Could not open this range. Try again.";
  }
}

function numberingEvidence(holder) {
  if (!holder?.prefix_holder) return "";
  const prefix = holder.prefix_holder, assignee = holder.thousands_block_assignee;
  return `<dl class="lookup-assignments">
    <div><dt>Prefix holder · ${esc(fmtRange(prefix.prefix))}</dt>
      <dd><strong>${esc(prefix.name)}</strong> (OCN ${esc(prefix.ocn)})</dd>
      <dd>${esc(prefix.name)} holds ${carrierCount.format(prefix.ranges_held)} prefixes. ${carrierCount.format(prefix.flagged_ranges_held)} are flagged in this snapshot.</dd>
    </div>
    <div><dt>1,000-number block assignee${assignee ? ` · ${esc(fmtRange(assignee.block.slice(0, 6)))}-${esc(assignee.block.slice(6))}xxx` : ""}</dt>
      <dd>${assignee ? `<strong>${esc(assignee.name)}</strong> (OCN ${esc(assignee.ocn)})` : "No assignment in the loaded NANPA data."}</dd>
    </div>
  </dl><p class="muted small">${esc(holder.caution)}</p>`;
}

const MIN_FLAG_NUMBERS = 5;

function reviewDecision(assessment) {
  const { pool_campaign_id: campaign, block_numbers: qualifying, reports, holder } = assessment;
  const threshold = `${carrierCount.format(qualifying)} distinct numbers had complaints where the caller and consumer area codes differ. The threshold is ${MIN_FLAG_NUMBERS}.`;
  const prefix = holder?.prefix_holder;
  const campaignAttr = `data-range-campaign="${esc(campaign)}"`;
  return `<section id="review-decision" class="review-decision" aria-labelledby="review-title">
    <h2 id="review-title">${campaign ? "Why this range is worth a manual review" : "Below this range rule's threshold"}</h2>
    ${campaign ? `<ul data-review-facts>
      <li>${threshold}</li>
      <li data-review-reports hidden></li>
      <li>FTC complaints for the checked number: ${carrierCount.format(reports)}.</li>
      ${prefix ? `<li data-review-holder>${carrierCount.format(prefix.flagged_ranges_held)} flagged ranges held by this carrier group.</li>` : ""}
    </ul>` : `<p>${threshold} This range is ${MIN_FLAG_NUMBERS - qualifying} short. This threshold does not show that a number is safe.</p>`}
    <p class="caution">A range-wide action could affect up to 10,000 numbers. Do not act on a whole range automatically from this lead.</p>
    <h3>Next steps</h3>
    <div class="review-actions">
      ${campaign ? `<button type="button" ${campaignAttr}>Open range ${esc(fmtRange(assessment.block))} in graph</button>
      ${prefix && prefix.flagged_ranges_held > 1 ? `<button type="button" ${campaignAttr} data-review-related>Look at the holder’s other ranges</button>` : ""}
      <span class="muted" role="status"></span>` : ""}
      <a href="https://reportfraud.ftc.gov/" target="_blank" rel="noopener">Report the call to the FTC</a>
    </div>
    <div class="caution">${esc(assessment.caution)}</div>
  </section>`;
}

async function showReviewEvidence(panel, campaign) {
  try {
    const { rows: [evidence] } = await post("api/ftc/cypher", { params: { campaign }, statement: `
      MATCH (p:FtcCampaign {id: $campaign})-[:USES_BLOCK]->(b:Block)<-[:IN_BLOCK]-(:Number)<-[:FROM_NUMBER]-(r:Report)
      WITH p, b, count(r) AS all_reports
      OPTIONAL MATCH (b)-[:HELD_BY]->(c:Carrier)
      OPTIONAL MATCH (c)<-[:HELD_BY]-(other:Block)<-[:USES_BLOCK]-(:FtcCampaign {kind: 'pool'})
      RETURN p.reports AS flag_reports, all_reports, c.ocn AS ocn, count(DISTINCT other) AS flagged_ranges
    ` });
    if (!panel.isConnected || !evidence) return;
    const reports = panel.querySelector("[data-review-reports]");
    reports.textContent = `${carrierCount.format(evidence.flag_reports)} of ${carrierCount.format(evidence.all_reports)} reports were used for flagging.`;
    reports.hidden = false;
    const holder = panel.querySelector("[data-review-holder]");
    if (holder && evidence.ocn) {
      holder.textContent = `${carrierCount.format(evidence.flagged_ranges)} flagged ranges share this prefix holder's OCN ${evidence.ocn}.`;
    }
    const related = panel.querySelector("[data-review-related]");
    if (related) related.hidden = evidence.flagged_ranges <= 1;
  } catch {
    // The number assessment remains available if the supplementary range query fails.
  }
}

let latestAssessment = 0;
async function assess(number) {
  const request = ++latestAssessment;
  lookupTrip = null;
  updateReturnControls();
  const status = $("#num-status");
  $("#num-in").value = fmtNum(number);
  status.textContent = "Checking the loaded FTC reports…";
  $("#num-out").textContent = status.textContent;
  let a;
  try {
    if (!String(number).trim()) throw new Error("Enter a 10-digit US or Canadian number.");
    a = await api(`api/ftc/number/${encodeURIComponent(number)}`);
  } catch (e) {
    if (request === latestAssessment) {
      status.textContent = e.message;
      $("#num-out").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
    return;
  }
  if (request !== latestAssessment) return;
  const label = { likely_spoofed: "Area-code match", pool: "In a range with concentrated complaints", repeat: "Repeatedly reported", single: "Reported", unknown: "Not in the reports" }[a.verdict];
  $("#num-out").innerHTML = `<p class="verdict ${a.verdict}">${label}</p>` + (a.reports ? `<p>${a.reports.toLocaleString()} reports ·
    ${a.states} ${a.states === 1 ? "state" : "states"} · ${esc((a.subjects || []).join(", "))} · ${pct(a.neighbor_share)} area-code match · block ${esc(a.block)} has
    ${a.block_numbers} reported numbers meeting the flagging criteria · ${esc(a.first_day)} → ${esc(a.last_day)}</p>` +
    (a.repeated_number_signal ? `<p>This number appears in at least 3 complaints. Repeated reports are a lead for review, not proof of wrongdoing or independent callers.</p>` : "") +
    (a.date_quality?.call_after_filing ? `<div class="caution">Date warning: ${a.date_quality.call_after_filing} complaint(s) report a call date later than the filing date. Source values are unchanged; the cause is unknown.<ul>${a.date_quality.examples.map(x => `<li>Report ${esc(x.report_id)}: filed ${esc(x.filing_date)}, reported call ${esc(x.reported_call_date)}</li>`).join("")}</ul>Showing up to five examples.</div>` : "") +
    (a.date_quality && (a.date_quality.missing || a.date_quality.invalid) ? `<div class="caution">Date check unavailable for ${a.date_quality.missing} missing and ${a.date_quality.invalid} invalid date pair(s).</div>` : "") :
    a.in_pool_range ? `<p>No reports for this number in the loaded window. Its range contains ${a.block_numbers} reported numbers meeting the flagging criteria. This does not establish who called.</p>` : "")
    + (a.pool_campaign_id && !a.toll_free ? '<p id="num-flag-date" class="muted" hidden></p>' : "")
    + numberingEvidence(a.holder)
    + reviewDecision(a);
  if ($("#num-flag-date")) showFlagDate($("#num-flag-date"), a.pool_campaign_id);
  if (a.pool_campaign_id) showReviewEvidence($("#review-decision"), a.pool_campaign_id);
  status.textContent = `${fmtNum(a.number)}. ${label}. ${a.reports} FTC report${a.reports === 1 ? "" : "s"}.`;
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.querySelector(".lookup").scrollIntoView({ behavior: reducedMotion ? "instant" : "smooth", block: "center" });
}
$("#num-form").addEventListener("submit", (event) => { event.preventDefault(); assess($("#num-in").value); });
$("#num-out").addEventListener("click", followRange);
$("#ftc-related").addEventListener("click", followRange);
$("#ftc-navigation").addEventListener("click", followRange);

/* ----------------------------------------------------------------- boot */
(async function boot() {
  showTab(location.hash === "#query" ? "query" : "real");
  await Promise.all([loadReal(), loadCarriers()]);
})();
