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

## Live Telegram test (5 minutes, needs a phone)

The demo runs without Telegram. Do this only after the main demo, and only when a
bot token is saved.

1. **Save the token.** In Freebuff: Settings -> Project settings -> Secrets. Name it
   `TELEGRAM_BOT_TOKEN`. Value: the token from @BotFather in Telegram. Then start the
   app again with `./scripts/dev.sh` in a shell that has the same setting.
2. **Check the token.** Run:

   ```bash
   python scripts/telegram_test.py check
   ```

   It asks Telegram who the bot is. You see the bot name and `@username`, or the
   exact error with the next step. A wrong or revoked token says so in one line.
3. **Turn the reader on.** Open the app, go to **Cases**, and press **Check Telegram**
   in the *Platform connections* panel. The row must say **Connected as @your_bot**.
   The reader then starts and reads new messages. No public URL and no webhook are
   needed; the bot uses long polling.
4. **Find the chat id.** Send any message to your bot from the phone, then open
   `https://api.telegram.org/bot<your token>/getUpdates` in a browser and read
   `message.chat.id`. That number is the chat id. For a group, the id starts with a
   minus sign; copy it as it is.
5. **Link the chat id to a case.** Run:

   ```bash
   python scripts/telegram_test.py link --chat-id 123456789
   ```

   The script makes one case called *Telegram live test*, approves the scope, adds a
   `telegram` account with that chat id, and starts the chat. It prints the case
   number. Run it again with another chat id to add a second account.
6. **Send the test message.** From the same chat, send:
   `Pay 5000 to demo.test@okaxis or open demo-check.top`
   The decoy reply comes back to the phone in a few seconds.
7. **Show the proof.** Run:

   ```bash
   python scripts/telegram_test.py watch
   ```

   It prints each new message, or says what is missing. Then open the case on the
   **Cases** screen: the transcript, the evidence chips and the map hold the same
   data as the seeded cases.

If the row on the Cases screen says the token is rejected, save the token again and
press **Check Telegram**. If the script says no suspect message arrived, send it from
the linked chat id, not from another chat.

## What can go wrong

- **Port 3000 busy**: `./scripts/dev.sh` stops. Close the other app, run again.
- **No cases**: run `./scripts/seed.sh --reset`, then press **Refresh**.
- **Web agent says it is off**: start with `TRAPLINE_WEB_AGENT=1 ./scripts/dev.sh`.
- **Web agent says no browser**: run `python -m playwright install chromium` once.
