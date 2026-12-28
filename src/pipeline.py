"""Multi-agent newsroom coordinator that passes typed handoffs through all four agents."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .agents import CollectorAgent, DeduplicatorAgent, EditorAgent, RelevanceFilterAgent
from .llm import FreeLLMClient
from .models import BriefingReport
from .storage import CloudStateStore


def load_json_config(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


class BriefingPipeline:
    """Runs Wire Collector -> Fact & Dedupe Desk -> Beat Classifier -> Chief Editor."""

    def __init__(
        self,
        profile_path: str | Path = "config/profile.json",
        feeds_path: str | Path = "config/feeds.json",
        db_path: str | Path = "state/history.json",
        llm_provider: str | None = None,
    ) -> None:
        self.profile = load_json_config(profile_path)
        feeds_cfg = load_json_config(feeds_path)
        self.feeds = feeds_cfg.get("feeds", [])
        self.store = CloudStateStore(db_path)
        self.llm = FreeLLMClient(provider=llm_provider)

        self.collector = CollectorAgent()
        self.deduplicator = DeduplicatorAgent()
        self.relevance_filter = RelevanceFilterAgent()
        self.editor = EditorAgent()

    def run(
        self,
        include_seen: bool = False,
        demo_fixture_path: str | Path | None = None,
        persist_history: bool = True,
        briefing_date: str | None = None,
    ) -> BriefingReport:
        seen_urls = set() if (include_seen or demo_fixture_path) else self.store.get_seen_urls()
        max_age = int(self.profile.get("max_age_hours", 72))

        # 1. Wire Collector Agent
        raw_items, collector_log = self.collector.run(
            feeds=self.feeds,
            max_age_hours=max_age,
            seen_urls=seen_urls,
            demo_fixture_path=demo_fixture_path,
        )

        # 2. Fact & Dedupe Desk Agent
        clusters, dedup_log = self.deduplicator.run(raw_items=raw_items, llm=self.llm)

        # 3. Beat Classifier & Risk Analyst Agent
        ai_stories, tech_stories, world_stories, filtered_noise, filter_log = (
            self.relevance_filter.run(clusters=clusters, profile=self.profile, llm=self.llm)
        )

        kept_count = len(ai_stories) + len(tech_stories) + len(world_stories)
        raw_count = len(raw_items)
        noise_cut_pct = (
            round(100.0 * (raw_count - kept_count) / raw_count) if raw_count > 0 else 0
        )

        stats = {
            "raw_collected": raw_count,
            "unique_clusters": len(clusters),
            "duplicates_merged": max(0, raw_count - len(clusters)),
            "ai_count": len(ai_stories),
            "tech_count": len(tech_stories),
            "world_count": len(world_stories),
            "conflict_count": sum(1 for s in world_stories if s.sub_tag == "conflict"),
            "ai_fastest_count": sum(1 for s in ai_stories if s.sub_tag == "fastest"),
            "ai_slowest_count": sum(1 for s in ai_stories if s.sub_tag == "slowest"),
            "ai_risk_count": sum(1 for s in ai_stories if s.sub_tag == "risk"),
            "filtered_out": len(filtered_noise),
            "noise_reduction_pct": noise_cut_pct,
            "feed_count": len([f for f in self.feeds if f.get("enabled", True)]),
            "feed_errors": len(collector_log.errors),
            "total_duration_ms": (
                collector_log.duration_ms + dedup_log.duration_ms + filter_log.duration_ms
            ),
        }

        # 4. Chief News Editor Agent
        report, editor_log = self.editor.run(
            ai_stories=ai_stories,
            tech_stories=tech_stories,
            world_stories=world_stories,
            filtered_noise=filtered_noise,
            prior_logs=[collector_log, dedup_log, filter_log],
            profile=self.profile,
            stats=stats,
            llm=self.llm,
            briefing_date=briefing_date,
        )
        report.stats["total_duration_ms"] += editor_log.duration_ms

        if persist_history and demo_fixture_path is None:
            delivered_urls = [
                {
                    "url": s.cluster.primary_url,
                    "title": s.cluster.headline,
                    "source": s.cluster.sources[0],
                }
                for s in (*ai_stories, *tech_stories, *world_stories)
            ]
            self.store.mark_urls_seen(delivered_urls)
            self.store.save_briefing(report.to_dict())

        return report
