---
name: reel-to-posts
description: Fetches the most recent Instagram reel from @nateware.md, transcribes it, rewrites the script as a single post for X and Threads (humanized), then publishes to both platforms after user approval. Use when the user asks to "repurpose my latest reel", "turn my reel into a post", or invokes /reel-to-posts.
---

# Reel → X + Threads workflow

Run these steps in order. Do not skip approval (step 4) — posting is hard to undo.

## 1. Fetch + transcribe the latest reel

Run from the repo root:

```bash
python scripts/fetch_reel.py
```

This:
- Calls the Instagram Graph API to find the most recent reel for the configured IG user
- Downloads the video
- Transcribes the audio with OpenAI Whisper
- Writes the transcript to `out/transcript.txt` and metadata (caption, permalink, timestamp) to `out/reel.json`
- Prints the transcript to stdout

If it fails with a missing-env error, tell the user which env var is missing (see `.env.example`) and stop.

## 2. Read the transcript and caption

Read `out/transcript.txt` and `out/reel.json`. Use both: the transcript carries the spoken script, the caption may carry context, links, or hashtags worth preserving.

## 3. Draft a single post for X + Threads

X and Threads share the post. Constraints:
- ≤ 280 characters (X's limit; Threads allows more but matching keeps parity)
- Hook in the first line — earns the tap-to-expand on both platforms
- One idea, plain language, no hashtag spam (zero or one tag max)
- No emoji unless the source reel uses them
- No "link in bio" phrasing — if there's a permalink worth sharing, append it

**Then invoke the `humanize` skill** on the draft to strip AI tells (em-dashes used as connectors, "it's not just X, it's Y" patterns, listicle cadence, hedging). If the humanize skill isn't installed, say so and proceed with a manual humanization pass using these same principles.

## 4. Show the draft and get approval

Print the final draft with character count. Ask the user: "Post this to X and Threads? (yes / edit / no)". Wait for an explicit yes. If they say "edit", take their feedback and re-draft. If "no", stop.

## 5. Publish

On approval, run both in parallel:

```bash
python scripts/post_to_x.py --text "<draft>"
python scripts/post_to_threads.py --text "<draft>"
```

Pass the draft via the `--text` flag (use a file with `--text-file out/draft.txt` if it contains tricky shell characters). Report the resulting URLs back to the user.

## Notes

- The IG handle is `nateware.md` (Professional account). The Graph API uses the IG User ID, not the handle — that ID lives in `IG_USER_ID` env var.
- All three APIs need separate tokens. See `.env.example` and `README.md` for setup.
