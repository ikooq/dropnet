// node tests/triage_browser.cjs http://127.0.0.1:8000/triage/ chromium,firefox,webkit
const assert = require("node:assert/strict");
const playwright = require("playwright");

const data = require("../docs/triage/results.json");
const [url, engines = "chromium"] = process.argv.slice(2);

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
    await week.selectOption("1");
    await budget.selectOption("500");
    for (const range of ["283-202", "510-370"]) {
      await page.getByRole("link", { name: new RegExp(`${range}.*Open in the graph`) }).press("Enter");
      const heading = page.getByRole("heading", { name: `${range}-xxxx`, exact: true });
      await heading.waitFor();
      assert(await heading.evaluate((node) => node === document.activeElement));
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);
      await page.getByRole("link", { name: "Back to queue comparison" }).click();
      await week.waitFor();
      assert.equal(await week.inputValue(), "1");
      assert.equal(await budget.inputValue(), "500");
    }
    await page.goto(new URL("../", url).href);
    const input = page.getByLabel("Find a six-digit range");
    await input.fill("283-202");
    await input.press("Enter");
    await page.getByRole("heading", { name: "283-202-xxxx", exact: true }).waitFor();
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
        console.log(`${engine} ${width}px: all windows and budgets passed`);
      }
    } finally {
      await browser.close();
    }
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
