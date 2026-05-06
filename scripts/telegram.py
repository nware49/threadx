"""Thin Telegram Bot API wrapper — send messages, poll getUpdates."""

from __future__ import annotations

import os
import sys

import requests


def env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        sys.exit(f"missing env var: {name} (see .env.example)")
    return val


def _api(method: str) -> str:
    return f"https://api.telegram.org/bot{env('TELEGRAM_BOT_TOKEN')}/{method}"


def send_message(text: str) -> int:
    """Send a message to the configured chat. Returns the message_id."""
    r = requests.post(
        _api("sendMessage"),
        json={
            "chat_id": env("TELEGRAM_CHAT_ID"),
            "text": text,
            "disable_web_page_preview": True,
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["result"]["message_id"]


def get_updates(offset: int) -> list[dict]:
    """Fetch updates with update_id > offset. Returns raw update objects."""
    r = requests.get(
        _api("getUpdates"),
        params={"offset": offset, "timeout": 0, "allowed_updates": '["message"]'},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("result", [])
