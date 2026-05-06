"""Draft a single X+Threads post from a reel transcript using Claude.

The humanizer skill (`.claude/skills/humanizer/SKILL.md`) is loaded as the
system prompt with prompt caching, so subsequent runs only pay full price for
the per-reel input.
"""

from __future__ import annotations

from pathlib import Path

import anthropic

HUMANIZER = Path(".claude/skills/humanizer/SKILL.md")

TASK = """You are converting an Instagram reel script into a single short-form post that will be published verbatim to BOTH X and Threads (same text on both).

Hard constraints:
- 280 characters MAX (X's limit). Count carefully.
- Hook in the first sentence — it's the only thing visible before the tap-to-expand.
- One idea. No listicles, no "here's why" structure, no "thread below".
- Plain language. Zero or one hashtag, never more.
- No emoji unless the source reel uses them.
- No "link in bio" or "watch the reel" phrasing.

Apply EVERY humanization principle from the system guide above. The post must read like the person actually wrote it on their phone, not like a summary of a transcript. Pull a real, specific moment from the script — not a generic restatement.

Output ONLY the final post text. No preamble, no quotes around it, no labels, no character count, no commentary."""


def draft(transcript: str, caption: str, permalink: str) -> str:
    client = anthropic.Anthropic()
    humanizer = HUMANIZER.read_text()

    system = [
        {
            "type": "text",
            "text": humanizer,
            "cache_control": {"type": "ephemeral"},
        },
        {"type": "text", "text": TASK},
    ]

    user = (
        f"Reel permalink: {permalink}\n"
        f"Caption: {caption or '(none)'}\n\n"
        f"Spoken script (Whisper transcript):\n{transcript}"
    )

    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    text = next((b.text for b in response.content if b.type == "text"), "").strip()
    # Strip surrounding quotes if the model added them despite instructions.
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1].strip()
    return text
