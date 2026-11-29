// Run with Playwright installed: node tests/demo_browser.cjs path <url> firefox,webkit
// Run failure cases against the local docs server: node tests/demo_browser.cjs failures <url> chromium
const assert = require("node:assert/strict");
const playwright = require("playwright");

const [mode, url, engines = "chromium"] = process.argv.slice(2);
const executablePath = process.env.DROPNET_BROWSER_EXECUTABLE;
const sameOriginOnly = process.env.DROPNET_SAME_ORIGIN === "1";
const timeout = 25_000;
const fullPath = ["lookup", "holders", "range", "hop", "back", "carriers", "early", "forward test", "Cypher"];

async function checkNumber(page) {
  await page.locator("#num-in").fill("771-999-0716");
  await page.locator("#num-in").press("Enter");
  await page.locator("#num-status").getByText(/771-999-0716.*3 FTC reports/).waitFor();
}

async function checkHolders(page) {
  const lookup = page.locator("#lookup-numbering");
  await lookup.getByText(/FRACTEL, LLC.*965H/).waitFor();
  await lookup.getByText(/ONVOY, LLC/).waitFor();
  await lookup.getByText(/7 of 606 shown.*204 of 6,091 flagged ranges/).waitFor();
}

const openRange = (page) => page.getByRole("button", { name: "Open range 771-999 in graph", exact: true });
const graphHeading = (page, range) => page.locator("#head h3").getByText(range + "-xxxx", { exact: true });
const relatedRange = (page) => page.locator("#graph-numbering").getByRole("button", { name: "689-999", exact: true });

async function checkPath(page, steps) {
  await checkNumber(page);
  steps.push("lookup");
  await checkHolders(page);
  steps.push("holders");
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
  const carrier = page.locator("#carrier-ranking tbody tr").filter({ hasText: "FRACTEL, LLC" });
  await carrier.scrollIntoViewIfNeeded();
  assert.match(await carrier.innerText(), /606/);
  steps.push("carriers");
  await page.goto(new URL("#early", url).href);
  await page.locator("#early-story").getByText(/323/).waitFor();
  steps.push("early");
  await page.goto(new URL("#prereg", url).href);
  await page.locator("#prereg").getByText("A prediction made before the data existed").waitFor();
  assert.equal(await page.locator("#prereg-tests li").count(), 3);
  steps.push("forward test");
  await page.locator("#q-text").fill("MATCH (b:Block) RETURN count(b) AS ranges");
  await page.locator("#q-go").click();
  await page.locator("#q-out td").getByText("204", { exact: true }).waitFor();
  steps.push("Cypher");
  assert.deepEqual(steps, fullPath);
}

const wasmModule = /\/vendor\/relate-wasm-1\.0\.1\/relate\.js(?:\?|$)/;
const wasmBinary = /\/vendor\/relate-wasm-1\.0\.1\/relate_bg\.wasm(?:\?|$)/;
const viewerScript = /\/vendor\/cytoscape-3\.30\.2\/cytoscape\.min\.js(?:\?|$)/;
const workerScript = /\/graph-worker\.js(?:\?|$)/;

const failures = {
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
  "Worker never replies": {
    prepare: async (context, page) => {
      await context.route(workerScript, (route) => route.fulfill({
        contentType: "text/javascript", body: "self.onmessage = () => {};",
      }));
      await page.clock.install();
    },
    requests: workerScript,
    afterLookup: async (page) => {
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
    assert.equal(await page.getByText("Loading the graph…", { exact: true }).count(), 0);
  }
  await checkNumber(page);
  if (injected.requests) assert(requests.some((value) => injected.requests.test(value)));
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
  const steps = [], console = [], pageErrors = [], requests = [];
  page.on("console", (message) => {
    if (["error", "warning"].includes(message.type())) console.push(message.text());
  });
  page.on("pageerror", (error) => pageErrors.push(error.message));
  context.on("request", (request) => requests.push(request.url()));
  let failure;
  let releaseWorker;
  let initialMainTop;
  const mainTop = () => page.locator("main").evaluate((main) => main.offsetTop);
  try {
    const origin = new URL(url).origin;
    const foreign = (requestURL) => /^https?:$/.test(requestURL.protocol) && requestURL.origin !== origin;
    if (sameOriginOnly) await context.route(foreign, (route) => route.abort());
    await injected?.prepare(context, page);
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
    else await checkPath(page, steps);
    assert.deepEqual(pageErrors, []);
    if (!injected) assert.deepEqual(console, []);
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
  return { engine, version: browser.version(), profile, steps, console, pageErrors, ...(failure ? { failure } : {}) };
}

async function main() {
  assert(["path", "failures"].includes(mode) && url, "Pass path|failures, a demo URL, and optional engine names.");
  for (const engine of engines.split(",")) {
    const browser = await playwright[engine].launch({ executablePath });
    try {
      const cases = mode === "path" ? { desktop: null, mobile: null } : failures;
      for (const [profile, injected] of Object.entries(cases)) {
        const result = await run(browser, engine, injected ? "desktop" : profile, injected);
        process.stdout.write(JSON.stringify({ ...result, ...(injected ? { scenario: profile } : {}) }) + "\n");
      }
    } finally {
      await browser.close();
    }
  }
}

main().catch((error) => { process.stderr.write(String(error) + "\n"); process.exitCode = 1; });
