"""Daily content engine: gather -> create -> polish -> (approve) -> post.

The proactive sibling of the reel flow (`scripts/repurpose.py`): instead of
waiting for a new Instagram reel, it MANUFACTURES an original post every day.

It runs on a frequent cron (every ~20 min) so Telegram replies get handled
promptly, but it only GENERATES new content once per UTC day, at or after
POST_HOUR_UTC. Each tick:

  1. Process Telegram replies to queued drafts (publish / skip / replace).
  2. If we haven't generated today and it's past POST_HOUR_UTC:
       gather (RSS + pillars) -> create candidates -> polish the best ->
       queue + DM for approval. With AUTO_PUBLISH=1 it publishes straight away
       and just logs to Telegram instead of waiting.
  3. Save state.

State lives in `state/engine.json` (committed back by CI, separate from the
reel queue). Approval grammar matches the reel flow:

  yes / y          -> publish the draft verbatim
  no / n           -> skip; drop from the queue
  <anything else>  -> publish your reply text verbatim (<= 280 chars)

Knobs (env / CI variables, all optional):
  POST_HOUR_UTC   hour of day (UTC) at/after which to generate. Default 14.
  DAILY_DRAFTS    how many posts to queue per day. Default 1.
  AUTO_PUBLISH    "1" to publish without the Telegram approval gate. Default off.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

import create as creator
import gather as gatherer
import polish as polisher
import post_to_threads
import post_to_x
import telegram

STATE_PATH = Path("state/engine.json")
RECENT_HISTORY = 60  # cap on remembered posted texts (used for dedup context)


# ----- state -----


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {
            "last_telegram_update_id": 0,
            "last_run_date": None,
            "pending": [],
            "recent_posts": [],
        }
    return json.loads(STATE_PATH.read_text())


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n")


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


# ----- step 1: Telegram replies -----


def process_replies(state: dict) -> None:
    updates = telegram.get_updates(state["last_telegram_update_id"] + 1)
    if not updates:
        return

    pending_by_msg = {p["telegram_message_id"]: p for p in state["pending"]}

    for update in updates:
        state["last_telegram_update_id"] = max(
            state["last_telegram_update_id"], update["update_id"]
        )

        msg = update.get("message")
        if not msg or "text" not in msg:
            continue

        reply_to = msg.get("reply_to_message", {}).get("message_id")
        if reply_to is None or reply_to not in pending_by_msg:
            # Not a reply to one of our queued drafts — ignore.
            continue

        item = pending_by_msg[reply_to]
        body = msg["text"].strip()
        verdict = body.lower()

        if verdict in ("yes", "y"):
            _publish_and_remove(state, item, item["draft"], note="approved")
        elif verdict in ("no", "n"):
            telegram.send_message(f"Skipped draft from {item['created_at']}.")
            state["pending"].remove(item)
        else:
            if len(body) > 280:
                telegram.send_message(
                    f"Your replacement text is {len(body)} chars; X's limit is 280. "
                    f"Reply again with a shorter version."
                )
                continue
            _publish_and_remove(state, item, body, note="user-supplied")


def _publish_and_remove(state: dict, item: dict, text: str, *, note: str) -> None:
    try:
        x_url = post_to_x.post(text)
    except Exception as e:
        telegram.send_message(f"X publish FAILED: {e}")
        return
    try:
        t_url = post_to_threads.post(text)
    except Exception as e:
        telegram.send_message(f"X published ({x_url}) but Threads FAILED: {e}")
        _log_posted(state, text)
        state["pending"].remove(item)
        return

    telegram.send_message(f"Published ({note}).\nX: {x_url}\nThreads: {t_url}")
    _log_posted(state, text)
    state["pending"].remove(item)


def _log_posted(state: dict, text: str) -> None:
    state["recent_posts"].append(text)
    state["recent_posts"] = state["recent_posts"][-RECENT_HISTORY:]


# ----- step 2: generate the day's content -----


def maybe_generate(state: dict) -> None:
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()

    if state.get("last_run_date") == today:
        return
    if now.hour < _int_env("POST_HOUR_UTC", 14):
        return

    n = max(_int_env("DAILY_DRAFTS", 1), 1)
    auto = (os.environ.get("AUTO_PUBLISH") or "0") == "1"

    data = gatherer.gather()
    # Ask for a little extra variety, then take the requested number.
    candidates = creator.create(data["pillars"], data["seeds"], state["recent_posts"], n=max(n, 3))
    if not candidates:
        telegram.send_message("Content engine ran but produced no candidates today.")
        state["last_run_date"] = today
        return

    for cand in candidates[:n]:
        final = polisher.polish(cand, data["pillars"])
        if not final:
            continue
        if len(final) > 280:
            final = final[:280].rstrip()
        if auto:
            _publish_auto(state, final)
        else:
            _enqueue(state, final)

    state["last_run_date"] = today


def _enqueue(state: dict, text: str) -> None:
    msg = (
        f"Daily draft — reply to this message to act.\n\n"
        f"Reply yes / y → publish to X + Threads\n"
        f"Reply no / n → skip\n"
        f"Reply anything else → publish your text instead (≤ 280 chars)\n\n"
        f"--- DRAFT ({len(text)} chars) ---\n{text}"
    )
    telegram_message_id = telegram.send_message(msg)
    state["pending"].append(
        {
            "draft": text,
            "telegram_message_id": telegram_message_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )


def _publish_auto(state: dict, text: str) -> None:
    try:
        x_url = post_to_x.post(text)
        t_url = post_to_threads.post(text)
    except Exception as e:
        telegram.send_message(f"AUTO_PUBLISH failed: {e}")
        return
    _log_posted(state, text)
    telegram.send_message(f"Auto-published.\nX: {x_url}\nThreads: {t_url}")


# ----- main -----


def main() -> None:
    load_dotenv()
    state = load_state()
    try:
        process_replies(state)
        maybe_generate(state)
    except Exception as e:
        # Surface the failure but still save state below so the Telegram cursor
        # advances and the cron doesn't reprocess the same replies forever.
        try:
            telegram.send_message(f"Content engine error: {e}")
        except Exception:
            pass
    finally:
        save_state(state)


if __name__ == "__main__":
    main()
