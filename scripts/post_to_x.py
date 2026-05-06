"""Post a single tweet via X API v2 using OAuth 1.0a user-context.

Usage:
  python scripts/post_to_x.py --text "your post"
  python scripts/post_to_x.py --text-file out/draft.txt
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from requests_oauthlib import OAuth1Session


def env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        sys.exit(f"missing env var: {name} (see .env.example)")
    return val


def post(text: str) -> str:
    """Publish a tweet and return its URL. Raises on API error."""
    if len(text) > 280:
        raise ValueError(f"post is {len(text)} chars; X limit is 280")
    oauth = OAuth1Session(
        env("X_API_KEY"),
        client_secret=env("X_API_SECRET"),
        resource_owner_key=env("X_ACCESS_TOKEN"),
        resource_owner_secret=env("X_ACCESS_TOKEN_SECRET"),
    )
    r = oauth.post("https://api.twitter.com/2/tweets", json={"text": text}, timeout=30)
    if r.status_code >= 300:
        raise RuntimeError(f"X API error {r.status_code}: {r.text}")
    return f"https://x.com/i/web/status/{r.json()['data']['id']}"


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
    except (ValueError, RuntimeError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
