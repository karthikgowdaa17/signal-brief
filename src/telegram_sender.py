"""Zero-dependency Telegram Bot API delivery helper."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


def send_telegram_html(message_html: str, timeout: int = 15) -> tuple[bool, str]:
    """Send an HTML-formatted message via the free Telegram Bot API.

    Returns (success, status_message). Skips gracefully if credentials are unset.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False, "Skipped Telegram (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set)."

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message_html[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("ok"):
            return True, "Sent briefing to Telegram."
        return False, f"Telegram API returned ok=false: {data.get('description', 'unknown error')}"
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return False, f"Telegram send failed: {exc}"
