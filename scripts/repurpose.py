"""Cron-driven orchestrator: detect new reels, draft posts, ping Telegram for
approval, publish on reply.

State lives in `state/queue.json` (committed back to the repo by the GitHub
Actions job). Each cron tick:

  1. Pull new Telegram replies → for each reply that targets a queued draft,
     either publish (`yes`/draft as-is), publish a user-supplied final text
     (any other text), or drop it (`no`).
  2. Check Instagram for reels we haven't seen yet → draft + queue + DM.
  3. Save state.

First run: bookmarks the current latest reel WITHOUT enqueueing. Future reels
get processed; old ones don't get backfilled.

Approval reply grammar (you must use Telegram's "Reply" feature on the draft
message so we know which queued post the reply targets):

  yes / y                → publish the draft verbatim
  no / n                 → skip this reel; drop from queue
  <anything else>        → publish the reply text verbatim (≤ 280 chars)
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from dotenv import load_dotenv

import draft as drafter
import fetch_reel
import post_to_threads
import post_to_x
import telegram

STATE_PATH = Path("state/queue.json")
PROCESSED_HISTORY = 200  # cap on remembered reel IDs


# ----- state -----


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {
            "bootstrapped": False,
            "processed_reel_ids": [],
            "last_telegram_update_id": 0,
            "pending": [],
        }
    return json.loads(STATE_PATH.read_text())


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n")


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
            # Not a reply to a queued draft — ignore (could be a stray DM).
            continue

        item = pending_by_msg[reply_to]
        body = msg["text"].strip()
        verdict = body.lower()

        if verdict in ("yes", "y"):
            _publish_and_remove(state, item, item["draft"], note="approved")
        elif verdict in ("no", "n"):
            _drop_and_remove(state, item)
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
        telegram.send_message(f"X publish FAILED for reel {item['reel_id']}: {e}")
        return
    try:
        t_url = post_to_threads.post(text)
    except Exception as e:
        telegram.send_message(
            f"X published ({x_url}) but Threads FAILED for reel {item['reel_id']}: {e}"
        )
        state["pending"].remove(item)
        return

    telegram.send_message(
        f"Published ({note}).\nX: {x_url}\nThreads: {t_url}"
    )
    state["pending"].remove(item)


def _drop_and_remove(state: dict, item: dict) -> None:
    telegram.send_message(f"Skipped reel {item['reel_id']}.")
    state["pending"].remove(item)


# ----- step 2: new reels -----


def check_new_reels(state: dict) -> None:
    reels = fetch_reel.recent_reels(
        fetch_reel.env("IG_USER_ID"), fetch_reel.env("IG_ACCESS_TOKEN")
    )
    if not reels:
        return

    if not state["bootstrapped"]:
        # First-ever run: remember everything currently visible, enqueue nothing.
        state["processed_reel_ids"] = [r["id"] for r in reels]
        state["bootstrapped"] = True
        print(f"bootstrapped: marked {len(reels)} reel(s) as already seen")
        return

    processed = set(state["processed_reel_ids"])
    pending_ids = {p["reel_id"] for p in state["pending"]}
    # IG returns newest first; reverse so we process oldest-new first.
    new_reels = [r for r in reels if r["id"] not in processed and r["id"] not in pending_ids]
    new_reels.reverse()

    for reel in new_reels:
        try:
            _enqueue(state, reel)
        except Exception as e:
            telegram.send_message(f"Failed to draft post for reel {reel['id']}: {e}")


def _enqueue(state: dict, reel: dict) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        video_path = Path(tmpdir) / f"{reel['id']}.mp4"
        fetch_reel.download(reel["media_url"], video_path)
        transcript = fetch_reel.transcribe(video_path).strip()

    text = drafter.draft(transcript, reel.get("caption", ""), reel["permalink"])

    msg = (
        f"New reel queued — reply to this message to act.\n\n"
        f"Reply yes / y → post the draft below\n"
        f"Reply no / n → skip\n"
        f"Reply anything else → post your text instead (≤ 280 chars)\n\n"
        f"Reel: {reel['permalink']}\n\n"
        f"--- DRAFT ({len(text)} chars) ---\n{text}"
    )
    telegram_message_id = telegram.send_message(msg)

    state["pending"].append(
        {
            "reel_id": reel["id"],
            "permalink": reel["permalink"],
            "draft": text,
            "telegram_message_id": telegram_message_id,
            "transcript_preview": transcript[:200],
        }
    )

    state["processed_reel_ids"].append(reel["id"])
    state["processed_reel_ids"] = state["processed_reel_ids"][-PROCESSED_HISTORY:]


# ----- main -----


def main() -> None:
    load_dotenv()
    state = load_state()
    process_replies(state)
    check_new_reels(state)
    save_state(state)


if __name__ == "__main__":
    main()
