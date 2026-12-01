# Share Dropnet

These are suggested launch messages, not a record of past posts. Tailor them to each community's rules and publish only where the project is relevant. Do not mass-post or arrange artificial GitHub stars.

## Short GitHub / developer community introduction

**Dropnet: investigate unwanted-call patterns in a graph, right in your browser**

I built Dropnet to explore 296,273 FTC unwanted-call complaint records alongside NANPA phone-number assignments. Most reported numbers appear only once, so the tool helps analysts inspect six-digit ranges, follow NANPA-listed holders, and review related ranges in an embedded Relate graph.

There's a no-install WebAssembly demo, a Python version for the full dataset, MCP tools for agents, and a reproducible evidence index. The evaluation compares a number-only baseline against range-based rules and also includes a simple range-ranking baseline that performs slightly better than my own ranking.

Try the example number: https://ikooq.github.io/dropnet/#n=7719990716

Source and methodology: https://github.com/ikooq/dropnet

This is a research and triage tool, **not a scam verdict or call blocker**. Feedback on the interface, methodology and limitations is welcome.

## Short social post

I built **Dropnet**: an open-source way to investigate unwanted-call patterns using FTC complaints, NANPA assignments and a Relate graph running in the browser.

🔎 Try a number: https://ikooq.github.io/dropnet/#n=7719990716

📊 Reproducible evaluation, including honest baseline comparisons and known limitations: https://github.com/ikooq/dropnet

Unverified complaints ≠ proof of fraud. Built for manual investigation, not automated blocking.

## One-minute product pitch

A caller ID tells you about one reported number; a graph can show how it relates to other reports. Dropnet joins FTC complaint records to number ranges and NANPA-listed holders so an analyst can move from one number to a range, see related flagged ranges, and inspect the supporting evidence. It runs as a no-install WebAssembly demo and as a local Python tool with MCP access. The project publishes its tests and notes when a simpler baseline performs better. Its results are leads for human review, not proof of wrongdoing.

## Screenshots and media

- Main number-lookup view: `docs/img/app-lookup.png`
- Graph exploration view: `docs/img/app-graph.png`
- Existing animation: `docs/img/demo.gif`
- Architecture: `docs/img/architecture.svg`
- Recording script: `docs/demo-script.md`

Before a public launch, record a short real screen capture and replace any video placeholder only after the video URL exists. Verify all screenshots, numbers, and claims against the latest demo and [evidence index](EVIDENCE.md).

## Where feedback is useful

- **Relate / graph communities:** Cypher graph modeling, inspectable relationships, local vs browser use.
- **Open-data / civic-tech communities:** methodology, provenance, bias, uncertainty and reproducibility.
- **Python developers:** setup friction, packaging, CLI, tests, MCP integration.
- **Security researchers:** use only as exploratory lead generation; ask for caveats, not identification of real callers.

Ask for reviews or bug reports naturally. If people find the work valuable, they can choose to star the repository.
