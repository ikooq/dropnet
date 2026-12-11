// Run with Playwright installed: node tests/demo_browser.cjs path <url> firefox,webkit
// Cold public-demo route and count audit: node tests/demo_browser.cjs walkthrough <url> chromium
// Verify a recipient's range-only link: node tests/demo_browser.cjs replay <url> chromium
// DROPNET_LIMIT_NETWORK=1 adds 300 ms latency and a shared 625000 decoded bytes/s response-delivery cap.
// DROPNET_COLD_RUNS repeats the selected mode in fresh contexts (default: 1).
// DROPNET_EXPECT_EXPLICIT_COUNTS=0 audits the old public labels before this fix is deployed.
// Check review facts against the demo snapshot: node tests/demo_browser.cjs review <url> chromium
// Check the six questions without participants: node tests/demo_browser.cjs study <url> chromium
// Run failure cases against the local docs server: node tests/demo_browser.cjs failures <url> chromium
// Verify the lookup with a withheld graph and retry after timeouts: node tests/demo_browser.cjs recovery <url> chromium
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const playwright = require("playwright");

const [mode, url, engines = "chromium"] = process.argv.slice(2);
const executablePath = process.env.DROPNET_BROWSER_EXECUTABLE;
const sameOriginOnly = process.env.DROPNET_SAME_ORIGIN === "1";
const coldRuns = Number(process.env.DROPNET_COLD_RUNS ?? 1);
const timeout = 25_000;
const fullPath = ["lookup", "holders", "range", "hop", "back", "holder traversal", "carriers", "early", "forward test", "Cypher"];

async function enterNumber(page, number) {
  const input = page.locator("#num-in");
  await input.fill(number);
  await input.press("Enter");
}

async function checkNumber(page) {
  await enterNumber(page, "771-999-0716");
  await page.locator("#num-status").getByText(/771-999-0716.*3 FTC reports/).waitFor();
}

async function checkLookupRecovery(page) {
  const guidance = "Enter a 10-digit US or Canadian number, like 866-771-6581.";
  const status = page.locator("#num-status");
  const result = page.locator("#num-out");
  const resultLink = result.getByRole("link", { name: "Link to this result" });
  await enterNumber(page, "771-999");
  await result.getByText(guidance, { exact: true }).waitFor();
  assert.equal(await status.textContent(), guidance);
  assert.equal(await resultLink.count(), 0);

  await checkNumber(page);
  await resultLink.waitFor();
  assert.equal(await resultLink.getAttribute("href"), "#n=7719990716");
  assert.equal(await result.getByText(guidance, { exact: true }).count(), 0);
}

async function checkHolders(page) {
  await checkAssignments(page);
  await page.locator("#lookup-numbering").getByText(/10 of 606 shown.*225 of 6,091 flagged ranges/).waitFor();
}

async function checkAssignments(page) {
  const lookup = page.locator("#lookup-numbering");
  await lookup.locator("[data-prefix-holder]").getByText(/FRACTEL, LLC.*965H/).waitFor();
  await lookup.locator("[data-block-assignee]").getByText(/ONVOY, LLC.*850D/).waitFor();
  await lookup.getByText(/NANPA assignments are from November 27, 2026.*A holder or block assignee is not the caller/).waitFor();
  await page.locator("#review-decision [data-review-context]").getByText(/606 flagged ranges.*965H/).waitFor();
}

const openRange = (page) => page.getByRole("button", { name: "Open range 771-999 in graph", exact: true });
const graphHeading = (page, range) => page.locator('#head[data-range-state="live"] h3').getByText(range + "-xxxx", { exact: true });
const relatedRange = (page) => page.locator("#graph-numbering").getByRole("button", { name: "689-999", exact: true });

async function checkHolderTraversal(page) {
  const lookup = page.locator("#lookup-numbering");
  await lookup.getByText("The Cypher behind this").click();
  await lookup.getByRole("button", { name: "Run this traversal in Cypher" }).click();
  await page.locator("#q-params").getByText(/771999.*7719990/).waitFor();
  const row = page.locator("#q-out tr").filter({ hasText: "689999" });
  await row.getByText("FRACTEL, LLC", { exact: true }).waitFor();
  await row.getByText("ONVOY, LLC", { exact: true }).waitFor();
  assert.equal(await page.locator("#q-out tbody tr").count(), 9);
}

async function checkPath(page, steps) {
  await checkLookupRecovery(page);
  steps.push("lookup");
  await checkHolders(page);
  steps.push("holders");
  if (sameOriginOnly && !new URL(url).hash) {
    assert.equal(await page.locator("#early-svg rect").count(), 0, "The below-fold timeline rendered during lookup");
  }
  await openRange(page).click();
  await graphHeading(page, "771-999").waitFor();
  await page.locator("#ftc-graph canvas").first().waitFor();
  steps.push("range");
  await relatedRange(page).click();
  await graphHeading(page, "689-999").waitFor();
  steps.push("hop");
  await page.getByRole("button", { name: "Back to checked range" }).click();
  await graphHeading(page, "771-999").waitFor();
  await page.getByRole("button", { name: "Back to number result" }).click();
  assert.equal(await openRange(page).evaluate((button) => button === document.activeElement), true);
  steps.push("back");
  await checkHolderTraversal(page);
  steps.push("holder traversal");
  const carrier = page.locator("#carrier-ranking tbody tr").filter({ hasText: "FRACTEL, LLC" });
  await carrier.scrollIntoViewIfNeeded();
  assert.match(await carrier.innerText(), /606/);
  steps.push("carriers");
  await page.goto(new URL("#early", url).href);
  await page.locator("#early-story").getByText(/323/).waitFor();
  steps.push("early");
  await page.goto(new URL("#prereg", url).href);
  await page.locator("#prereg").getByRole("heading", { name: "Forward test with frozen rules" }).waitFor();
  assert.match(await page.locator("#prereg-lede").innerText(), /includes some dates before\s+the public freeze/);
  assert.equal(await page.locator("#prereg-tests li").count(), 3);
  const resultFile = path.join(__dirname, "../docs/prediction/result-2026-12-08.json");
  const statuses = await page.locator("#prereg-tests b").allTextContents();
  if (fs.existsSync(resultFile)) {
    const published = JSON.parse(fs.readFileSync(resultFile, "utf8"));
    published.hypotheses.forEach((h, i) =>
      assert(statuses[i].startsWith(h.passed ? "Passed:" : "Failed:"), `${h.id} disagrees with archived result`));
  } else {
    assert(statuses.every((status) => status === "Awaiting verified result"));
  }
  steps.push("forward test");
  await checkCypherAnnouncements(page);
  steps.push("Cypher");
  assert.deepEqual(steps, fullPath);
}

async function checkCypherAnnouncements(page) {
  const editor = page.getByRole("textbox", { name: "Cypher query" });
  const run = page.getByRole("button", { name: "Run query", exact: true });
  const status = page.locator('#q-meta[role="status"]');
  assert.equal(await status.getAttribute("aria-live"), "polite");
  assert.equal(await status.getAttribute("aria-atomic"), "true");
  const history = await status.evaluateHandle((node) => {
    const messages = [];
    new MutationObserver(() => messages.push(node.textContent)).observe(node, { childList: true });
    return messages;
  });

  await editor.fill("MATCH (b:Block) RETURN count(b) AS ranges");
  await run.press("Enter");
  await status.getByText(/^1 row in /).waitFor();
  const table = page.locator("#q-out").getByRole("table");
  await table.getByRole("columnheader", { name: "ranges" }).waitFor();
  await table.getByRole("cell", { name: "225", exact: true }).waitFor();
  assert.equal(await status.getByRole("table").count(), 0);
  assert((await history.jsonValue()).includes("Running query…"));
  assert(await run.evaluate((button) => button === document.activeElement));

  await editor.fill("MATCH (");
  await run.press("Enter");
  await status.getByText("Query failed. See the error below.", { exact: true }).waitFor();
  const error = page.locator("#q-out .err");
  await error.waitFor();
  assert.match(await error.innerText(), /parse|syntax|expected/i);
  assert(await run.evaluate((button) => button === document.activeElement));
}

async function tabTo(page, locator) {
  for (let i = 0; i < 16; i++) {
    if (await locator.evaluate((node) => node === document.activeElement)) {
      assert.notEqual(await locator.evaluate((node) => getComputedStyle(node).outlineStyle), "none");
      return;
    }
    await page.keyboard.press("Tab");
  }
  assert.fail("Could not reach the review action by keyboard");
}

async function checkReview(page, context, steps) {
  const response = await context.request.get(new URL("data/graph.json", url).href);
  assert(response.ok());
  const graph = await response.json();
  await page.waitForFunction(() => document.querySelector("#eval-note")?.textContent.includes("simple ranking covered more complaints"));
  const comparison = await page.locator("#eval-note").innerText();
  const ranking = page.getByRole("link", { name: "Download the simple geographic ranking (CSV)" });
  await ranking.waitFor();
  const rankingURL = new URL(await ranking.getAttribute("href"), url);
  const rankingResponse = await context.request.get(rankingURL.href);
  assert(rankingResponse.ok());
  const [header, ...prefixes] = (await rankingResponse.text()).trim().split(/\r?\n/);
  assert.equal(header, "rank,prefix,distinct_training_numbers,training_filed_before");
  assert.equal(prefixes.length, graph.eval.naive_geographic.block_rules);
  assert(prefixes.every((row, index) => {
    const [rank, prefix, count, cutoff] = row.split(",");
    return Number(rank) === index + 1 && /^\d{6}$/.test(prefix) && Number(count) > 0 && cutoff === graph.eval.split_day;
  }));
  assert.match(comparison, /false-positive impact is unknown/);
  assert.match(comparison, /post-hoc forward control also favored the simple ranking/);
  const panel = page.locator("#review-decision");
  const facts = panel.locator("[data-review-facts] li:visible");
  const labels = { DEBT: "Debt relief", OTHER: "Other", IMPOSTER_GOV: "Impersonation", NONE: "No subject", DROPPED: "Dropped call" };
  const cases = ["563-777-3676", "574-888-2574", "857-477-0061", "771-999-0716"];
  for (const number of cases) {
    const prefix = number.replaceAll("-", "").slice(0, 6);
    const range = graph.pools.find((entry) => entry.block === prefix);
    const assignment = graph.numbering.holders.find((entry) => entry.block === prefix);
    await enterNumber(page, number);
    await panel.getByRole("heading", { name: "Why this range is worth a manual review" }).waitFor();
    await facts.getByText(`${range.numbers} distinct numbers`, { exact: false }).waitFor();
    await facts.getByText(`${range.reports} of ${range.all_reports} reports were used for flagging.`, { exact: true }).waitFor();
    await facts.getByText(`${graph.numbering.flagged_totals_by_ocn[assignment.ocn]} flagged ranges share this prefix holder's OCN ${assignment.ocn}.`, { exact: true }).waitFor();
    const categories = range.subjects.map((code) => labels[code]).join(", ");
    await facts.getByText(`Leading complaint categories (${range.subjects.length}): ${categories}.`, { exact: true }).waitFor();
    await panel.getByText(/FTC reports are unverified complaints/).waitFor();
    await panel.getByText(/A range-wide action could affect up to 10,000 numbers/).waitFor();
    await panel.getByText(/no independent legitimate-call labels.*false-positive impact cannot be estimated/).waitFor();
    assert.equal(await facts.count(), 4);
    assert.doesNotMatch(await panel.innerText(), /\b(block|fraud|scam|scammer)\b/i);
    assert.doesNotMatch(await panel.innerText(), /Flagged on|first reported after/);
    const timing = await page.locator("#lookup-flag-date").innerText();
    const date = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(new Date(range.flag_day));
    assert.equal(timing, `Flagged on ${date}; ${range.numbers_first_seen_after_flag} of ${range.all_numbers} numbers were first reported after that day. Counts all reported numbers, including area-code matches.`);
    steps.push(prefix);
  }
  if (process.env.DROPNET_REVIEW_SCREENSHOTS) {
    const file = require("node:path").join(process.env.DROPNET_REVIEW_SCREENSHOTS, `review-${page.viewportSize().width}.png`);
    await panel.evaluate((node) => node.scrollIntoView({ block: "center" }));
    await page.screenshot({ path: file, scale: "css" });
  }
  const open = openRange(page);
  await tabTo(page, open);
  await page.keyboard.press("Tab");
  const other = panel.getByRole("button", { name: "Look at the holder’s other ranges" });
  assert(await other.evaluate((node) => node === document.activeElement));
  await page.keyboard.press("Enter");
  assert(await page.locator("#lookup-numbering [data-featured-range]").evaluate((node) => node === document.activeElement));
  await tabTo(page, open);
  await page.keyboard.press("Enter");
  await graphHeading(page, "771-999").waitFor();
  steps.push("keyboard");
  await enterNumber(page, "785-570-0453");
  await panel.getByRole("heading", { name: "Below this range rule's threshold" }).waitFor();
  await panel.getByText(/3 distinct numbers.*threshold is 5.*2 short/).waitFor();
  await panel.getByText(/This threshold does not show that a number is safe/).waitFor();
  assert.doesNotMatch(await panel.innerText(), /\b(block|fraud|scam|scammer)\b/i);
  steps.push("785570");
}

const wasmModule = /\/vendor\/relate-wasm-1\.0\.1\/relate\.js(?:\?|$)/;
const wasmBinary = /\/vendor\/relate-wasm-1\.0\.1\/relate_bg\.wasm(?:\.(?:br|gz))?(?:\?|$)/;
const viewerScript = /\/vendor\/cytoscape-3\.30\.2\/cytoscape\.min\.js(?:\?|$)/;
const workerScript = /\/graph-worker\.js(?:\?|$)/;
const browserGraph = /\/data\/graph-browser\.json(?:\?|$)/;
const fullGraph = /\/data\/graph\.json(?:\?|$)/;

// Cold contexts, including worker requests, share this response-delivery bottleneck.
// Delays use decoded body bytes, so this is a conservative simulation, not a wire-speed benchmark.
async function limitNetwork(context) {
  let available = 0;
  await context.route("**/*", async (route) => {
    const response = await route.fetch();
    const body = await response.body();
    available = Math.max(available, Date.now() + 300) + body.length / 625_000 * 1000;
    await new Promise((resolve) => setTimeout(resolve, Math.max(0, available - Date.now())));
    await route.fulfill({ response, body });
  });
}

async function checkWalkthrough(page, steps, timings) {
  const started = Date.now();
  const mark = (step) => { steps.push(step); timings.push({ step, elapsedMs: Date.now() - started }); };
  await page.goto(url, { waitUntil: "domcontentloaded" });
  mark("document");
  const example = page.getByRole("button", { name: "Investigate example 771-999-0716" });
  assert(await example.evaluate((node) => node.getBoundingClientRect().bottom <= innerHeight));
  await tabTo(page, example);
  await page.keyboard.press("Enter");
  await page.locator("#num-status").getByText(/771-999-0716.*3 FTC reports/).waitFor();
  assert(await page.locator("#num-out .verdict").evaluate((node) => node === document.activeElement));
  await checkHolders(page);
  await page.locator("#lookup-numbering [data-holder-path]").getByText(/771-999 → holder OCN 965H ← 689-999/).waitFor();
  mark("771-999-0716: FRACTEL 965H and ONVOY 850D");
  await tabTo(page, openRange(page));
  await page.keyboard.press("Enter");
  await graphHeading(page, "771-999").waitFor();
  await page.locator("#ftc-graph canvas").first().waitFor();
  mark("771-999 graph");
  await tabTo(page, relatedRange(page));
  await page.keyboard.press("Enter");
  await graphHeading(page, "689-999").waitFor();
  mark("689-999 graph");
  await page.getByRole("button", { name: "Back to checked range" }).click();
  await graphHeading(page, "771-999").waitFor();
  await page.getByRole("button", { name: "Back to number result" }).click();
  assert(await openRange(page).evaluate((node) => node === document.activeElement));
  mark("back to number result");
  await checkHolderTraversal(page);
  mark("Cypher returned 689999 with FRACTEL and ONVOY");
  await page.getByRole("button", { name: "Copy review summary" }).click();
  await page.getByText("Review summary copied.", { exact: true }).waitFor();
  const summary = await page.evaluate(() => window.reviewClipboard);
  assert.match(summary, /771-999-xxxx/);
  assert.match(summary, /53 distinct reported numbers and 77 complaints/);
  assert.match(summary, /FRACTEL, LLC \(OCN 965H\)/);
  assert.match(summary, /ONVOY, LLC \(OCN 850D\)/);
  assert.match(summary, /live Cypher traversal found a flagged range sharing prefix-holder OCN 965H/);
  assert.match(summary, /\/#review=771999\.689999\.965H/);
  const replayLink = await page.getByRole("link", { name: "Open range-only replay" }).getAttribute("href");
  assert(summary.includes(replayLink));
  assert.match(summary, /689-999/);
  assert.match(summary, /caller ID can be spoofed/i);
  assert.match(summary, /docs\/EVIDENCE\.md/);
  assert.doesNotMatch(summary, /771-999-0716|7719990716/);
  mark("copied a range-only review summary");
  await enterNumber(page, "563-777-3676");
  await page.locator("#grid-cap b").getByText("563-777-xxxx", { exact: true }).waitFor();
  assert.match(await page.locator("#grid-cap").innerText(), /68 of its 10,000 numbers were\s+reported/);
  await page.locator("#lookup-flag-date").getByText(/60 of 68 numbers were first reported after that day/).waitFor();
  await page.locator("#review-decision").getByText(/66 distinct numbers had complaints where the caller and consumer area codes differ/).waitFor();
  mark("563-777 lookup: 68 total, 66 used for flagging");
  const input = page.getByLabel("Find a six-digit range");
  await input.fill("563-777");
  await input.press("Enter");
  await graphHeading(page, "563-777").waitFor();
  const head = page.locator("#head");
  const expected = process.env.DROPNET_EXPECT_EXPLICIT_COUNTS !== "0"
    ? "66 distinct numbers used for flagging" : "66 numbers";
  await head.getByText(expected, { exact: true }).waitFor();
  await head.locator(".range-flag-date").getByText(/60 of 68 numbers were first reported after that day/).waitFor();
  if (process.env.DROPNET_EXPECT_EXPLICIT_COUNTS !== "0") {
    await head.locator(".range-flag-date").getByText(/Counts all reported numbers, including area-code matches/).waitFor();
  }
  mark("563-777: 66 flagging numbers; 60 of 68 first reported after flagging");
  if (process.env.DROPNET_REVIEW_SCREENSHOTS) {
    await head.evaluate((node) => node.scrollIntoView({ block: "start" }));
    await page.screenshot({ path: require("node:path").join(process.env.DROPNET_REVIEW_SCREENSHOTS,
      `counts-${page.viewportSize().width}-${process.env.DROPNET_LIMIT_NETWORK === "1" ? "limited" : "normal"}.png`), scale: "css" });
  }
}

async function checkReplay(page, steps) {
  const replay = page.locator("#replay-review");
  const status = replay.getByRole("status");
  const requestLocations = [];
  page.on("request", (request) => requestLocations.push(request.url(), request.headers().referer ?? ""));
  const link = new URL(url);
  link.hash = "review=771999.689999.965H";
  await page.goto(link.href, { waitUntil: "domcontentloaded", timeout });
  await status.getByText(/Verified in Relate.*FRACTEL, LLC.*965H/).waitFor();
  assert.equal(await page.locator("#num-in").inputValue(), "");
  assert.equal(await page.locator("#num-out").innerText(), "");
  assert(await page.locator(".hero .range").isHidden());
  assert.match(await replay.innerText(), /caller ID can be spoofed/i);
  assert(requestLocations.every((location) => !/#review|771999|689999/.test(location)));
  steps.push("verified the range-only link in a new browser context");

  const related = replay.getByRole("button", { name: "Open range 689-999 in graph" });
  await tabTo(page, related);
  await page.keyboard.press("Enter");
  await graphHeading(page, "689-999").waitFor();
  await page.getByRole("button", { name: "Back to range verification" }).click();
  assert(await related.evaluate((button) => document.activeElement === button));
  await replay.getByRole("button", { name: "Inspect the replay in Cypher" }).click();
  await page.locator("#q-out tr").filter({ hasText: "FRACTEL, LLC" }).filter({ hasText: "689999" }).waitFor();
  assert.match(await page.locator("#q-meta").innerText(), /^1 rows? in /);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);
  steps.push("keyboard graph hop and editable query returned the exact connection");

  for (const [fragment, expected] of [
    ["review=771999.689999.839J", /Both ranges share OCN 965H. The link claims OCN 839J/],
    ["review=771999.650215.965H", /different prefix holders: 771-999 uses OCN 965H and 650-215 uses OCN 8826/],
    ["review=771999.202555.965H", /Flagged range missing from this demo graph: 202-555/],
    ["review=771999.866771.965H", /NANPA prefix assignment unavailable in this snapshot: 866-771/],
    ["review=771999.771999.965H", /invalid/],
  ]) {
    await page.evaluate((hash) => { location.hash = hash; }, fragment);
    await status.getByText(expected).waitFor();
    assert(await related.isHidden());
  }
  steps.push("explained wrong OCN, different holders, missing range and missing assignment; rejected self-link");

  const cases = require("node:fs").readFileSync(require("node:path").join(__dirname, "../docs/study/replay/cases.csv"), "utf8");
  for (const record of cases.trim().split(/\r?\n/).slice(1)) {
    const [id, start, related, ocn] = record.split(",");
    await page.evaluate((hash) => { location.hash = hash; }, `review=${start}.${related}.${ocn}`);
    const path = `${start.slice(0, 3)}-${start.slice(3)} → holder OCN ${ocn} ← ${related.slice(0, 3)}-${related.slice(3)}.`;
    await replay.getByText(path, { exact: true }).waitFor();
    const verified = ["A1", "A3", "B2", "B4"].includes(id);
    await status.getByText(verified ? /Verified in Relate/ : /did not verify/).waitFor();
  }
  steps.push("all eight study cases matched the fixed answer key");

  await enterNumber(page, "771-999-0716");
  await page.locator("#num-status").getByText(/771-999-0716.*3 FTC reports/).waitFor();
  assert(await replay.isHidden());
  assert(await page.locator(".hero .range").isVisible());
  steps.push("returned to ordinary number lookup");
}

async function checkStudy(page, steps) {
  const key = require("../docs/study/key.json");
  const prefix = (value) => value.slice(0, 3) + "-" + value.slice(3);
  for (const task of key.tasks) {
    const range = prefix(task.range);
    if (task.type === "timing") {
      const input = page.getByLabel("Find a six-digit range");
      await input.fill(range);
      await input.press("Enter");
      await graphHeading(page, range).waitFor();
      assert(await graphHeading(page, range).evaluate((node) => node === document.activeElement));
      const text = await page.locator("#head .range-flag-date").innerText();
      const counts = text.match(/([\d,]+) of ([\d,]+) numbers/);
      const ratio = Number(counts[1].replaceAll(",", "")) / Number(counts[2].replaceAll(",", ""));
      assert.equal(ratio > 0.5, task.answer.flagged_before_most);
      assert.equal(Number(ratio.toFixed(3)), task.answer.share_after_flag);
    } else {
      await enterNumber(page, task.number);
      await page.locator("#grid-cap b").getByText(range + "-xxxx", { exact: true }).waitFor();
      if (task.type === "range") {
        await page.locator("#grid-cap").getByText(new RegExp(`${task.answer.numbers} of its 10,000 numbers`)).waitFor();
        const decision = task.answer.flagged ? "Why this range is worth a manual review" : "Below this range rule's threshold";
        await page.locator("#review-decision").getByRole("heading", { name: decision }).waitFor();
      } else {
        const result = page.locator("#lookup-numbering");
        await result.locator("[data-prefix-holder]").getByText(`${task.answer.company} (OCN ${task.answer.ocn})`).waitFor();
        const peers = result.locator("[data-related-ranges] button");
        await peers.first().waitFor();
        const names = await peers.allTextContents();
        assert(names.every((name) => task.answer.other_flagged_ranges.includes(name.replace("-", ""))));
        await peers.first().click();
        await graphHeading(page, names[0]).waitFor();
      }
    }
    steps.push(task.id);
  }
}

const failures = {
  "Canonical graph fallback": {
    prepare: async (context) => context.route(browserGraph, (route) => route.fulfill({ status: 404 })),
    requests: fullGraph,
    async check(page) {
      await checkHolders(page);
      await openRange(page).click();
      await graphHeading(page, "771-999").waitFor();
      await relatedRange(page).click();
      await graphHeading(page, "689-999").waitFor();
    },
  },
  "Cytoscape transfer is still pending": {
    prepare() {},
    requests: viewerScript,
    async check(page, context) {
      let release;
      const gate = new Promise((resolve) => { release = resolve; });
      await context.route(viewerScript, async (route) => {
        await gate;
        await route.continue();
      });
      try {
        await checkHolders(page);
        await openRange(page).click();
        await graphHeading(page, "771-999").waitFor();
        await relatedRange(page).click();
        await graphHeading(page, "689-999").waitFor();
        await page.getByText("Loading the graph drawing…", { exact: true }).waitFor();
        assert(await page.locator("#ftc-graph").isHidden());
      } finally {
        release();
      }
      await page.locator("#ftc-graph canvas").first().waitFor();
    },
  },
  "Relate module blocked": {
    prepare: async (context) => context.route(wasmModule, (route) => route.abort()),
    requests: wasmModule,
    message: "The graph could not load; the number check still works.",
  },
  "Relate WASM binary blocked": {
    prepare: async (context) => context.route(wasmBinary, (route) => route.abort()),
    requests: wasmBinary,
    message: "The graph could not load; the number check still works.",
  },
  "Compressed WASM corrupted": {
    prepare: async (context) => context.route(/\/relate_bg\.wasm\.(?:br|gz)(?:\?|$)/, (route) =>
      route.fulfill({ body: "This is not a compressed WebAssembly module." })),
    requests: /\/relate_bg\.wasm(?:\?|$)/,
    async check(page) {
      await checkHolders(page);
      await checkHolderTraversal(page);
    },
  },
  "Cytoscape script blocked": {
    prepare: async (context) => context.route(viewerScript, (route) => route.abort()),
    requests: viewerScript,
    async check(page, context) {
      await checkHolders(page);
      await openRange(page).click();
      await graphHeading(page, "771-999").waitFor();
      await page.locator("#graph-status").getByText(/graph drawing could not load; the number check still works/).waitFor();
      assert.equal(await page.locator("#ftc-graph").isHidden(), true);
      await relatedRange(page).click();
      await graphHeading(page, "689-999").waitFor();
      await context.unroute(viewerScript);
      await page.getByRole("button", { name: "Back to checked range" }).click();
      await graphHeading(page, "771-999").waitFor();
      await page.locator("#ftc-graph canvas").first().waitFor();
    },
  },
  "Browser ignores module Worker options": {
    prepare: async (context) => context.addInitScript(() => {
      const NativeWorker = window.Worker;
      window.Worker = function (workerURL) { return new NativeWorker(workerURL); };
    }),
    message: "The graph needs a newer browser; the number check still works.",
  },
  "Worker unavailable": {
    prepare: async (context) => context.addInitScript(() => { window.Worker = undefined; }),
    message: "The graph needs a newer browser; the number check still works.",
  },
  "Worker script blocked": {
    prepare: async (context) => context.route(workerScript, (route) => route.abort()),
    requests: workerScript,
    message: "The graph could not load; the number check still works.",
  },
  "Worker download recovers": {
    prepare: async (context) => context.route(workerScript, (route) => route.abort(), { times: 1 }),
    requests: workerScript,
    async check(page) {
      await page.locator("#lookup-numbering").getByText("The graph could not load; the number check still works.", { exact: true }).waitFor();
      await checkAssignments(page);
      await page.getByRole("button", { name: "Retry graph", exact: true }).click();
      await checkHolders(page);
      await openRange(page).click();
      await graphHeading(page, "771-999").waitFor();
    },
  },
  "Worker never replies": {
    prepare: async (context, page) => {
      await context.route(workerScript, (route) => route.fulfill({
        contentType: "text/javascript", body: "self.onmessage = () => {};",
      }));
      await page.clock.install();
    },
    requests: workerScript,
    afterLookup: async (page) => {
      await checkAssignments(page);
      await page.locator("#engine").getByText("Loading the graph…", { exact: true }).waitFor();
      await page.clock.fastForward(30_500);
    },
    message: "The graph could not load; the number check still works.",
  },
};

async function checkFailure(page, context, injected, requests) {
  await checkNumber(page);
  await injected.afterLookup?.(page);
  if (injected.check) {
    await injected.check(page, context);
  } else {
    await page.locator("#engine").getByText(injected.message, { exact: true }).waitFor();
    await page.locator("#lookup-numbering").getByText(injected.message, { exact: true }).waitFor();
    await checkAssignments(page);
    assert.equal(await page.getByText("Loading the graph…", { exact: true }).count(), 0);
  }
  await checkNumber(page);
  if (injected.requests) assert(requests.some((value) => injected.requests.test(value)));
}

async function checkRecovery(page, context, steps) {
  const lookupPanel = page.locator("#lookup-numbering");
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  await context.route(browserGraph, async (route) => {
    await gate;
    await route.continue();
  }, { times: 1 });
  await context.addInitScript(() => {
    const send = Worker.prototype.postMessage;
    let halted = false;
    Worker.prototype.postMessage = function (message) {
      if (message.type === "build") window.reportGraphProgress = () => this.dispatchEvent(
        new MessageEvent("message", { data: { id: message.id, type: "progress" } })
      );
      if (!halted && message.type === "query" && message.params?.subblock === "7719990") {
        halted = true;
        window.lookupQueryWithheld = true;
        return;
      }
      return send.call(this, message);
    };
  });
  await page.clock.install();
  const lookupStart = Date.now();
  try {
    await Promise.all([
      context.waitForEvent("request", { predicate: (request) => browserGraph.test(request.url()), timeout }),
      page.goto(url, { waitUntil: "domcontentloaded" }),
    ]);
    const preview = page.locator("#range-preview");
    await preview.getByRole("heading", { name: "Example range connection" }).waitFor();
    assert.match(await preview.innerText(), /771-999[\s\S]*FRACTEL, LLC · 965H[\s\S]*689-999[\s\S]*does not identify the caller/);
    assert(await page.locator("#range-grid").isHidden());
    const start = page.getByRole("button", { name: "Investigate example 771-999-0716" });
    const { y, height } = await start.boundingBox();
    assert(y >= 0 && y + height <= page.viewportSize().height, "The example action is below the first screen");
    const { y: lastRangeY, height: lastRangeHeight } = await preview.getByRole("listitem").last().boundingBox();
    assert(lastRangeY >= 0 && lastRangeY + lastRangeHeight <= page.viewportSize().height, "The example route extends below the first screen");
    await tabTo(page, start);
    await page.keyboard.press("Enter");
    await checkAssignments(page);
    assert(await preview.isHidden());
    assert(await page.locator("#range-grid").isVisible());
    await lookupPanel.getByText("Loading the graph…", { exact: true }).waitFor();
    assert.equal(await lookupPanel.locator("[data-related-ranges] button").count(), 0);
    steps.push(`first screen preview and keyboard lookup with graph held (${Date.now() - lookupStart} ms)`);
    await page.clock.fastForward(25_000);
    await page.evaluate(() => window.reportGraphProgress());
    await page.clock.fastForward(10_000);
    await lookupPanel.getByText("Loading the graph…", { exact: true }).waitFor();
    steps.push("active transfer survived the startup deadline of the old version");
  } finally {
    release();
  }
  await page.waitForFunction(() => window.lookupQueryWithheld);
  await page.clock.fastForward(15_500);
  await lookupPanel.getByText("The graph could not load; the number check still works.", { exact: true }).waitFor();
  await checkAssignments(page);
  await page.getByRole("button", { name: "Copy review summary" }).click();
  const summaryField = page.getByRole("textbox", { name: "Review summary" });
  await summaryField.waitFor();
  const summary = await summaryField.inputValue();
  assert.match(summary, /FRACTEL, LLC/);
  assert.match(summary, /false-positive impact cannot be estimated/);
  assert.match(summary, /No related range was verified/);
  assert.doesNotMatch(summary, /689-999|771-999-0716/);
  assert(await summaryField.evaluate((node) => node === document.activeElement));
  steps.push("readable summary while both the graph and clipboard were unavailable");
  const retry = lookupPanel.getByRole("button", { name: "Retry graph" });
  await retry.focus();
  await page.keyboard.press("Enter");
  await checkHolders(page);
  assert.equal(await retry.isHidden(), true);
  assert(await openRange(page).evaluate((node) => node === document.activeElement));
  steps.push("stalled Cypher timed out; keyboard retry restored traversal");
  await checkHolderTraversal(page);
  steps.push("editable console reproduced the 689-999 hop");
  await openRange(page).click();
  await graphHeading(page, "771-999").waitFor();
  await relatedRange(page).click();
  await graphHeading(page, "689-999").waitFor();
  steps.push("graph hop");
}

async function checkColdRange(page, context, steps) {
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  await context.route(wasmBinary, async (route) => {
    await gate;
    await route.abort().catch(() => {});
  }, { times: 1 });
  await page.clock.install();
  const preview = page.locator('#head[data-range-state="preview"] h3');
  let snapshot;
  try {
    await page.goto(new URL("#range=283202&week=2026-10-23&budget=500", url).href, { waitUntil: "domcontentloaded" });
    await preview.getByText("283-202-xxxx", { exact: true }).waitFor();
    snapshot = await page.locator("#head").innerText();
    await page.locator("#graph-status").getByText("Snapshot details shown. Loading the live graph…").waitFor();
    assert.equal(await page.locator("#graph-numbering [data-numbering-query]:not([hidden])").count(), 0);
    assert.equal(await page.getByRole("link", { name: "Back to queue comparison" }).getAttribute("href"),
      "triage/#week=2026-10-23&budget=500");
    steps.push("range and return link available while WASM is blocked");
    await page.clock.fastForward(30_500);
    await page.getByRole("button", { name: "Retry range graph" }).waitFor();
    assert(await preview.isVisible());
  } finally {
    release();
  }
  await page.getByRole("button", { name: "Retry range graph" }).press("Enter");
  await graphHeading(page, "283-202").waitFor();
  assert.equal(await page.locator("#head").innerText(), snapshot);
  await page.locator("#ftc-graph canvas").first().waitFor();
  steps.push("timeout kept the preview; keyboard retry opened the live Relate graph");
}

async function run(browser, engine, profile, injected) {
  const mobile = profile === "mobile";
  const viewport = mobile ? { width: 375, height: 812 } : { width: 1440, height: 900 };
  const context = await browser.newContext({
    viewport, screen: viewport, deviceScaleFactor: mobile ? 2 : 1, hasTouch: mobile,
    // Firefox does not accept Playwright's isMobile option.
    ...(engine === "firefox" ? {} : { isMobile: mobile }),
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  page.setDefaultTimeout(timeout);
  const steps = [], console = [], pageErrors = [], requests = [], timings = [], requestFailures = [];
  page.on("console", (message) => {
    if (["error", "warning"].includes(message.type())) console.push(message.text());
  });
  page.on("pageerror", (error) => pageErrors.push(error.message));
  context.on("request", (request) => requests.push(request.url()));
  context.on("requestfailed", (request) => requestFailures.push({ url: request.url(), error: request.failure()?.errorText }));
  let failure;
  let releaseWorker;
  let initialMainTop;
  const mainTop = () => page.locator("main").evaluate((main) => main.offsetTop);
  try {
    const origin = new URL(url).origin;
    const foreign = (requestURL) => /^https?:$/.test(requestURL.protocol) && requestURL.origin !== origin;
    if (sameOriginOnly) await context.route(foreign, (route) => route.abort());
    await injected?.prepare(context, page);
    if (["walkthrough", "recovery"].includes(mode)) await context.addInitScript((allowed) => {
      Object.defineProperty(navigator, "clipboard", { value: {
        writeText: async (text) => {
          if (!allowed) throw new Error("Clipboard unavailable");
          window.reviewClipboard = text;
        },
      } });
    }, mode === "walkthrough");
    if (process.env.DROPNET_LIMIT_NETWORK === "1") await limitNetwork(context);
    if (mode === "walkthrough") {
      await checkWalkthrough(page, steps, timings);
    } else if (mode === "replay") {
      await checkReplay(page, steps);
    } else if (mode === "recovery") {
      await checkRecovery(page, context, steps);
    } else if (mode === "cold-range") {
      await checkColdRange(page, context, steps);
    } else {
      if (sameOriginOnly && !injected) {
        const workerGate = new Promise((resolve) => { releaseWorker = resolve; });
        await context.route(workerScript, async (route) => {
          await workerGate;
          await route.continue();
        });
      }
      await page.goto(url, { waitUntil: "domcontentloaded", timeout });
      if (releaseWorker) {
        await page.evaluate(() => document.fonts.ready.then(() => {}));
        initialMainTop = await mainTop();
        releaseWorker();
      }
      if (injected) await checkFailure(page, context, injected, requests);
      else if (mode === "review") await checkReview(page, context, steps);
      else if (mode === "study") await checkStudy(page, steps);
      else await checkPath(page, steps);
    }
    assert.deepEqual(pageErrors, []);
    if (!injected) assert.deepEqual(console, mode === "cold-range"
      ? console.filter((line) => /ERR_ABORTED|ERR_FAILED/.test(line)) : []);
    if (mode === "walkthrough") assert.deepEqual(requestFailures, []);
    if (["path", "walkthrough"].includes(mode)) {
      const published = /const PUBLISHED_PREDICTION_RESULT = "prediction\/result-2026-12-08\.json\?v=\d+";/.test(
        fs.readFileSync(path.join(__dirname, "../docs/app.js"), "utf8"));
      const resultRequests = requests.filter((request) => /\/prediction\/result-2026-12-08\.json(?:\?|$)/.test(request));
      if (published) assert(resultRequests.length > 0, "A published forward result was not requested");
      else assert.deepEqual(resultRequests, [], "An unpublished forward result was requested");
    }
    if (initialMainTop !== undefined) assert.equal(await mainTop(), initialMainTop, "Worker startup moved the page header");
    if (sameOriginOnly) assert.deepEqual(requests.filter((request) => foreign(new URL(request))), []);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 0);
  } catch (error) {
    failure = error.message;
    process.exitCode = 1;
  } finally {
    releaseWorker?.();
    await context.close();
  }
  return { engine, version: browser.version(), profile, steps, console, pageErrors,
    ...(mode === "replay" ? { requestFailures } : {}),
    ...(mode === "walkthrough" ? { timings, requestFailures, network: process.env.DROPNET_LIMIT_NETWORK === "1"
      ? "300 ms latency + shared 625000 decoded bytes/s response delivery" : "normal" } : {}),
    ...(failure ? { failure } : {}) };
}

async function main() {
  assert(["path", "review", "study", "failures", "recovery", "walkthrough", "replay", "cold-range"].includes(mode) && url,
    "Pass path|review|study|failures|recovery|walkthrough|replay|cold-range, a demo URL, and optional engine names.");
  assert(Number.isInteger(coldRuns) && coldRuns > 0, "DROPNET_COLD_RUNS must be a positive integer.");
  const binary = path.join(__dirname, "../docs/vendor/relate-wasm-1.0.1/relate_bg.wasm");
  const raw = fs.readFileSync(binary);
  assert(zlib.brotliDecompressSync(fs.readFileSync(binary + ".br")).equals(raw));
  assert(zlib.gunzipSync(fs.readFileSync(binary + ".gz")).equals(raw));
  for (const engine of engines.split(",")) {
    const browser = await playwright[engine].launch({ executablePath });
    try {
      const cases = mode === "failures" ? failures : { desktop: null, mobile: null };
      for (const [profile, injected] of Object.entries(cases)) {
        for (let attempt = 1; attempt <= coldRuns; attempt++) {
          const result = await run(browser, engine, injected ? "desktop" : profile, injected);
          process.stdout.write(JSON.stringify({ ...result, ...(injected ? { scenario: profile } : {}),
            ...(coldRuns > 1 ? { attempt } : {}) }) + "\n");
        }
      }
    } finally {
      await browser.close();
    }
  }
}

main().catch((error) => { process.stderr.write(String(error) + "\n"); process.exitCode = 1; });
