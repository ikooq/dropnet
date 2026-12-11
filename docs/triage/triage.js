const byId = (id) => document.getElementById(id);
const fmt = new Intl.NumberFormat("en-US");
const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const weekLabel = (week) => `${day.format(new Date(week.start))}–${day.format(new Date(Date.parse(week.end_exclusive) - 86400000))}`;
const displayRange = (range) => `${range.slice(0, 3)}-${range.slice(3)}`;
const PAGE_SIZE = 25;
const queueData = new Map();

function loadQueue(week) {
  if (!queueData.has(week)) {
    queueData.set(week, fetch(`queue-${week}.json?v=1`).then((response) => {
      if (!response.ok) throw new Error("Queue data unavailable");
      return response.json();
    }).catch((error) => {
      queueData.delete(week);
      throw error;
    }));
  }
  return queueData.get(week);
}

function downloadQueue(week, budget, order, queue, caseLink) {
  const columns = ["rank", "range", "eligible_numbers", "reports", "holder", "holder_is_leading",
    "holder_flagged", "holder_ranges", "complaints_rank", "holder_rank", "cutoff_exclusive", "review_url"];
  const csvCell = (value) => `"${String(value).replaceAll('"', '""')}"`;
  const csv = [columns.join(","), ...queue.map((row, index) => {
    const holder = /^[\s]*[=+\-@\t\r\n]/.test(row.holder) ? `'${row.holder}` : row.holder;
    return [index + 1, displayRange(row.range), row.eligible_numbers, row.reports, holder, row.holder_is_leading,
      row.holder_flagged, row.holder_ranges, row.complaints_rank, row.holder_rank, week, caseLink(row, index)]
      .map(csvCell).join(",");
  })].join("\r\n") + "\r\n";
  const anchor = document.createElement("a");
  anchor.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  anchor.download = `dropnet-queue-${week}-${budget}-${order}.csv`;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
}

function queuesHash(week, budget, order, page, range) {
  const params = new URLSearchParams({ week, budget, view: "queue", order });
  if (page > 1) params.set("page", page);
  if (range) params.set("range", range);
  return `#${params}`;
}

function rankReason(row, order) {
  const counts = `${fmt.format(row.eligible_numbers)} eligible numbers · ${fmt.format(row.reports)} complaints`;
  if (order === "complaints") return `${counts} · range code breaks exact ties`;
  return `${counts} · ${row.holder_is_leading ? "leading-holder priority on ties" : "no leading-holder priority"}`;
}

function renderCase(row, week, budget, order, rank, url) {
  byId("as-of-detail").hidden = !row;
  if (!row) return;
  byId("as-of-title").textContent = `Review range ${displayRange(row.range)}`;
  const outside = row[rank] - budget;
  const places = `${fmt.format(outside)} ${outside === 1 ? "place" : "places"}`;
  byId("as-of-budget").textContent = outside > 0
    ? `Rank ${fmt.format(row[rank])} is ${places} outside the ${fmt.format(budget)}-range budget.`
    : `Rank ${fmt.format(row[rank])} is within the ${fmt.format(budget)}-range budget.`;
  byId("as-of-complaints").textContent =
    `Before ${week}: ${fmt.format(row.eligible_numbers)} distinct numbers after excluding area-code matches, ` +
    `${fmt.format(row.reports)} complaints in total. This range had not yet reached the flagging threshold.`;
  byId("as-of-holder").textContent =
    `${row.holder}: ${fmt.format(row.holder_flagged)} previously flagged ranges out of ${fmt.format(row.holder_ranges)} held in the November 27, 2026 NANPA snapshot (assignment at this earlier week is unverified). ` +
    (row.holder_is_leading ? "This holder qualified for tie-break priority." : "This holder did not qualify for tie-break priority.");
  const criteria = order === "complaints"
    ? "This order ranks by eligible numbers, then complaint count, then six-digit range code."
    : "This order ranks by eligible numbers, then complaint count. On exact ties it puts leading holders first, then orders by six-digit range code.";
  const movement = row.complaints_rank - row.holder_rank;
  const difference = movement > 0 ? "Holder priority puts this range ahead of others tied on both counts."
    : movement < 0 ? "Holder priority puts other ranges tied on both counts ahead of this range."
    : "This range had the same rank in both orders.";
  byId("as-of-ranks").textContent =
    `Rank ${fmt.format(row.complaints_rank)} with complaints only, or ${fmt.format(row.holder_rank)} with the holder tie-break. ${difference} ${criteria}`;
  const pair = week === "2026-10-23" && budget === 500
    ? { "283202": "510370", "510370": "283202" }[row.range] : null;
  byId("as-of-pair").hidden = !pair;
  if (pair) {
    byId("as-of-pair").textContent = `Compare ${displayRange(pair)} at the same budget`;
    byId("as-of-pair").href = queuesHash(week, budget, order, undefined, pair);
  }
  byId("as-of-filing-days").replaceChildren(...(row.filing_days ?? []).map(({ day, reports }) => {
    const item = document.createElement("li");
    item.textContent = `${day}: ${fmt.format(reports)} ${reports === 1 ? "complaint" : "complaints"}`;
    return item;
  }));
  byId("as-of-back").href = url;
}

function renderExamples(row, week, budget) {
  const examples = [["Entered the queue", row.incoming_example], ["Left the queue", row.displaced_example]];
  byId("example-note").textContent = row.replaced
    ? "One example per side. If a moved range was flagged later that week, the highest-ranked such range is shown. Linked graphs use the full snapshot and may include complaints filed after the selected week."
    : "No ranges moved at this budget in this week.";
  byId("queue-examples").replaceChildren(...examples.filter(([, data]) => data).map(([label, data]) => {
    const item = document.createElement("li");
    const title = document.createElement(data.has_flagged_graph ? "a" : "strong");
    const range = displayRange(data.range);
    title.textContent = `${label} · ${range}`;
    if (data.has_flagged_graph) {
      title.href = `../#${new URLSearchParams({ range: data.range, week, budget })}`;
      title.append(" · Open in the graph");
    }
    const outcome = data.flagged_later ? "Flagged later that week." : "Did not reach the flagging threshold that week.";
    item.append(title, ` — rank ${fmt.format(data.complaints_rank)} with complaints alone, ${fmt.format(data.holder_rank)} with the holder tie-break. Before this week: ${fmt.format(data.eligible_numbers_before)} eligible numbers and ${fmt.format(data.reports_before)} complaints. ${outcome}`);
    if (!data.has_flagged_graph) item.append(" This range did not reach the threshold by the end of the replay.");
    return item;
  }));
}

async function showReplay() {
  const response = await fetch("results.json?v=4");
  if (!response.ok) throw new Error("Replay data unavailable");
  const { windows, top_holders: topHolders, min_held: minimumHeld } = await response.json();
  const weekSelect = byId("window");
  const budgetSelect = byId("budget");
  windows.forEach((week, index) => weekSelect.add(new Option(weekLabel(week), index)));

  const orderSelect = byId("queue-order");
  const exportButton = byId("queue-export");
  const queueRows = byId("queue-rows");
  const pageNav = byId("queue-pages");
  const status = byId("queue-status");
  let revision = 0;
  let currentView = null;

  function renderHistory(week, budget) {
    const selected = (entry) => entry.budgets.find((result) => result.reviewed === budget);
    const row = selected(week);
    for (const [id, hits] of [["baseline", row.complaints_only], ["holder", row.with_holder]]) {
      byId(id).textContent = `${fmt.format(hits)} of ${fmt.format(row.reviewed)}`;
      const meter = byId(`${id}-meter`);
      meter.max = row.reviewed;
      meter.value = hits;
    }
    const expected = row.random_tie_expected.numerator / row.random_tie_expected.denominator;
    byId("random-tie").textContent = `${expected.toFixed(2)} expected of ${fmt.format(row.reviewed)}`;
    byId("random-tie-meter").max = row.reviewed;
    byId("random-tie-meter").value = expected;
    const change = row.with_holder - row.complaints_only;
    const effect = change ? `${Math.abs(change)} ${change > 0 ? "more" : "fewer"} ranges flagged later` : "Same number of ranges flagged later";
    byId("difference").textContent = `${effect}. The holder changed ${row.replaced} of the ${fmt.format(row.reviewed)} places in the queue. ${row.added_flagged_later} incoming and ${row.displaced_flagged_later} outgoing ranges were flagged later.`;
    renderExamples(row, week.start, budget);
    byId("permalink").href = `#week=${week.start}&budget=${budget}`;
    byId("all-weeks").replaceChildren(...windows.map((entry) => {
      const result = selected(entry);
      const item = document.createElement("li");
      const expected = result.random_tie_expected.numerator / result.random_tie_expected.denominator;
      item.textContent = `${weekLabel(entry)} · ${result.complaints_only} with complaints alone, ${result.with_holder} with the holder tie-break, ${expected.toFixed(2)} expected with random exact ties`;
      return item;
    }));
  }

  async function update(focus = false) {
    const renderId = ++revision;
    const link = new URLSearchParams(location.hash.slice(1));
    const weekIndex = Math.max(windows.findIndex((week) => week.start === link.get("week")), 0);
    const week = windows[weekIndex];
    const budgetValue = link.get("budget");
    const budget = ["100", "500", "1000"].includes(budgetValue) ? Number(budgetValue) : 500;
    const order = link.get("order") === "complaints" ? "complaints" : "holder";
    const queueView = link.get("view") === "queue";
    const range = link.get("range");
    const previous = currentView;
    currentView = { queueView, range, week: week.start };
    weekSelect.value = String(weekIndex);
    budgetSelect.value = String(budget);
    orderSelect.value = order;
    byId("window-summary").textContent =
      `${weekLabel(week)} · ${fmt.format(week.candidates)} eligible ranges. The queues use complaints filed before this week.`;
    const queueHash = (page, range) => queuesHash(week.start, budget, order, page, range);
    byId("show-history").href = `#week=${week.start}&budget=${budget}`;
    byId("show-history").setAttribute("aria-current", queueView ? "false" : "page");
    byId("show-queue").href = queueHash();
    byId("show-queue").setAttribute("aria-current", queueView ? "page" : "false");
    byId("historical").hidden = queueView;
    byId("full-queue").hidden = !queueView;
    if (!queueView) {
      renderHistory(week, budget);
      if (focus && previous?.queueView) byId("history-title").focus();
      return;
    }

    byId("queue-cutoff").textContent =
      `Complaints filed before ${week.start}. Holder assignments use the November 27, 2026 NANPA snapshot; ` +
      `holder priority uses only earlier FTC complaints. It applies to the top ${fmt.format(topHolders)} holders ` +
      `by share of ranges already flagged, among holders with at least ${fmt.format(minimumHeld)} ranges. ` +
      "Later outcomes appear in Historical comparison.";
    if (focus && previous && !previous.queueView) byId("queue-title").focus();
    exportButton.disabled = true;
    queueRows.replaceChildren();
    pageNav.hidden = true;
    if (previous?.week !== week.start || previous.range !== range) byId("as-of-detail").hidden = true;
    status.textContent = "Loading the queue…";
    let rows;
    try {
      ({ rows } = await loadQueue(week.start));
    } catch {
      if (renderId === revision) status.textContent = "The queue could not load. Reopen the full queue to try again.";
      return;
    }
    if (renderId !== revision) return;

    const rank = order === "holder" ? "holder_rank" : "complaints_rank";
    const queue = rows.filter((row) => row[rank] <= budget).sort((a, b) => a[rank] - b[rank]);
    const caseRow = rows.find((row) => row.range === range);
    const pageCount = Math.max(1, Math.ceil(queue.length / PAGE_SIZE));
    const requestedPage = Number(link.get("page"));
    const page = caseRow ? Math.min(pageCount, Math.ceil(caseRow[rank] / PAGE_SIZE))
      : Number.isInteger(requestedPage) ? Math.min(pageCount, Math.max(1, requestedPage)) : 1;
    const start = (page - 1) * PAGE_SIZE;
    const shown = queue.slice(start, start + PAGE_SIZE);
    renderCase(caseRow, week.start, budget, order, rank, queueHash(page));
    status.textContent = `${range && !caseRow ? "No details for that range in the published queue for this week. " : ""}` +
      (shown.length ? `Showing ${fmt.format(start + 1)}–${fmt.format(start + shown.length)} of ${fmt.format(queue.length)} ranked ranges.`
        : "No ranges in this queue.");
    queueRows.start = start + 1;
    queueRows.replaceChildren(...shown.map((row) => {
      const item = document.createElement("li");
      const title = document.createElement("a");
      const explanation = document.createElement("span");
      title.href = queueHash(page, row.range);
      title.id = `queue-range-${row.range}`;
      title.textContent = displayRange(row.range);
      title.setAttribute("aria-label", `Review range ${displayRange(row.range)}`);
      explanation.textContent = rankReason(row, order);
      item.append(title, explanation);
      return item;
    }));
    byId("queue-prev").href = queueHash(page - 1);
    byId("queue-prev").hidden = page === 1;
    byId("queue-next").href = queueHash(page + 1);
    byId("queue-next").hidden = page === pageCount;
    pageNav.hidden = pageCount === 1;
    exportButton.disabled = !queue.length;
    exportButton.onclick = () => downloadQueue(week.start, budget, order, queue,
      (row, index) => new URL(queueHash(Math.floor(index / PAGE_SIZE) + 1, row.range), location.href).href);

    if (caseRow && (focus || !previous)) byId("as-of-title").focus();
    else if (!caseRow && focus && previous?.queueView) {
      (byId(`queue-range-${previous.range}`) || queueRows.querySelector("a") || byId("queue-title")).focus();
    }
  }

  function applyFilters() {
    const week = windows[Number(weekSelect.value)].start;
    const budget = budgetSelect.value;
    const hash = currentView.queueView ? queuesHash(week, budget, orderSelect.value, 1, currentView.range)
      : `#week=${week}&budget=${budget}`;
    history.replaceState(null, "", hash);
    update();
  }

  weekSelect.addEventListener("change", applyFilters);
  budgetSelect.addEventListener("change", applyFilters);
  orderSelect.addEventListener("change", applyFilters);
  addEventListener("hashchange", () => update(true));
  byId("show-queue").addEventListener("click", (event) => {
    if (location.hash !== byId("show-queue").hash) return;
    event.preventDefault();
    update(true);
  });
  byId("loading").hidden = true;
  byId("replay").hidden = false;
  update();
}

showReplay().catch(() => { byId("loading").textContent = "The replay could not load. You can download the recorded data below."; });
