// node tests/prediction_browser.cjs http://127.0.0.1:8000/ chromium
const assert = require("node:assert/strict");
const playwright = require("playwright");

const [url, engine = "chromium"] = process.argv.slice(2);
const resultURL = "prediction/result-2026-12-08.json?v=23";

async function run(browser, published, passes) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const requests = [], errors = [];
  page.on("request", (request) => requests.push(request.url()));
  page.on("pageerror", (error) => errors.push(error.message));
  if (published) {
    await context.route(/\/app\.js\?v=/, async (route) => {
      const response = await route.fetch();
      const body = (await response.text()).replace(
        "const PUBLISHED_PREDICTION_RESULT = null;",
        `const PUBLISHED_PREDICTION_RESULT = ${JSON.stringify(resultURL)};`,
      );
      assert(body.includes(resultURL), "The published URL was not injected");
      await route.fulfill({ response, body });
    });
    await context.route(/\/prediction\/result-2026-12-08\.json(?:\?|$)/, (route) => route.fulfill({
      json: {
        filed_after_freeze: {
          complaints: 100,
          shares: { numbers_only: 0.05, numbers_and_geographic_ranges: passes ? 0.15 : 0.05 },
          lift_geographic: passes ? 3 : 1,
          never_seen_numbers: { complaints: 20, in_a_frozen_geographic_range: passes ? 4 : 1 },
        },
        called_after_freeze: {
          shares: { numbers_only: 0.04, numbers_and_geographic_ranges: passes ? 0.12 : 0.04 },
          lift_geographic: passes ? 3 : 1,
        },
      },
    }));
  }
  try {
    await page.goto(new URL("#prereg", url).href);
    await page.locator("#prereg-tests li").nth(2).waitFor();
    const statuses = await page.locator("#prereg-tests b").allTextContents();
    assert.equal(statuses.length, 3);
    if (!published) {
      assert(statuses.every((status) => status === "Awaiting verified result"));
      assert.equal(requests.filter((request) => request.includes("/prediction/result-2026-12-08.json")).length, 0);
    } else {
      assert(statuses.every((status) => status.startsWith(passes ? "Passed:" : "Failed:")));
      assert.equal(requests.filter((request) => request.includes("/prediction/result-2026-12-08.json")).length, 1);
    }
    assert.deepEqual(errors, []);
  } finally {
    await context.close();
  }
}

async function main() {
  assert(url, "Pass the local demo URL");
  const browser = await playwright[engine].launch({ executablePath: process.env.DROPNET_BROWSER_EXECUTABLE });
  try {
    for (const [published, passes] of [[false, false], [true, true], [true, false]]) {
      await run(browser, published, passes);
    }
  } finally {
    await browser.close();
  }
  process.stdout.write("Pending, passed, and failed forward-result states verified.\n");
}

main().catch((error) => { process.stderr.write(`${error}\n`); process.exitCode = 1; });
