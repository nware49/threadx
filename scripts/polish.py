"""Polish step: tighten + humanize a chosen candidate into the final post.

A second Claude pass with the humanizer guide as system prompt. It enforces
the hard limits and does the editorial cut the create step is too eager to
skip, so what reaches the approval queue is publish-ready.
"""

from __future__ import annotations

from pathlib import Path

import anthropic

HUMANIZER = Path(".claude/skills/humanizer/SKILL.md")
MODEL = "claude-opus-4-8"

TASK = """You are doing the final editorial pass on ONE short-form post before it publishes to X + Threads (same text on both).

Hard constraints:
- 280 characters MAX. Count carefully.
- Keep the single strongest idea; cut everything that isn't load-bearing.
- Hook in the first few words.
- Plain language. At most one hashtag. No emoji unless it truly fits the voice.
- No "link in bio", no "thread below", no engagement-bait question tacked on the end.

Apply every humanization principle from the guide above so it reads like the person typed it themselves — not like an edited draft.

Output ONLY the final post text. No quotes around it, no labels, no character count, no commentary."""


def polish(candidate: str, pillars: str = "") -> str:
    client = anthropic.Anthropic()
    humanizer = HUMANIZER.read_text()

    system = [
        {"type": "text", "text": humanizer, "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": TASK},
    ]

    user = f"VOICE NOTES:\n{pillars or '(none provided)'}\n\nDRAFT TO POLISH:\n{candidate}"

    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        thinking={"type": "adaptive"},
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    text = next((b.text for b in response.content if b.type == "text"), "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1].strip()
    return text


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    load_dotenv()
    draft = sys.stdin.read().strip()
    print(polish(draft))
