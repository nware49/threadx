"""Post a text-only thread via the Threads Graph API.

Two-step publish: create a media container, then publish it.

Usage:
  python scripts/post_to_threads.py --text "your post"
  python scripts/post_to_threads.py --text-file out/draft.txt
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

GRAPH = "https://graph.threads.net/v1.0"


def env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        sys.exit(f"missing env var: {name} (see .env.example)")
    return val


def post(text: str) -> str:
    """Publish a thread and return its permalink (or media_id as fallback)."""
    user_id = env("THREADS_USER_ID")
    token = env("THREADS_ACCESS_TOKEN")

    create = requests.post(
        f"{GRAPH}/{user_id}/threads",
        data={"media_type": "TEXT", "text": text, "access_token": token},
        timeout=30,
    )
    if create.status_code >= 300:
        raise RuntimeError(f"Threads create error {create.status_code}: {create.text}")
    creation_id = create.json()["id"]

    # Docs recommend ~30s before publishing; text-only is usually instant.
    time.sleep(2)

    publish = requests.post(
        f"{GRAPH}/{user_id}/threads_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=30,
    )
    if publish.status_code >= 300:
        raise RuntimeError(f"Threads publish error {publish.status_code}: {publish.text}")

    media_id = publish.json()["id"]
    permalink = requests.get(
        f"{GRAPH}/{media_id}",
        params={"fields": "permalink", "access_token": token},
        timeout=30,
    )
    if permalink.ok:
        return permalink.json().get("permalink", media_id)
    return media_id


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--text-file")
    args = p.parse_args()
    text = args.text if args.text is not None else Path(args.text_file).read_text().strip()
    try:
        print(post(text))
    except RuntimeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
