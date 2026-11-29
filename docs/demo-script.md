# Dropnet: demo video script (about 1:50, under 2:00)

You record this yourself: your screen, your voice, your editing. The contest rules require the video to be the
entrant's own work. The voice-over below is about 240 words, so it fits in under two minutes at a calm pace.

## Before you record

- Everything is in the browser demo: `https://ikooq.github.io/dropnet/`. No local server is needed. Open it once
  before recording so the graph is cached (it loads in about 2 seconds).
- Optional, for the 4-second agent cut at 1:30: in a terminal in the repository folder, with the virtual environment
  active (or after the `claude mcp add` step in the README), start `claude` once and allow the `dropnet` MCP server.
- Screen at 1920×1080, browser zoom at 110%, notifications off. A free recorder is enough (OBS Studio, or Win+Alt+R
  on Windows, or Shift+Cmd+5 on macOS).
- Check every number on screen against `data/ftc/eval.json` before you publish.

## Shots and voice-over

| Time | Shot (what you click) | Voice-over |
|---|---|---|
| 0:00–0:12 | Browser demo, top of the page. | "People reported almost three hundred thousand unwanted calls to the FTC in five weeks. Ninety-two percent of the numbers were reported only once. A list of numbers is always one step behind." |
| 0:12–0:30 | Type `771-999-0716`, press **Check**. The 10,000-number grid lights up; the result says "Flagged on Oct 16; 47 of 53 numbers were first reported after that day". | "So Dropnet looks at the range: the first six digits. This number was reported three times. Its range has fifty-three reported numbers. A list of single numbers never sees that." |
| 0:30–0:52 | Scroll to **The range was known before its numbers were**. Point at the flag day, then the red bars. | "Range 365-826 was flagged on October nineteenth. In the next three weeks, three hundred twenty-three new numbers from it showed up in complaints. On later complaints, numbers alone matched 4.3 percent. Adding ranges: 14.3. Even a simple range ranking does as well; the value is in what the graph shows next." |
| 0:52–1:18 | Browser demo. Scroll to **Who holds flagged ranges** and point at the "Flagged per 100" column. Scroll back up to the result for `771-999-0716`: show the two cards (prefix holder FRACTEL, 1,000-block assignee ONVOY), click **Open range 771-999 in graph**, then **689-999** under **Flagged ranges sharing OCN 965H: 7 of 606 shown**. | "Here the graph matters. Relate links each range to the carrier that holds it in the national numbering records. A few small carriers hold over twenty flagged ranges per hundred; the big wireless carriers, about one. From one number, the graph walks to its holder, and on to other flagged ranges that holder has. The demo shows seven; the full list is one click away." |
| 1:18–1:40 | Still in the browser demo: open **The Cypher behind this** under the result and hold on the query. Optional: a 4-second cut to the terminal, `claude` answering `Is 771-999-0716 a scam?` with the `assess_number` tool. | "That walk is real Cypher, running in Relate inside your browser. The same graph sits behind an MCP server, so an agent like Claude gets the same evidence and the same caution: a holder issued the number; it is not the caller." |
| 1:40–1:50 | Back to the browser demo, the GitHub link visible. | "Complaints are unverified and caller IDs can be faked, so Dropnet ranks leads for a person to check. It never blocks anything. Dropnet, on Relate." |

## After recording

- Trim to under 2:00 and add captions (the voice-over text above).
- Upload it so judges can watch without signing in (YouTube unlisted or Vimeo), and put the link in the submission.
- If you use music, it must be licensed for this use or your own.
