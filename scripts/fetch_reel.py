"""Fetch the most recent reel from an Instagram Professional account and transcribe it.

Outputs:
  out/reel.json       – {id, permalink, caption, timestamp, media_url}
  out/transcript.txt  – Whisper transcription of the video's audio
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from openai import OpenAI

GRAPH = "https://graph.instagram.com/v21.0"
OUT = Path("out")


def env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        sys.exit(f"missing env var: {name} (see .env.example)")
    return val


def recent_reels(ig_user_id: str, token: str, limit: int = 25) -> list[dict]:
    r = requests.get(
        f"{GRAPH}/{ig_user_id}/media",
        params={
            "fields": "id,media_type,media_product_type,media_url,permalink,caption,timestamp",
            "limit": limit,
            "access_token": token,
        },
        timeout=30,
    )
    r.raise_for_status()
    return [it for it in r.json().get("data", []) if it.get("media_product_type") == "REELS"]


def latest_reel(ig_user_id: str, token: str) -> dict:
    reels = recent_reels(ig_user_id, token)
    if not reels:
        sys.exit("no reels found in the 25 most recent media items")
    return reels[0]


def download(url: str, dest: Path) -> None:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)


def transcribe(video_path: Path) -> str:
    client = OpenAI(api_key=env("OPENAI_API_KEY"))
    with video_path.open("rb") as f:
        result = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="text",
        )
    return result if isinstance(result, str) else result.text


def main() -> None:
    load_dotenv()
    OUT.mkdir(exist_ok=True)

    reel = latest_reel(env("IG_USER_ID"), env("IG_ACCESS_TOKEN"))
    video_path = OUT / f"{reel['id']}.mp4"
    download(reel["media_url"], video_path)

    transcript = transcribe(video_path).strip()

    (OUT / "reel.json").write_text(json.dumps(reel, indent=2))
    (OUT / "transcript.txt").write_text(transcript + "\n")

    print(f"reel: {reel['permalink']}")
    print(f"caption: {reel.get('caption', '')!r}")
    print()
    print(transcript)


if __name__ == "__main__":
    main()
