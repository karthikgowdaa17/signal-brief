"""Cloud-friendly JSON state store designed to persist cleanly inside GitHub.

Replaces local SQLite so GitHub Actions runners remember previously sent URLs
and recent briefing history across devices with zero local storage required.
Automatically prunes old entries to keep the repository lightweight.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class CloudStateStore:
    """Stores seen URLs and compact run history in a single git-tracked JSON file."""

    def __init__(
        self,
        state_path: str | Path = "state/history.json",
        max_seen_urls: int = 1000,
        max_age_days: int = 45,
        max_runs: int = 30,
    ) -> None:
        self.state_path = Path(state_path)
        self.max_seen_urls = max_seen_urls
        self.max_age_days = max_age_days
        self.max_runs = max_runs
        self._data: dict[str, Any] = self._load()

    def _default_state(self) -> dict[str, Any]:
        return {"version": 1, "seen_urls": {}, "runs": []}

    def _load(self) -> dict[str, Any]:
        if not self.state_path.is_file():
            return self._default_state()
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return self._default_state()
            data.setdefault("version", 1)
            data.setdefault("seen_urls", {})
            data.setdefault("runs", [])
            return data
        except (OSError, json.JSONDecodeError):
            return self._default_state()

    def _prune_seen(self) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.max_age_days)
        kept: dict[str, dict[str, str]] = {}
        for url, meta in self._data.get("seen_urls", {}).items():
            ts_raw = meta.get("first_seen_at", "") if isinstance(meta, dict) else ""
            try:
                dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            except ValueError:
                dt = datetime.now(timezone.utc)
            if dt >= cutoff:
                kept[url] = meta if isinstance(meta, dict) else {"first_seen_at": dt.isoformat()}

        # Cap total count keeping the most recent URLs
        if len(kept) > self.max_seen_urls:
            ordered = sorted(
                kept.items(),
                key=lambda kv: kv[1].get("first_seen_at", ""),
                reverse=True,
            )[: self.max_seen_urls]
            kept = dict(ordered)
        self._data["seen_urls"] = kept

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._prune_seen()
        self.state_path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False, sort_keys=False) + "\n",
            encoding="utf-8",
        )

    def get_seen_urls(self) -> set[str]:
        return set(self._data.get("seen_urls", {}).keys())

    def mark_urls_seen(self, items: list[dict[str, str]]) -> None:
        if not items:
            return
        now = datetime.now(timezone.utc).isoformat()
        seen = self._data.setdefault("seen_urls", {})
        for item in items:
            url = item.get("url", "").strip()
            if url and url not in seen:
                seen[url] = {
                    "title": item.get("title", "")[:160],
                    "source": item.get("source", "")[:80],
                    "first_seen_at": now,
                }
        self._save()

    def save_briefing(self, report_dict: dict[str, Any]) -> None:
        entry = {
            "briefing_date": report_dict["briefing_date"],
            "generated_at": report_dict["generated_at"],
            "llm_mode": report_dict["llm_mode"],
            "ai_count": len(report_dict.get("ai_stories", [])),
            "tech_count": len(report_dict.get("tech_stories", [])),
            "world_count": len(report_dict.get("world_stories", [])),
            "noise_count": len(report_dict.get("filtered_noise", [])),
            "noise_reduction_pct": report_dict.get("stats", {}).get("noise_reduction_pct", 0),
            "markdown_path": f"briefings/{report_dict['briefing_date']}.md",
        }
        runs = self._data.setdefault("runs", [])
        runs.insert(0, entry)
        self._data["runs"] = runs[: self.max_runs]
        self._save()

    def list_recent_dates(self, limit: int = 10) -> list[dict[str, Any]]:
        return list(self._data.get("runs", []))[:limit]


# Backwards-compatible alias
BriefingStore = CloudStateStore
