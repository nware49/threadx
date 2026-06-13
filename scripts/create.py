"""Create step: turn gathered material into original post candidates with Claude.

The humanizer skill (`.claude/skills/humanizer/SKILL.md`) is loaded as the
system prompt with prompt caching, exactly like the reel drafter, so repeat
runs only pay full price for the per-day input.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import anthropic

HUMANIZER = Path(".claude/skills/humanizer/SKILL.md")
MODEL = "claude-opus-4-8"

TASK = """You write ORIGINAL short-form posts for one person's X + Threads account. Same text publishes to both.

You are given: the account's content pillars / voice, today's fresh material (recent feed items), and a list of recent posts to avoid echoing.

Write exactly {n} DISTINCT candidate posts. For each:
- 280 characters MAX (X's limit). Count carefully.
- One idea, one strong opinion or observation. No listicles, no "thread below", no "here's why" scaffolding.
- Hook in the first few words — that's all that shows before the tap-to-expand.
- Ground it in something specific from the pillars or today's material — not a generic platitude.
- Plain language. At most one hashtag. No emoji unless the voice clearly uses them.
- No "link in bio", no engagement-bait question bolted onto the end.

Vary the angle across the {n} candidates so there's a real choice — don't write the same post {n} ways.

Apply EVERY humanization principle from the guide above so each reads like the person typed it on their phone.

Return ONLY a JSON array of strings — the post texts, nothing else. No keys, no commentary, no markdown fences."""


def create(pillars: str, seeds: list[dict], recent_posts: list[str], n: int = 3) -> list[str]:
    client = anthropic.Anthropic()
    humanizer = HUMANIZER.read_text()

    system = [
        {"type": "text", "text": humanizer, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": TASK.format(n=n)},
    ]

    seed_lines = "\n".join(
        f"- [{s['source']}] {s['title']} — {s['summary']} ({s['link']})" for s in seeds
    ) or "(no fresh feed items in the window — draw from the pillars and evergreen angles)"
    recent = "\n".join(f"- {p}" for p in recent_posts[-20:]) or "(none yet)"

    user = (
        f"CONTENT PILLARS / VOICE:\n{pillars or '(none provided)'}\n\n"
        f"TODAY'S FRESH MATERIAL:\n{seed_lines}\n\n"
        f"RECENT POSTS — do NOT repeat these angles or phrasing:\n{recent}\n\n"
        f"Write {n} candidates now."
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    text = next((b.text for b in response.content if b.type == "text"), "")
    return _parse(text)


def _parse(text: str) -> list[str]:
    """Pull the JSON array out of the model's reply, tolerating stray prose."""
    match = re.search(r"\[.*\]", text, re.S)
    if match:
        try:
            arr = json.loads(match.group(0))
            return [str(x).strip() for x in arr if str(x).strip()]
        except json.JSONDecodeError:
            pass
    # Fallback: treat paragraph breaks as separators.
    return [t.strip() for t in text.split("\n\n") if t.strip()]


def main() -> None:
    from dotenv import load_dotenv

    import gather as gatherer

    load_dotenv()
    data = gatherer.gather()
    candidates = create(data["pillars"], data["seeds"], [], n=3)
    for i, cand in enumerate(candidates, 1):
        print(f"--- candidate {i} ({len(cand)} chars) ---\n{cand}\n")


if __name__ == "__main__":
    main()
