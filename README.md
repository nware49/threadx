# threadx

Repurpose your latest Instagram reel into a single X + Threads post, run from inside Claude Code.

## How it runs

Inside a Claude Code session, type `/reel-to-posts`. The skill at `.claude/skills/reel-to-posts/SKILL.md` orchestrates:

1. `scripts/fetch_reel.py` pulls your most recent reel via the Instagram Graph API and transcribes the audio with Whisper.
2. Claude drafts a single ≤280-char post for X and Threads, then runs the `humanize` skill on it.
3. You approve the draft.
4. `scripts/post_to_x.py` and `scripts/post_to_threads.py` publish.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# fill in the values described below
```

### Instagram Graph API

Account `@nateware.md` must be a Professional (Business or Creator) account.

1. Create a Meta Developer app at developers.facebook.com and add the **Instagram** product.
2. Use "Instagram API with Instagram Login" — it does not require linking a Facebook Page.
3. Add scopes: `instagram_business_basic`.
4. Generate a long-lived user token; put it in `IG_ACCESS_TOKEN`.
5. Call `GET https://graph.instagram.com/v21.0/me?fields=id&access_token=<token>` to find your `IG_USER_ID`.

### OpenAI (Whisper)

Any API key with audio access. Goes in `OPENAI_API_KEY`.

### X API

1. developer.x.com → create an app with **Read and Write** permissions.
2. Generate consumer keys (`X_API_KEY`, `X_API_SECRET`) and user access tokens (`X_ACCESS_TOKEN`, `X_ACCESS_TOKEN_SECRET`).
3. Free tier allows 500 posts/month — plenty for this.

### Threads API

1. Same Meta Developer app, add the **Threads** product.
2. Scopes: `threads_basic`, `threads_content_publish`.
3. Generate a long-lived token → `THREADS_ACCESS_TOKEN`.
4. `GET https://graph.threads.net/v1.0/me?fields=id&access_token=<token>` → `THREADS_USER_ID`.

## Manual run (without Claude Code)

```bash
python scripts/fetch_reel.py                           # writes out/transcript.txt
# write your draft to out/draft.txt, then:
python scripts/post_to_x.py        --text-file out/draft.txt
python scripts/post_to_threads.py  --text-file out/draft.txt
```

## Humanize skill

The rewrite step expects a `humanize` skill installed in `~/.claude/skills/humanize/` or `.claude/skills/humanize/`. Without it, the orchestrator falls back to a manual humanization pass.
