const byId = (id) => document.getElementById(id);
const fmt = new Intl.NumberFormat("en-US");
const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const weekLabel = (week) => `${day.format(new Date(week.start))}–${day.format(new Date(Date.parse(week.end_exclusive) - 86400000))}`;

function renderExamples(row, week, budget) {
  const examples = [["Entered the queue", row.incoming_example], ["Left the queue", row.displaced_example]];
  byId("example-note").textContent = row.replaced
    ? "One example per side. If a moved range was flagged later that week, the highest-ranked such range is shown. Linked graphs use the full snapshot and may include complaints filed after the selected week."
    : "No ranges moved at this budget in this week.";
  byId("queue-examples").replaceChildren(...examples.filter(([, data]) => data).map(([label, data]) => {
    const item = document.createElement("li");
    const title = document.createElement(data.has_flagged_graph ? "a" : "strong");
    const range = `${data.range.slice(0, 3)}-${data.range.slice(3)}`;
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
  const response = await fetch("results.json?v=3");
  if (!response.ok) throw new Error("Replay data unavailable");
  const { windows } = await response.json();
  const weekSelect = byId("window");
  const budgetSelect = byId("budget");
  windows.forEach((week, index) => weekSelect.add(new Option(weekLabel(week), index)));

  function readLink() {
    const link = new URLSearchParams(location.hash.slice(1));
    const index = windows.findIndex((week) => week.start === link.get("week"));
    weekSelect.value = String(Math.max(index, 0));
    const budget = link.get("budget");
    budgetSelect.value = [...budgetSelect.options].some((option) => option.value === budget) ? budget : "500";
  }

  function update() {
    const week = windows[Number(weekSelect.value)];
    const budget = Number(budgetSelect.value);
    const selected = (entry) => entry.budgets.find((result) => result.reviewed === budget);
    const row = selected(week);
    byId("window-summary").textContent =
      `${weekLabel(week)} · ${fmt.format(week.candidates)} eligible ranges. The queues use complaints filed before this week.`;
    for (const [id, hits] of [["baseline", row.complaints_only], ["holder", row.with_holder]]) {
      byId(id).textContent = `${fmt.format(hits)} of ${fmt.format(row.reviewed)}`;
      const meter = byId(`${id}-meter`);
      meter.max = row.reviewed;
      meter.value = hits;
    }
    const change = row.with_holder - row.complaints_only;
    const effect = change ? `${Math.abs(change)} ${change > 0 ? "more" : "fewer"} ranges flagged later` : "Same number of ranges flagged later";
    byId("difference").textContent = `${effect}. The holder changed ${row.replaced} of the ${fmt.format(row.reviewed)} places in the queue. ${row.added_flagged_later} incoming and ${row.displaced_flagged_later} outgoing ranges were flagged later.`;
    renderExamples(row, week.start, budget);
    byId("permalink").href = `#week=${week.start}&budget=${budget}`;
    byId("all-weeks").replaceChildren(...windows.map((entry) => {
      const result = selected(entry);
      const item = document.createElement("li");
      item.textContent = `${weekLabel(entry)} · ${result.complaints_only} with complaints alone, ${result.with_holder} with the holder tie-break`;
      return item;
    }));
  }

  weekSelect.addEventListener("change", update);
  budgetSelect.addEventListener("change", update);
  addEventListener("hashchange", () => { readLink(); update(); });
  readLink();
  update();
  byId("loading").hidden = true;
  byId("replay").hidden = false;
}

showReplay().catch(() => { byId("loading").textContent = "The replay could not load. You can download the recorded data below."; });
