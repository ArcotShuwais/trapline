# TrapLine stage demo (5 minutes)

Start the app before the demo, not during it:

```bash
./scripts/dev.sh            # API on 8000, dashboard on 3000
./scripts/seed.sh --reset   # three synthetic cases, no manual clicking
```

Open `http://localhost:3000` in the browser. All data is fake. Say that first.

The web agent is off by default. To show it, start with `TRAPLINE_WEB_AGENT=1
./scripts/dev.sh`. If the browser is not installed on the demo machine, skip step 6
and say so.

## Step by step

| # | Screen | What you click | What you say (one line) |
|---|--------|----------------|-------------------------|
| 1 | Cases | Nothing yet | "Three synthetic cases are already open. Real numbers are never used." |
| 2 | CASE, `TN-CYB-2026-0142` | Scroll the transcript | "The suspect gave a UPI and a link. Each one is tagged by how sure we are." |
| 3 | Same screen | Point at the evidence chips | "Observed means seen word for word. Unverified claim means the suspect hedged. AI inference means we guessed, and we say so." |
| 4 | Same screen | Press **Pause**, then **Resume** | "A reply stops the moment the officer takes control. No reply leaves without approval." |
| 5 | MAP | Click a violet line on the map, or its row | "One exact shared handle is strength 0.50. Similar wording only is 0.28. Neither is proof of the same person." |
| 6 | WEB | Choose **Shop B - chat widget**, press **Start a run** | "The agent opens the page, finds the chat by itself, sends the opener and reads the answer." |
| 6b | WEB | Choose **Fixture - CAPTCHA**, press **Start a run** | "It stops. TrapLine never solves a CAPTCHA. A person must look at the shop." |
| 7 | FILES | Press **PDF case file**, then **Verify** | "The file carries a SHA-256 seal. Verify re-hashes it and shows pass." |
| 8 | LIVE | Show the five stage cells | "The chat walks five stages: hook, stall, feign a payment issue, ask for the handle, cool down." |
| 9 | Close | Back to Cases | "All of this ran offline, with no paid service and no real account." |

## If time runs short

Do steps 1, 2, 5, 6 and 7. They show the evidence, the link map, the agent and the
sealed export.

## Lines to keep ready

- "The model is a mock by default. A small model can be plugged in, but the demo
  never needs one."
- "70 percent of the work is rules and regex, so the cost per case is near zero."
- "Every message is capped at 30 words and the model sees 6 messages, not the whole
  chat."
- "The officer approves the scope first. Until then the backend rejects every reply."

## What can go wrong

- **Port 3000 busy**: `./scripts/dev.sh` stops. Close the other app, run again.
- **No cases**: run `./scripts/seed.sh --reset`, then press **Refresh**.
- **Web agent says it is off**: start with `TRAPLINE_WEB_AGENT=1 ./scripts/dev.sh`.
- **Web agent says no browser**: run `python -m playwright install chromium` once.
