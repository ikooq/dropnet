// One in-memory Relate database, created and used only on this worker.
const WASM_URL = new URL("./vendor/relate-wasm-1.0.1/relate.js", import.meta.url).href;
const WASM_BINARY = new URL("relate_bg.wasm", WASM_URL);
let db;

async function readAsset(url, progress, fallbackUrl) {
  let response = await fetch(url, { priority: "high" });
  if (response.status === 404 && fallbackUrl) response = await fetch(fallbackUrl, { priority: "high" });
  if (!response.ok) throw new Error(`Graph asset request failed: ${response.status}`);
  progress();
  if (!response.body || typeof TransformStream !== "function") return response;
  const body = response.body.pipeThrough(new TransformStream({
    transform(chunk, controller) {
      progress();
      controller.enqueue(chunk);
    },
  }));
  return new Response(body, { headers: { "Content-Type": response.headers.get("Content-Type") || "" } });
}

async function compileWasm(response) {
  if (typeof WebAssembly.compileStreaming === "function" &&
      response.headers.get("Content-Type") === "application/wasm") return WebAssembly.compileStreaming(response);
  return WebAssembly.compile(await response.arrayBuffer());
}

async function loadWasm(progress) {
  for (const [format, extension] of [["brotli", "br"], ["gzip", "gz"]]) {
    try {
      const decoder = new DecompressionStream(format);
      const compressed = new URL(`relate_bg.wasm.${extension}`, WASM_URL);
      const response = await readAsset(compressed, progress);
      if (!response.body) continue;
      // Static hosts may serve compressed files as ordinary bytes. Set the MIME after decoding.
      return await compileWasm(new Response(response.body.pipeThrough(decoder),
        { headers: { "Content-Type": "application/wasm" } }));
    } catch {
      // Older browsers and hosts that cannot serve this encoding can use the next asset.
    }
  }
  return compileWasm(await readAsset(WASM_BINARY, progress));
}

function q(cypher, params) {
  const result = JSON.parse(db.execute(cypher, params ? JSON.stringify(params) : null));
  if (result.error) throw new Error(result.error);
  return result.rows;
}

function loadNumbering(data) {
  const { holders, subblocks } = data.numbering;
  const carriers = [...new Map([...holders, ...subblocks].map((row) => [row.ocn, row])).values()];
  const groups = [...new Set(carriers.map((row) => row.carrier))];
  q("UNWIND $groups AS name CREATE (:CarrierGroup {name: name})", { groups });
  q(`UNWIND $carriers AS c MATCH (g:CarrierGroup {name: c.carrier})
     CREATE (:Carrier {ocn: c.ocn})-[:PART_OF]->(g)`, { carriers });
  q(`UNWIND $holders AS h MATCH (b:Block {npa_nxx: h.block}), (c:Carrier {ocn: h.ocn})
     CREATE (b)-[:HELD_BY]->(c)`, { holders });
  q(`UNWIND $subblocks AS s MATCH (b:Block {npa_nxx: s.block}), (c:Carrier {ocn: s.ocn})
     CREATE (sub:SubBlock {id: s.subblock})-[:PART_OF]->(b), (sub)-[:ASSIGNED_TO]->(c)
     WITH sub, b MATCH (n:Number)-[:IN_BLOCK]->(b) WHERE n.number STARTS WITH sub.id
     CREATE (n)-[:IN_SUBBLOCK]->(sub)`, { subblocks });
}

function loadGraph(data) {
  const t0 = performance.now();
  // Matching a node by property per row costs ~0.5 ms in WASM (11 s for 26k edges). Instead every node gets an
  // index, the nodes are collected into lists once, and edges pick their endpoints with xs[i] — ~1 s in total.
  const states = [], subjects = [], si = {}, ti = {}, eS = [], eT = [];
  let k = 0;
  const pools = data.pools.map(({ nums, ...p }) => ({ ...p, nums: nums.map((n) => {
    const i = k++;
    for (const [s, c] of Object.entries(n.states)) { if (!(s in si)) { si[s] = states.length; states.push(s); } eS.push([i, si[s], c]); }
    for (const [s, c] of Object.entries(n.subjects)) { if (!(s in ti)) { ti[s] = subjects.length; subjects.push(s); } eT.push([i, ti[s], c]); }
    return { number: n.number, reports: n.reports, verdict: n.verdict, i };
  }) }));
  q(`UNWIND range(0, size($s) - 1) AS i CREATE (:State {name: $s[i], idx: i})`, { s: states });
  q(`UNWIND range(0, size($s) - 1) AS i CREATE (:Subject {code: $s[i], idx: i})`, { s: subjects });
  q(`UNWIND $pools AS p
     CREATE (b:Block {npa_nxx: p.block})
     CREATE (c:Pool {id: p.id, numbers: p.numbers, reports: p.reports, all_reports: p.all_reports, states: p.states, toll_free: p.toll_free,
                     first_day: p.first_day, last_day: p.last_day, subjects: p.subjects})-[:USES_BLOCK]->(b)
     WITH b, p UNWIND p.nums AS n
     CREATE (:Number {number: n.number, reports: n.reports, verdict: n.verdict, idx: n.i})-[:IN_BLOCK]->(b)`, { pools });
  for (const [label, rel, edges] of [["State", "CALLED_INTO", eS], ["Subject", "ABOUT", eT]]) {
    q(`MATCH (x:Number) WITH x ORDER BY x.idx WITH collect(x) AS xs
       MATCH (s:${label}) WITH xs, s ORDER BY s.idx WITH xs, collect(s) AS ss
       UNWIND $e AS e WITH xs[e[0]] AS x, ss[e[1]] AS s, e[2] AS c CREATE (x)-[:${rel} {reports: c}]->(s)`, { e: edges });
  }
  loadNumbering(data);
  const nodes = q("MATCH (n) RETURN count(n) AS nodes")[0].nodes;
  const rels = q("MATCH ()-[r]->() RETURN count(r) AS rels")[0].rels;
  const ms = Math.round(performance.now() - t0);
  return { nodes, rels, ms };
}

self.addEventListener("message", async ({ data: { id, type, url, fallbackUrl, cypher, params } }) => {
  try {
    let value;
    if (type === "build") {
      let lastProgress = -Infinity;
      const progress = () => {
        const now = performance.now();
        if (now - lastProgress < 750) return;
        lastProgress = now;
        self.postMessage({ id, type: "progress" });
      };
      const snapshot = readAsset(url, progress, fallbackUrl).then((response) => response.json()).then((data) => {
        const { pools, numbering, ...metadata } = data;
        const rangeHeaders = Object.fromEntries(pools.map((p) => [p.block, {
          numbers: p.numbers, reports: p.reports, all_reports: p.all_reports, states: p.states,
          f: p.first_day, l: p.last_day,
        }]));
        const rangeHolders = Object.fromEntries(numbering.holders.map((h) => [h.block, { holder: h.carrier, ocn: h.ocn }]));
        const rangeFlags = Object.fromEntries(pools.filter((p) => p.flag_day).map((p) => [p.block, {
          flag_day: p.flag_day,
          numbers_first_seen_after_flag: p.numbers_first_seen_after_flag,
          all_numbers: p.all_numbers,
        }]));
        self.postMessage({ type: "metadata", metadata: {
          ...metadata, rangeFlags, rangeHeaders, rangeHolders,
          sliceRangeCount: pools.length, flaggedTotalsByOcn: numbering.flagged_totals_by_ocn,
        } });
        return { pools, numbering };
      });
      // Compile the binary alongside the import of the browser bindings and the snapshot download.
      const engine = Promise.all([import(WASM_URL), loadWasm(progress)]).then(async ([{ default: init, RelateDb }, module]) => {
        await init({ module_or_path: module });
        return new RelateDb();
      });
      // Send the snapshot's non-graph content even if Relate itself fails to start.
      const [data, graph] = await Promise.allSettled([snapshot, engine]);
      if (data.status === "rejected") throw data.reason;
      if (graph.status === "rejected") throw graph.reason;
      db = graph.value;
      value = loadGraph(data.value);
    } else if (type === "query" && db) {
      value = q(cypher, params);
    } else {
      throw new Error("The graph is not ready.");
    }
    self.postMessage({ id, value });
  } catch (error) {
    self.postMessage({ id, error: error.message });
  }
});
