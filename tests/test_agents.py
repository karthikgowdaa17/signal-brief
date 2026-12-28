"""Offline unit and integration tests for the 4-agent Signal Brief pipeline."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.agents.collector import normalize_url, parse_feed_xml
from src.agents.deduplicator import DeduplicatorAgent
from src.agents.relevance_filter import RelevanceFilterAgent
from src.models import RawItem
from src.pipeline import BriefingPipeline
from src.renderer import render_html_dashboard, render_markdown, render_telegram_html


class TestSignalBriefAgents(unittest.TestCase):
    def test_normalize_url_strips_tracking_params(self) -> None:
        cleaned = normalize_url(
            "https://Example.COM/article/?utm_source=rss&id=42&fbclid=abc123"
        )
        self.assertEqual(cleaned, "https://example.com/article?id=42")

    def test_parse_rss_and_atom_feeds(self) -> None:
        rss = b"""<?xml version="1.0"?>
        <rss version="2.0"><channel><title>Test</title>
          <item>
            <title>Python 3.13 &amp; SQLite tips</title>
            <link>https://example.com/post-1?utm_medium=feed</link>
            <description>&lt;p&gt;Clean summary here.&lt;/p&gt;</description>
            <pubDate>Sun, 27 Dec 2026 10:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        items = parse_feed_xml(rss, {"name": "Test Feed", "category": "tech", "trust_tier": "editorial"})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "Python 3.13 & SQLite tips")
        self.assertEqual(items[0].url, "https://example.com/post-1")
        self.assertEqual(items[0].summary, "Clean summary here.")

        atom = b"""<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <title>Atom Test</title>
          <entry>
            <title>Agentic Workflows Guide</title>
            <link rel="alternate" href="https://example.com/atom-guide"/>
            <summary>Practical guide to multi-agent handoffs.</summary>
            <updated>2026-12-27T12:00:00Z</updated>
          </entry>
        </feed>"""
        atom_items = parse_feed_xml(atom, {"name": "Atom Feed", "category": "learning", "trust_tier": "tutorial"})
        self.assertEqual(len(atom_items), 1)
        self.assertEqual(atom_items[0].url, "https://example.com/atom-guide")

    def test_deduplicator_clusters_and_strips_clickbait(self) -> None:
        raw = [
            RawItem(
                id="1",
                title="Open-weight reasoning model cuts memory usage on laptops",
                url="https://primary.example/model",
                summary="Official release benchmarks.",
                source="Primary Blog",
                category="ai",
                trust_tier="primary",
                published_at="2026-12-27T10:00:00+00:00",
            ),
            RawItem(
                id="2",
                title="BREAKING!! Open-weight reasoning model cuts memory usage on laptops",
                url="https://news.example/model",
                summary="Coverage confirming lower memory footprint.",
                source="Tech News",
                category="ai",
                trust_tier="editorial",
                published_at="2026-12-27T11:00:00+00:00",
            ),
            RawItem(
                id="3",
                title="SHOCKING!! You won't believe this new battery trick",
                url="https://blog.example/battery",
                summary="Sensational headline test.",
                source="Random Blog",
                category="science",
                trust_tier="community",
                published_at="2026-12-27T09:00:00+00:00",
            ),
        ]
        clusters, log = DeduplicatorAgent().run(raw)
        self.assertEqual(len(clusters), 2)
        self.assertEqual(log.items_in, 3)
        self.assertEqual(log.items_out, 2)

        merged = next(c for c in clusters if c.source_count == 2)
        self.assertEqual(merged.verification_status, "multi-source")
        self.assertEqual(merged.primary_url, "https://primary.example/model")

        flagged = next(c for c in clusters if c.source_count == 1)
        self.assertTrue(len(flagged.clickbait_flags) > 0)
        self.assertFalse(flagged.headline.upper().startswith("SHOCKING"))

    def test_relevance_filter_mutes_noise_and_splits_learning(self) -> None:
        raw = [
            RawItem(
                id="1",
                title="Celebrity gossip red carpet drama",
                url="https://gossip.example/1",
                summary="Awards rumor roundup.",
                source="Pop",
                category="general",
                trust_tier="community",
                published_at="2026-12-27T11:00:00+00:00",
            ),
            RawItem(
                id="2",
                title="How to build multi-agent systems in Python",
                url="https://learn.example/agents",
                summary="Step by step tutorial for practical ai tools.",
                source="Real Python",
                category="learning",
                trust_tier="tutorial",
                published_at="2026-12-27T11:00:00+00:00",
            ),
        ]
        clusters, _ = DeduplicatorAgent().run(raw)
        profile = {
            "interests": [{"topic": "AI", "weight": 1.5, "keywords": ["agent", "python", "ai"]}],
            "learning_goals": ["multi-agent systems"],
            "muted_keywords": ["celebrity"],
            "max_signals": 5,
            "max_learning": 2,
            "min_relevance_score": 2.0,
        }
        signals, learning, dropped, _ = RelevanceFilterAgent().run(clusters, profile)
        self.assertEqual(len(signals), 0)
        self.assertEqual(len(learning), 1)
        self.assertEqual(len(dropped), 1)
        self.assertIn("muted topic", dropped[0].decision_reason.lower())

    def test_full_demo_pipeline_and_renderers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pipeline = BriefingPipeline(
                profile_path="config/profile.json",
                feeds_path="config/feeds.json",
                db_path=Path(tmp) / "test.db",
                llm_provider="none",
            )
            report = pipeline.run(
                demo_fixture_path="tests/fixtures/sample_feeds.json",
                persist_history=False,
            )
            self.assertEqual(len(report.agent_logs), 4)
            self.assertEqual(report.stats["raw_collected"], 14)
            self.assertLess(report.stats["unique_clusters"], 14)
            self.assertGreater(len(report.top_signals), 0)
            self.assertGreater(len(report.learning_picks), 0)
            self.assertGreater(len(report.filtered_noise), 0)

            # Verify hard-muted noise stayed out of kept sections
            kept_titles = " ".join(
                s.cluster.headline.lower() for s in (*report.top_signals, *report.learning_picks)
            )
            self.assertNotIn("memecoin", kept_titles)
            self.assertNotIn("celebrity", kept_titles)
            self.assertNotIn("horoscope", kept_titles)

            md = render_markdown(report)
            tg = render_telegram_html(report)
            page = render_html_dashboard(report, md)
            self.assertIn("## Top Signals", md)
            self.assertIn("<b>Signal Brief", tg)
            self.assertLess(len(tg), 4096)
            self.assertIn("4-Agent Handoff Trace", page)

    def test_cloud_state_store_persists_and_prunes(self) -> None:
        from src.storage import CloudStateStore

        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state" / "history.json"
            store = CloudStateStore(state_file, max_seen_urls=2, max_age_days=45, max_runs=2)
            store.mark_urls_seen(
                [
                    {"url": "https://a.example/1", "title": "One", "source": "S1"},
                    {"url": "https://b.example/2", "title": "Two", "source": "S2"},
                    {"url": "https://c.example/3", "title": "Three", "source": "S3"},
                ]
            )
            reloaded = CloudStateStore(state_file)
            self.assertEqual(len(reloaded.get_seen_urls()), 2)
            reloaded.save_briefing(
                {
                    "briefing_date": "2026-12-28",
                    "generated_at": "2026-12-28T02:00:00+00:00",
                    "llm_mode": "heuristic",
                    "top_signals": [],
                    "learning_picks": [],
                    "filtered_noise": [],
                    "stats": {"noise_reduction_pct": 40},
                }
            )
            self.assertEqual(len(CloudStateStore(state_file).list_recent_dates()), 1)


if __name__ == "__main__":
    unittest.main()
