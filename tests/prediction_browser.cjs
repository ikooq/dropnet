// node tests/prediction_browser.cjs http://127.0.0.1:8000/ chromium
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const playwright = require("playwright");

const [url, engine = "chromium"] = process.argv.slice(2);
const resultURL = "prediction/result-2026-12-08.json?v=23";

async function run(browser, published, passes, edge = false) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const requests = [], errors = [];
  page.on("request", (request) => requests.push(request.url()));
  page.on("pageerror", (error) => errors.push(error.message));
  await context.route(/\/app\.js\?v=/, async (route) => {
    const response = await route.fetch();
    const body = (await response.text()).replace(
      /const PUBLISHED_PREDICTION_RESULT = [^;]+;/,
      `const PUBLISHED_PREDICTION_RESULT = ${published ? JSON.stringify(resultURL) : "null"};`,
    );
    assert(body.includes(`const PUBLISHED_PREDICTION_RESULT = ${published ? JSON.stringify(resultURL) : "null"};`));
    await route.fulfill({ response, body });
  });
  if (published) {
    await context.route(/\/prediction\/result-2026-12-08\.json(?:\?|$)/, (route) => route.fulfill({
      json: {
        filed_after_freeze: {
          complaints: 100,
          hits: { numbers_only: 5, numbers_and_geographic_ranges: passes ? 15 : 5 },
          lift_geographic: edge ? 2 : passes ? 3 : 1,
          never_seen_numbers: { complaints: 20, in_a_frozen_geographic_range: passes ? 4 : 1 },
        },
        called_after_freeze: {
          complaints: 100,
          hits: { numbers_only: 4, numbers_and_geographic_ranges: passes ? 12 : 4 },
          lift_geographic: passes ? 3 : 1,
        },
        hypotheses: ["H1", "H2", "H3"].map((id) => ({
          id, value: edge && id === "H1" ? 1.999 : passes ? 3 : 1, passed: passes,
        })),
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
      if (edge) assert(statuses[0].includes("1.999×"));
      assert.equal(requests.filter((request) => request.includes("/prediction/result-2026-12-08.json")).length, 1);
    }
    assert.deepEqual(errors, []);
  } finally {
    await context.close();
  }
}

async function runReal(browser) {
  const context = await browser.newContext();
  const page = await context.newPage();
  try {
    const repo = path.resolve(__dirname, "..");
    const expectedSource = fs.readFileSync(path.join(repo, "docs/app.js"), "utf8");
    const expectedHTML = fs.readFileSync(path.join(repo, "docs/index.html"), "utf8");
    const expectedScript = expectedHTML.match(/src="(app\.js\?v=\d+)"/);
    assert(expectedScript, "The checked-out HTML lacks a versioned app.js reference");
    const liveHTML = await (await page.request.get(url)).text();
    assert(liveHTML.includes(`src="${expectedScript[1]}"`), "The deployed HTML has an older app.js version");
    const source = await (await page.request.get(new URL(expectedScript[1], url).href)).text();
    assert.equal(source.replace(/\r\n/g, "\n"), expectedSource.replace(/\r\n/g, "\n"),
      "The deployed app.js differs from this checkout");
    const match = expectedSource.match(/const PUBLISHED_PREDICTION_RESULT = (null|"[^"]+");/);
    assert(match, "Published prediction URL declaration is missing");
    await page.goto(new URL("#prereg", url).href);
    await page.locator("#prereg-tests li").nth(2).waitFor();
    const statuses = await page.locator("#prereg-tests b").allTextContents();
    if (match[1] === "null") {
      assert(statuses.every((status) => status === "Awaiting verified result"));
    } else {
      const result = await (await page.request.get(new URL(JSON.parse(match[1]), url).href)).json();
      const expectedResult = JSON.parse(fs.readFileSync(
        path.join(repo, "docs/prediction/result-2026-12-08.json"), "utf8"));
      assert.deepEqual(result, expectedResult, "The deployed result differs from this checkout");
      assert.equal(result.complete, true, "Published result is incomplete");
      assert.deepEqual(result.hypotheses.map((h) => h.id), ["H1", "H2", "H3"]);
      result.hypotheses.forEach((h, i) => {
        assert.equal(typeof h.passed, "boolean");
        assert(statuses[i].startsWith(h.passed ? "Passed:" : "Failed:"), `${h.id} disagrees with published JSON`);
      });
      assert.equal(statuses[1], "Passed: 3.2% → 16.3%, 5.1694×");
    }
  } finally {
    await context.close();
  }
}

async function main() {
  assert(url, "Pass the local demo URL");
  const browser = await playwright[engine].launch({ executablePath: process.env.DROPNET_BROWSER_EXECUTABLE });
  try {
    for (const [published, passes, edge] of [[false, false], [true, true], [true, false], [true, false, true]]) {
      await run(browser, published, passes, edge);
    }
    await runReal(browser);
  } finally {
    await browser.close();
  }
  process.stdout.write("Pending, passed, and failed forward-result states verified.\n");
}

main().catch((error) => { process.stderr.write(`${error}\n`); process.exitCode = 1; });
