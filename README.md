# threadx

Repurpose your Instagram reels into X + Threads posts. Two ways to run it:

- **Automated** (recommended): GitHub Actions polls every 15 min for new reels, drafts a post with Claude (humanizer skill applied), DMs you on Telegram, publishes after you reply.
- **Manual**: `/reel-to-posts` slash command inside Claude Code for one-off runs.

The same Python helpers back both flows.

---

## Automated workflow (GitHub Actions + Telegram)

```
cron (15m) → check IG → new reel?
                          │
                          ▼
                   transcribe (Whisper)
                          │
                          ▼
              draft (Claude + humanizer skill)
                          │
                          ▼
            DM you on Telegram with the draft
                          │
                ┌─────────┴────────┐
                ▼                  ▼
       you reply (next 15m)   no reply? stays queued
                │
   ┌────────────┼────────────────────────┐
   ▼            ▼                        ▼
"yes" → publish "no" → drop      <text> → publish your text instead
draft as-is                       (any other reply)
```

**Reply grammar** — you must use Telegram's "Reply" feature on the draft message so the bot knows which queued post your reply targets:

| Reply | Effect |
|---|---|
| `yes` / `y` | Publish Claude's draft verbatim to X + Threads |
| `no` / `n`  | Skip this reel, drop from the queue |
| anything else | Publish your text verbatim (≤ 280 chars). Use this when you want to write the post yourself. |

State (last seen reel IDs, pending queue, last processed Telegram update) lives in `state/queue.json`, committed back to the repo by the Action so it survives across runs.

### First-time setup

#### 1. Local dev (optional, for testing)

```bash
pip install -r requirements.txt
cp .env.example .env
# fill in values
python scripts/repurpose.py   # one tick from your machine
```

#### 2. Telegram bot (@BotFather walkthrough)

1. In Telegram, message [@BotFather](https://t.me/BotFather) and send `/newbot`.
2. Pick a display name and a username (must end in `bot`, e.g. `nateware_repurpose_bot`).
3. BotFather replies with a **token** like `1234567890:AAH...`. That's your `TELEGRAM_BOT_TOKEN`.
4. Open a chat with your new bot and send it any message (just `hi`). The bot can't message you first.
5. Find your chat ID:
   ```bash
   curl -s "https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates" | python -m json.tool
   ```
   Look for `"chat": {"id": 123456789, …}`. That number is your `TELEGRAM_CHAT_ID`.
6. (Optional) Send `/setprivacy` to BotFather and set your bot to "Disable" so it sees all messages — only matters if you also add it to a group.

#### 3. API credentials

See [API setup details](#api-setup) below for IG, OpenAI, Anthropic, X, and Threads.

#### 4. Add secrets to GitHub Actions

In your repo: **Settings → Secrets and variables → Actions → New repository secret**. Add all of these:

```
IG_USER_ID
IG_ACCESS_TOKEN
OPENAI_API_KEY
ANTHROPIC_API_KEY
X_API_KEY
X_API_SECRET
X_ACCESS_TOKEN
X_ACCESS_TOKEN_SECRET
THREADS_USER_ID
THREADS_ACCESS_TOKEN
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID
```

#### 5. Allow Actions to commit state

**Settings → Actions → General → Workflow permissions → Read and write permissions**.

#### 6. Trigger the first run

Either wait for the next 15-min cron, or go to **Actions → repurpose-reel → Run workflow** to trigger manually.

The very first run **bookmarks your current latest reel without enqueueing it**. Reels you post after that get processed automatically.

---

## Daily content engine (gather → create → polish → post)

The reel flow above is *reactive* — it waits for you to post a reel. The
content engine is *proactive*: it manufactures an original X + Threads post
every day, from scratch, on a schedule. Same publishers, same Telegram approval
gate, same humanizer voice.

```
cron (~20m) → process Telegram replies (publish / skip / replace)
                          │
              once/day, at/after POST_HOUR_UTC:
                          ▼
   GATHER   pull fresh RSS items (content/sources.json) + your pillars
                          │
                          ▼
   CREATE   Claude writes several distinct original candidates
                          │
                          ▼
   POLISH   second Claude pass: humanize, tighten, enforce 280 chars
                          │
                          ▼
   POST     DM you the draft on Telegram → publish on your reply
            (or AUTO_PUBLISH=1 to skip approval and post immediately)
```

### The four stages

| Stage | File | What it does |
|---|---|---|
| Gather | `scripts/gather.py` | Reads `content/sources.json` (RSS feeds + lookback window) and `content/pillars.md` (your voice/themes). Returns fresh seeds. |
| Create | `scripts/create.py` | Claude turns seeds + pillars into several distinct candidate posts, avoiding your recent posts. |
| Polish | `scripts/polish.py` | Second Claude pass with the humanizer skill: cuts to one idea, enforces ≤ 280 chars, makes it sound typed-not-drafted. |
| Post | `scripts/engine.py` | Orchestrates the above, queues the draft, DMs you, and publishes to X + Threads on approval. |

### Configure it

1. **Edit `content/pillars.md`** — this is the brief Claude writes from. Vague
   pillars produce vague posts; be specific about voice, themes, and hard nos.
2. **Edit `content/sources.json`** — the RSS feeds to gather from, how many
   items per feed, and how far back to look. The defaults are placeholders.
3. **Set the knobs** (optional) — `POST_HOUR_UTC` (when to generate, default
   14:00 UTC), `DAILY_DRAFTS` (posts per day, default 1), `AUTO_PUBLISH`
   (`1` skips the Telegram approval gate). See `.env.example`.

State lives in `state/engine.json` (separate from the reel queue): the Telegram
cursor, the last date it generated, the pending drafts, and a rolling log of
recent posts used to keep it from repeating itself.

### Three ways to perpetuate it

Pick whichever matches where you run things — all three call `scripts/engine.py`:

- **GitHub Actions** — `.github/workflows/content-engine.yml`. Cron every 20 min,
  commits state back to the repo. Add the same secrets as the reel flow (minus
  the IG ones, plus nothing new), and the optional knobs as repo **Variables**.
- **GitLab CI** — `.gitlab-ci.yml`. Define the job here, then create a **pipeline
  schedule** in GitLab (CI/CD → Schedules). Needs a `CI_PUSH_TOKEN` project
  access token (`write_repository` scope) so it can commit state back.
- **System cron** — `cron/content-engine.crontab` + `cron/run.sh` for a box you
  own. Edit the absolute path, then `crontab cron/content-engine.crontab`.

> The first generating run will queue a draft once the clock passes
> `POST_HOUR_UTC`; before that, ticks only process replies. Trigger a run
> manually (Actions → content-engine → Run workflow, or `python scripts/engine.py`)
> to test end-to-end.

### Try it locally

```bash
pip install -r requirements.txt
cp .env.example .env            # fill in values
python scripts/gather.py        # preview today's gathered material
python scripts/create.py        # see the candidate posts Claude writes
python scripts/engine.py        # one full tick (generates if past POST_HOUR_UTC)
```

---

## Manual workflow (Claude Code slash command)

Inside a Claude Code session, type `/reel-to-posts`. The skill at `.claude/skills/reel-to-posts/SKILL.md` orchestrates fetch → transcribe → draft (with the humanizer skill) → approve → publish, all interactively.

Or run the helpers directly:

```bash
python scripts/fetch_reel.py                          # writes out/transcript.txt
# write your draft to out/draft.txt, then:
python scripts/post_to_x.py       --text-file out/draft.txt
python scripts/post_to_threads.py --text-file out/draft.txt
```

---

## API setup

### Instagram Graph API

Account `@nateware.md` must be a Professional (Business or Creator) account.

1. Create a Meta Developer app at [developers.facebook.com](https://developers.facebook.com) and add the **Instagram** product.
2. Use "Instagram API with Instagram Login" — it does not require linking a Facebook Page.
3. Scope: `instagram_business_basic`.
4. Generate a long-lived user token → `IG_ACCESS_TOKEN`.
5. `GET https://graph.instagram.com/v21.0/me?fields=id&access_token=<token>` → `IG_USER_ID`.

### OpenAI (Whisper)

Any API key with audio access. Goes in `OPENAI_API_KEY`.

### Anthropic (Claude)

API key from [console.anthropic.com](https://console.anthropic.com) → `ANTHROPIC_API_KEY`. The drafter uses Claude Opus 4.7 with adaptive thinking and prompt-caches the humanizer skill so repeat runs are cheap.

### X API

1. [developer.x.com](https://developer.x.com) → create an app with **Read and Write** permissions.
2. Generate consumer keys (`X_API_KEY`, `X_API_SECRET`) and user access tokens (`X_ACCESS_TOKEN`, `X_ACCESS_TOKEN_SECRET`).
3. Free tier allows 500 posts/month.

### Threads API

1. Same Meta Developer app, add the **Threads** product.
2. Scopes: `threads_basic`, `threads_content_publish`.
3. Long-lived token → `THREADS_ACCESS_TOKEN`.
4. `GET https://graph.threads.net/v1.0/me?fields=id&access_token=<token>` → `THREADS_USER_ID`.

---

## Files

```
.claude/skills/
  reel-to-posts/SKILL.md       Manual interactive workflow (Claude Code)
  humanizer/SKILL.md           Voice/style guide — used as Claude system prompt
.github/workflows/
  repurpose-reel.yml           Reel flow: cron + commit-back state
  content-engine.yml           Daily engine: cron + commit-back state
.gitlab-ci.yml                 Daily engine job for GitLab pipeline schedules
cron/
  run.sh                       Self-hosted cron entrypoint for the engine
  content-engine.crontab       Crontab fragment (edit the path, then install)
content/
  pillars.md                   Your voice/themes — the brief Claude writes from
  sources.json                 RSS feeds + lookback window for the gather step
scripts/
  repurpose.py                 Reel orchestrator: queue + replies + new reels
  engine.py                    Daily orchestrator: gather → create → polish → post
  gather.py                    Gather step: RSS feeds + pillars
  create.py                    Create step: Claude writes original candidates
  polish.py                    Polish step: humanize + enforce 280 chars
  draft.py                     Reel drafter (humanizer cached as system prompt)
  telegram.py                  send_message + get_updates wrapper
  fetch_reel.py                IG Graph API + Whisper
  post_to_x.py                 X v2 publisher (importable + CLI)
  post_to_threads.py           Threads Graph API publisher (importable + CLI)
state/
  queue.json                   Reel flow: bookmark + pending + Telegram cursor
  engine.json                  Daily engine: last run date + pending + recent posts
```

## Resetting

To re-bootstrap (next run will mark current reels as seen and not enqueue them), edit `state/queue.json` and set `"bootstrapped": false` and `"processed_reel_ids": []`. To force a re-run on the current latest reel, just remove its ID from `processed_reel_ids` and clear it from `pending`.
