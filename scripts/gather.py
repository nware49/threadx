"""Gather step of the daily content engine.

Pulls fresh raw material the engine can build original posts from:

  - RSS/Atom feeds listed in `content/sources.json`, filtered to a recent
    time window so we only ever react to things that are actually current.
  - the account's content pillars / voice notes (`content/pillars.md`),
    which give Claude the angles and tone to write in.

Returns a dict the create step consumes; writes nothing. Run directly to
preview what today's gather would surface:

    python scripts/gather.py
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser

SOURCES = Path("content/sources.json")
PILLARS = Path("content/pillars.md")


def load_config() -> dict:
    if not SOURCES.exists():
        return {"feeds": [], "max_items_per_feed": 5, "lookback_hours": 48}
    return json.loads(SOURCES.read_text())


def _clean(html: str) -> str:
    """Strip tags and collapse whitespace from a feed summary."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


def _published(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(time.mktime(t), tz=timezone.utc)
    return None


def fetch_feed(url: str, max_items: int, cutoff: datetime | None) -> list[dict]:
    items: list[dict] = []
    try:
        parsed = feedparser.parse(url)
    except Exception as e:  # network/parse hiccup on one feed shouldn't kill the run
        print(f"  ! feed failed {url}: {e}", file=sys.stderr)
        return items

    source = parsed.feed.get("title", url)
    for entry in parsed.entries:
        published = _published(entry)
        if cutoff and published and published < cutoff:
            continue
        items.append(
            {
                "title": entry.get("title", "").strip(),
                "summary": _clean(entry.get("summary", ""))[:500],
                "link": entry.get("link", ""),
                "source": source,
                "published": published.isoformat() if published else None,
            }
        )
        if len(items) >= max_items:
            break
    return items


def gather() -> dict:
    cfg = load_config()
    cutoff = None
    if cfg.get("lookback_hours"):
        cutoff = datetime.now(timezone.utc) - timedelta(hours=cfg["lookback_hours"])

    seeds: list[dict] = []
    for url in cfg.get("feeds", []):
        seeds.extend(fetch_feed(url, cfg.get("max_items_per_feed", 5), cutoff))

    pillars = PILLARS.read_text() if PILLARS.exists() else ""
    return {"pillars": pillars, "seeds": seeds}


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    data = gather()
    print(f"pillars: {len(data['pillars'])} chars")
    print(f"seeds: {len(data['seeds'])}")
    for s in data["seeds"]:
        print(f"  - [{s['source']}] {s['title']}")


if __name__ == "__main__":
    main()
