"""Offline unit and integration tests for the 4-agent PulseBrief newsroom pipeline."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.agents.collector import clean_html_text, normalize_url, parse_feed_xml
from src.agents.deduplicator import DeduplicatorAgent
from src.agents.relevance_filter import RelevanceFilterAgent
from src.models import RawItem
from src.pipeline import BriefingPipeline, load_json_config
from src.renderer import render_html_dashboard, render_markdown
from src.storage import CloudStateStore


class TestPulseBriefAgents(unittest.TestCase):
    def test_normalize_url_and_clean_hn_boilerplate(self) -> None:
        cleaned = normalize_url(
            "https://Example.COM/article/?utm_source=rss&id=42&fbclid=abc123"
        )
        self.assertEqual(cleaned, "https://example.com/article?id=42")

        hn_summary = clean_html_text(
            "Article URL: https://github.com/x/y Comments URL: https://news.ycombinator.com/item?id=1 Points: 246 # Comments: 159"
        )
        self.assertIn("246 points, 159 comments", hn_summary)
        self.assertNotIn("Article URL:", hn_summary)

    def test_parse_rss_and_atom_feeds(self) -> None:
        rss = b"""<?xml version="1.0"?>
        <rss version="2.0"><channel><title>World</title>
          <item>
            <title>Global summit talks resume</title>
            <link>https://example.com/world-1?utm_medium=feed</link>
            <description>&lt;p&gt;Diplomats meet.&lt;/p&gt;</description>
            <pubDate>Sun, 27 Dec 2026 10:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        items = parse_feed_xml(rss, {"name": "BBC World", "beat": "world", "trust_tier": "editorial"})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].category, "world")
        self.assertEqual(items[0].url, "https://example.com/world-1")

    def test_deduplicator_clusters_and_strips_clickbait(self) -> None:
        raw = [
            RawItem("1", "Open-weight AI model cuts GPU memory usage", "https://a.example/m", "Official post.", "HF", "ai", "primary", "2026-12-28T00:00:00+00:00"),
            RawItem("2", "BREAKING!! Open-weight AI model cuts GPU memory usage", "https://b.example/m", "Corroborating report.", "TC", "ai", "editorial", "2026-12-28T00:30:00+00:00"),
            RawItem("3", "SHOCKING!! You won't believe this AI claim", "https://c.example/s", "Sensational item.", "Blog", "ai", "community", "2026-12-27T22:00:00+00:00"),
        ]
        clusters, log = DeduplicatorAgent().run(raw)
        self.assertEqual(len(clusters), 2)
        self.assertEqual(log.items_in, 3)
        merged = next(c for c in clusters if c.source_count == 2)
        self.assertEqual(merged.verification_status, "multi-source")
        flagged = next(c for c in clusters if c.source_count == 1)
        self.assertTrue(flagged.clickbait_flags)

    def test_beat_classifier_splits_ai_dimensions_and_conflicts(self) -> None:
        profile = load_json_config("config/profile.json")
        raw = [
            RawItem("1", "AI lab launches fastest coding model yet", "https://a.example/1", "Breakthrough release beats prior benchmarks.", "TC", "ai", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("2", "Power grid shortages delay AI data center rollouts", "https://a.example/2", "Bottleneck slows GPU expansion.", "MIT", "ai", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("3", "Deepfake voice scams raise major AI security risks", "https://a.example/3", "Warning over fraud and privacy harm.", "Ars", "ai", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("4", "Overnight missile strikes escalate regional conflict", "https://a.example/4", "NATO and diplomats warn of war risk.", "BBC", "world", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("5", "Quiz: Python beginner syntax test", "https://a.example/5", "Trivia quiz.", "Quiz", "tech", "community", "2026-12-28T00:00:00+00:00"),
        ]
        clusters, _ = DeduplicatorAgent().run(raw)
        ai, tech, world, dropped, _ = RelevanceFilterAgent().run(clusters, profile)
        ai_tags = {s.sub_tag for s in ai}
        self.assertIn("fastest", ai_tags)
        self.assertIn("slowest", ai_tags)
        self.assertIn("risk", ai_tags)
        self.assertEqual(len(world), 1)
        self.assertEqual(world[0].sub_tag, "conflict")
        self.assertEqual(len(tech), 0)
        self.assertEqual(len(dropped), 1)

    def test_full_demo_pipeline_and_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pipeline = BriefingPipeline(
                profile_path="config/profile.json",
                feeds_path="config/feeds.json",
                db_path=Path(tmp) / "history.json",
                llm_provider="none",
            )
            report = pipeline.run(
                demo_fixture_path="tests/fixtures/sample_feeds.json",
                persist_history=False,
            )
            self.assertEqual(len(report.agent_logs), 4)
            self.assertGreater(len(report.ai_stories), 0)
            self.assertGreater(len(report.tech_stories), 0)
            self.assertGreater(len(report.world_stories), 0)
            self.assertGreater(len(report.filtered_noise), 0)

            md = render_markdown(report)
            page = render_html_dashboard(report, md)
            self.assertIn("## AI Pulse", md)
            self.assertIn("## Geopolitics, Global Politics & World Concerns", md)
            self.assertIn("PulseBrief", page)
            self.assertIn("Fastest / Advancing", page)
            self.assertIn("Slowest / Bottlenecks", page)
            self.assertIn("Problems & Risks for Us", page)
            self.assertIn("Active Conflict &amp; Security Watch", page)

    def test_cloud_state_store_persists_and_prunes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state" / "history.json"
            store = CloudStateStore(state_file, max_seen_urls=2, max_age_days=45, max_runs=2)
            store.mark_urls_seen([
                {"url": "https://a.example/1", "title": "One", "source": "S1"},
                {"url": "https://b.example/2", "title": "Two", "source": "S2"},
                {"url": "https://c.example/3", "title": "Three", "source": "S3"},
            ])
            self.assertEqual(len(CloudStateStore(state_file).get_seen_urls()), 2)
            store.save_briefing({
                "briefing_date": "2026-12-28",
                "generated_at": "2026-12-28T02:00:00+00:00",
                "llm_mode": "heuristic",
                "ai_stories": [],
                "tech_stories": [],
                "world_stories": [],
                "filtered_noise": [],
                "stats": {"noise_reduction_pct": 80},
            })
            self.assertEqual(len(CloudStateStore(state_file).list_recent_dates()), 1)


if __name__ == "__main__":
    unittest.main()
