// node tests/triage_browser.cjs http://127.0.0.1:8000/triage/ chromium,firefox,webkit
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const playwright = require("playwright");

const data = require("../docs/triage/results.json");
const [url, engines = "chromium"] = process.argv.slice(2);
const displayRange = (range) => `${range.slice(0, 3)}-${range.slice(3)}`;

async function checkQueue(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`${message.text()} (${message.location().url})`);
  });
  try {
    const comparison = new URL("#week=2026-10-23&budget=500", url);
    await page.goto(comparison.href);
    await page.getByRole("link", { name: "Open the full queue" }).press("Enter");
    await page.getByText("Showing 1–25 of 500 ranked ranges.", { exact: true }).waitFor();
    assert.equal(await page.locator("#queue-rows li").count(), 25);
    assert(await page.locator("#difference").isHidden());
    assert.match(await page.locator("#queue-cutoff").innerText(), /filed before 2026-10-23.*November 27, 2026/);
    const first = page.locator("#queue-rows li a").first();
    const firstRange = (await first.innerText()).trim();
    await first.press("Enter");
    const title = page.getByRole("heading", { name: `Review range ${firstRange}` });
    await title.waitFor();
    assert(await title.evaluate((node) => node === document.activeElement));
    assert.match(page.url(), /&range=\d{6}$/);
    const detail = new URL(page.url());
    await page.reload();
    await title.waitFor();
    assert.match(await page.locator("#as-of-ranks").innerText(), /Rank \d+ with complaints only, or 1 with the holder tie-break/);
    const priorDays = await page.locator("#as-of-filing-days li").allTextContents();
    assert(priorDays.length > 0 && priorDays.every((entry) => entry.slice(0, 10) < "2026-10-23"));
    await page.getByRole("link", { name: "Back to the queue" }).press("Enter");
    await title.waitFor({ state: "hidden" });
    await page.waitForFunction(() => document.querySelector("#queue-rows a") === document.activeElement);
    await page.getByRole("link", { name: "Next 25" }).press("Enter");
    await page.getByText("Showing 26–50 of 500 ranked ranges.", { exact: true }).waitFor();
    assert.equal(await page.locator("#queue-rows").getAttribute("start"), "26");
    const lastPage = new URL(detail.href);
    const last = new URLSearchParams(lastPage.hash.slice(1));
    last.delete("range");
    last.set("page", "20");
    lastPage.hash = String(last);
    await page.goto(lastPage.href);
    await page.getByText("Showing 476–500 of 500 ranked ranges.", { exact: true }).waitFor();
    assert(await page.getByRole("link", { name: "Next 25" }).isHidden());
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);

    const queueData = require("../docs/triage/queue-2026-10-23.json");
    const holderRanks = queueData.rows.filter((row) => row.holder_rank <= 500).sort((a, b) => a.holder_rank - b.holder_rank);
    assert.equal(await page.locator("#queue-rows li a").last().innerText(), displayRange(holderRanks.at(-1).range));
    const exportQueue = page.getByRole("button", { name: "Download queue CSV" });
    const [download] = await Promise.all([page.waitForEvent("download"), exportQueue.click()]);
    assert.equal(download.suggestedFilename(), "dropnet-queue-2026-10-23-500-holder.csv");
    const csv = (await fs.readFile(await download.path(), "utf8")).trim().split(/\r?\n/);
    assert.equal(csv.length, 501);
    assert.match(csv[0], /cutoff_exclusive,review_url$/);
    assert(!csv[0].includes("flagged_later"));
    assert(csv[1].startsWith(`"1","${displayRange(holderRanks[0].range)}",`));
    assert(csv.at(-1).startsWith(`"500","${displayRange(holderRanks.at(-1).range)}",`));
    assert(csv.at(-1).includes(`&page=20&range=${holderRanks.at(-1).range}`));

    await page.getByLabel("Rank by").selectOption("complaints");
    await page.getByLabel("Ranges to review").selectOption("100");
    await page.getByText("Showing 1–25 of 100 ranked ranges.", { exact: true }).waitFor();
    assert.equal(await page.locator("#queue-rows li a").first().innerText(),
      displayRange(queueData.rows.find((row) => row.complaints_rank === 1).range));
    assert.match(await page.locator("#queue-rows li").first().innerText(), /range code breaks exact ties/);
    await page.getByRole("link", { name: "Historical comparison" }).press("Enter");
    await page.getByRole("heading", { name: "Historical comparison" }).waitFor();
    assert.equal(await page.getByLabel("Ranges to review").inputValue(), "100");
    assert(await page.locator("#full-queue").isHidden());
    await page.goto(new URL("#week=2026-10-23&budget=500&view=queue&order=complaints&range=283202", url).href);
    await page.getByRole("heading", { name: "Review range 283-202" }).waitFor();
    assert.match(await page.locator("#as-of-ranks").innerText(), /Rank 402 with complaints only, or 501 with the holder tie-break/);
    assert(await page.locator("#queue-rows").getByRole("link", { name: "Review range 283-202" }).isVisible());
    const order = page.getByLabel("Rank by");
    await order.focus();
    await order.press("ArrowUp");
    const outside = page.getByText("Rank 501 is 1 place outside the 500-range budget.", { exact: true });
    await outside.waitFor();
    assert(await order.evaluate((node) => node === document.activeElement));
    assert(await page.getByRole("heading", { name: "Review range 283-202" }).isVisible());
    assert.match(page.url(), /order=holder&range=283202$/);
    assert.equal(await page.locator("#queue-rows").getAttribute("start"), "476");
    assert.equal(await page.locator("#queue-rows").getByRole("link", { name: "Review range 283-202" }).count(), 0);
    await page.getByRole("link", { name: "Compare 510-370 at the same budget" }).press("Enter");
    await page.getByRole("heading", { name: "Review range 510-370" }).waitFor();
    assert.equal(await page.getByLabel("Ranges to review").inputValue(), "500");
    assert.equal(await page.getByLabel("Rank by").inputValue(), "holder");
    await page.getByRole("link", { name: "Compare 283-202 at the same budget" }).press("Enter");
    await outside.waitFor();
    await page.reload();
    await outside.waitFor();
    await page.getByLabel("Ranges to review").selectOption("1000");
    await page.getByText("Rank 501 is within the 1,000-range budget.", { exact: true }).waitFor();
    assert(await page.locator("#queue-rows").getByRole("link", { name: "Review range 283-202" }).isVisible());
    assert.deepEqual(errors, []);
  } finally {
    await page.close();
  }
}

async function checkReplay(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`${message.text()} (${message.location().url})`);
  });
  try {
    await page.goto(url);
    const week = page.getByLabel("Filing week");
    const budget = page.getByLabel("Ranges to review");
    await week.waitFor();
    for (let i = 0; i < 5 && !await week.evaluate((node) => node === document.activeElement); i++) {
      await page.keyboard.press("Tab");
    }
    assert(await week.evaluate((node) => node === document.activeElement));
    await page.keyboard.press("ArrowDown");
    assert.equal(await week.inputValue(), "1");
    await page.keyboard.press("Tab");
    assert(await budget.evaluate((node) => node === document.activeElement));
    const fmt = new Intl.NumberFormat("en-US");
    for (const [i, window] of data.windows.entries()) {
      await week.selectOption(String(i));
      for (const row of window.budgets) {
        await budget.selectOption(String(row.reviewed));
        const of = ` of ${fmt.format(row.reviewed)}`;
        assert.equal(await page.locator("#baseline").innerText(), fmt.format(row.complaints_only) + of);
        assert.equal(await page.locator("#holder").innerText(), fmt.format(row.with_holder) + of);
        const expected = row.random_tie_expected.numerator / row.random_tie_expected.denominator;
        assert.equal(await page.locator("#random-tie").innerText(), `${expected.toFixed(2)} expected${of}`);
        const delta = row.with_holder - row.complaints_only;
        const direction = delta > 0 ? "more" : "fewer";
        const text = await page.locator("#difference").innerText();
        assert(text.startsWith(delta ? `${Math.abs(delta)} ${direction}` : "Same number"));
        assert(text.includes(`changed ${row.replaced} of`));
        assert(text.includes(`${row.added_flagged_later} incoming and ${row.displaced_flagged_later} outgoing`));
        const examples = page.locator("#queue-examples li");
        assert.equal(await examples.count(), row.replaced ? 2 : 0);
        if (row.replaced) {
          for (const [index, example] of [row.incoming_example, row.displaced_example].entries()) {
            const description = await examples.nth(index).innerText();
            assert(description.includes(`${example.range.slice(0, 3)}-${example.range.slice(3)}`));
            assert(description.includes(`rank ${fmt.format(example.complaints_rank)} with complaints alone, ${fmt.format(example.holder_rank)} with the holder tie-break`));
            assert(description.includes(example.flagged_later ? "Flagged later that week." : "Did not reach the flagging threshold"));
            assert.equal(await examples.nth(index).getByRole("link").count(), Number(example.has_flagged_graph));
          }
        } else {
          assert.equal(await page.locator("#example-note").innerText(), "No ranges moved at this budget in this week.");
        }
      }
    }
    assert.equal(await page.locator("#all-weeks li").count(), data.windows.length);
    const destination = await page.getByRole("link", { name: "Link to this comparison" }).getAttribute("href");
    await week.selectOption("0");
    await budget.selectOption("100");
    await page.goto(new URL(destination, url).href);
    await page.waitForFunction(() => document.querySelector("#window").value === "3");
    assert.equal(await week.inputValue(), "3");
    assert.equal(await budget.inputValue(), "1000");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);

    await page.goto(new URL("#week=2099-01-01&budget=17", url).href);
    await page.waitForFunction(() => document.querySelector("#window").value === "0");
    assert.equal(await budget.inputValue(), "500");
    const defaultBudget = data.windows[0].budgets.find((row) => row.reviewed === 500);
    assert.equal(await page.locator("#baseline").innerText(), `${defaultBudget.complaints_only} of 500`);
    assert.equal(await page.locator("#holder").innerText(), `${defaultBudget.with_holder} of 500`);
    assert.equal(await page.locator("#permalink").getAttribute("href"), `#week=${data.windows[0].start}&budget=500`);
    await week.selectOption("1");
    await budget.selectOption("500");
    for (const range of ["283-202", "510-370"]) {
      await page.getByRole("link", { name: new RegExp(`${range}.*Open in the graph`) }).press("Enter");
      const heading = page.getByRole("heading", { name: `${range}-xxxx`, exact: true });
      await heading.waitFor();
      assert(await heading.evaluate((node) => node === document.activeElement));
      await page.locator('#head[data-range-state="live"]').waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);
      await page.getByRole("link", { name: "Back to queue comparison" }).click();
      await week.waitFor();
      assert.equal(await week.inputValue(), "1");
      assert.equal(await budget.inputValue(), "500");
    }
    await page.setViewportSize({ width, height: width === 375 ? 812 : 900 });
    await page.goto(new URL("../", url).href);
    const heroLink = page.getByRole("link", { name: "See which ranges make the review queue" });
    await heroLink.waitFor();
    assert(await heroLink.evaluate((link) => {
      const rect = link.getBoundingClientRect();
      return rect.top >= 0 && rect.bottom <= innerHeight;
    }));
    await heroLink.press("Enter");
    await page.getByRole("heading", { name: "Review range 283-202" }).waitFor();
    await page.goto(new URL("../", url).href);
    const input = page.getByLabel("Find a six-digit range");
    await input.fill("283-202");
    await input.press("Enter");
    await page.getByRole("heading", { name: "283-202-xxxx", exact: true }).waitFor();
    await page.locator('#head[data-range-state="live"]').waitFor();
    assert.deepEqual(errors, []);
    await page.goto(url);
    await page.route(/\/results\.json(?:\?|$)/, (route) => route.abort());
    await page.reload();
    await page.getByText("The replay could not load. You can download the recorded data below.").waitFor();
    assert(await page.getByRole("link", { name: "Replay data (JSON)" }).isVisible());
  } finally {
    await page.close();
  }
}

(async () => {
  for (const engine of engines.split(",")) {
    const browser = await playwright[engine].launch({ executablePath: process.env.DROPNET_BROWSER_EXECUTABLE });
    try {
      for (const width of [375, 1440]) {
        await checkReplay(browser, width);
        await checkQueue(browser, width);
        console.log(`${engine} ${width}px: historical comparison and ranked queue passed`);
      }
    } finally {
      await browser.close();
    }
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
