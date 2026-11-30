const byId = (id) => document.getElementById(id);
const fmt = new Intl.NumberFormat("en-US");
const day = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const weekLabel = (week) => `${day.format(new Date(week.start))}–${day.format(new Date(Date.parse(week.end_exclusive) - 86400000))}`;

async function showReplay() {
  const response = await fetch("results.json");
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
