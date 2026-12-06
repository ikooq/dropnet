# Contributing to Dropnet

Welcome! Dropnet connects public FTC unwanted-call complaints with NANPA numbering assignments in a Relate graph. You can contribute to the Python app and CLI, improve the browser demo, add tests, report accessibility barriers, fix documentation, or help make the research reproducible. [Try the browser demo](https://ikooq.github.io/dropnet/) to see the investigation workflow before setting up Python.

## Find something to work on

1. Browse [open issues](https://github.com/ikooq/dropnet/issues), [good first issues](https://github.com/ikooq/dropnet/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22), or [help wanted](https://github.com/ikooq/dropnet/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22). The [contributor roadmap](CONTRIBUTOR_ROADMAP.md) lists other areas where help would be useful.
2. Check for a recent comment or open pull request before picking an issue. Leave a comment with the part you plan to tackle and any question that affects the scope. If someone is already working on it, ask whether there is a separate piece you can take.
3. Search for a similar issue before filing one. A bug report should include a small reproduction, expected and actual behavior, operating system, Python or browser version, and any redacted logs or screenshots. For a feature, describe the affected workflow, the problem, and how you would check that the change helps. Use the documentation form for a confusing page or outdated instruction.

## Set up the project

You need Git and Python 3.10 or newer. Fork the [repository](https://github.com/ikooq/dropnet), then clone your fork using the URL under **Code** on your fork page. Open a terminal in the cloned `dropnet` directory. The clone includes the 89 MB `data/ftc.rl` snapshot. The checks below use that file and require no API key or database server.

### Windows PowerShell

The following commands call the virtual environment directly, so they also work when script activation is disabled.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m dropnet serve
```

### macOS and Linux

If `venv` is unavailable on Debian or Ubuntu, install the `python3-venv` package for your Python version and retry.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m dropnet serve
```

Open [the local app](http://127.0.0.1:8000) and check `771-999-0716` in **Check a reported number**. The checked-in example shows FRACTEL as the holder of the six-digit prefix and ONVOY as the assignee of the 1,000-number block. The graph can take about 10 seconds to open on the first data request. See [Run locally](README.md#run-locally) for the rest of the walkthrough. Press Ctrl+C to stop the server, or leave it running and open a second terminal in the repository for checks.

## Run checks

Use the virtual environment's Python from the repository root. Run the tests before opening a pull request.

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

```sh
# macOS and Linux
.venv/bin/python -m pytest -q -rs
```

Run `python -m dropnet check-claims --graph --submission` when changing a research claim, and `python -m scripts.review_queue --check docs/triage/results.json` when changing the review-queue replay. Replace `python` with the virtual environment path above if the environment is inactive. CI runs pytest on Python 3.10 and 3.14, and checks the replay on 3.14. If you do not have the optional Relate CLI, some tests may skip. The `-rs` option shows why. [CI workflow](.github/workflows/ci.yml) · [Evidence and reproduction commands](docs/EVIDENCE.md)

Browser-demo changes live under [`docs/`](docs/). The [public demo workflow](.github/workflows/demo-health.yml) lists the Playwright checks. For a manual check, run `python -m http.server --bind 127.0.0.1 --directory docs 8000` from the repository root after stopping `dropnet serve`. Open the same loopback URL and try the changed workflow by keyboard and in a narrow window. Include the browser and viewport in your PR when they matter.

## Send a pull request

1. Create a topic branch in your fork clone, for example `docs/clarify-setup`, `fix/lookup-focus`, or `test/carrier-lookup`.
2. Keep commits focused. Use a short message that says what changed, such as `docs: explain first graph load`. Add or update tests when behavior changes. Update instructions or examples when users need to do something differently.
3. Push your branch to your fork and open a pull request against the project's `main` branch. Link the issue, describe the behavior someone can verify, list the checks you ran and their results, and include screenshots if they clarify a visual change. Use a draft PR if you want early feedback.
4. Watch the CI checks and respond to review. If a check did not run or a platform is untested, say so in the PR.

## Handle evidence and report vulnerabilities

- **Unverified complaints are never proof of fraud.** Caller ID can be spoofed, numbers can be ported, and a numbering assignment does not establish who made a call. A flagged range is a lead for manual investigation. Keep these distinctions in interfaces, tests, examples, and documentation.
- Use synthetic or redacted examples in bug reports. Keep credentials, private records, unpublished participant data, and personal details out of issues, PRs, screenshots, and commits.
- For research changes, record the data snapshot, time window, denominator, method, and reproduction command. Distinguish filing dates from call dates. Keep negative results and limitations visible, and consult the [evidence index](docs/EVIDENCE.md) before editing claims.
- Follow [the security policy](SECURITY.md) to report a vulnerability. Keep details out of public issues and PRs.
