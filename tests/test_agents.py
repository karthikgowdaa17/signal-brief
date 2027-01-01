"""Offline unit and integration tests for the PulseBrief newsroom pipeline."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.agents.collector import clean_html_text, is_boilerplate_text, normalize_url, parse_feed_xml
from src.agents.deduplicator import DeduplicatorAgent
from src.agents.editor import EditorAgent
from src.agents.relevance_filter import RelevanceFilterAgent
from src.llm import FreeLLMClient
from src.models import RawItem, ScoredCluster, StoryCluster
from src.pipeline import BriefingPipeline, load_json_config
from src.renderer import render_html_dashboard, render_markdown
from src.storage import CloudStateStore


class TestPulseBriefAgents(unittest.TestCase):
    def test_normalize_url_and_strip_paywall_boilerplate(self) -> None:
        cleaned = normalize_url(
            "https://Example.COM/article/?utm_source=rss&id=42&fbclid=abc123"
        )
        self.assertEqual(cleaned, "https://example.com/article?id=42")

        hn_summary = clean_html_text(
            "Article URL: https://github.com/x/y Comments URL: https://news.ycombinator.com/item?id=1 Points: 246 # Comments: 159"
        )
        self.assertIn("246 points, 159 comments", hn_summary)
        self.assertNotIn("Article URL:", hn_summary)

        paywall = "Account subscription benefits alongside Premium Stories. Already a subscriber? Sign in."
        self.assertTrue(is_boilerplate_text(paywall))
        self.assertEqual(clean_html_text(paywall), "")

    def test_parse_rss_preserves_clean_description_and_drops_paywall(self) -> None:
        rss = b"""<?xml version="1.0"?>
        <rss version="2.0"><channel><title>World</title>
          <item>
            <title>Global summit talks resume</title>
            <link>https://example.com/world-1?utm_medium=feed</link>
            <description>&lt;p&gt;Account subscription benefits alongside Premium Stories&lt;/p&gt;</description>
            <pubDate>Sun, 27 Dec 2026 10:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        items = parse_feed_xml(rss, {"name": "The Hindu", "beat": "world", "trust_tier": "editorial"})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].summary, "")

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

    def test_beat_classifier_covers_all_11_sections_and_blocks_misclassifications(self) -> None:
        profile = load_json_config("config/profile.json")
        raw = [
            RawItem("1", "AI lab launches fastest coding model yet", "https://a.example/1", "Breakthrough beats benchmarks.", "TC", "ai", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("2", "Power grid shortages delay AI data center rollouts", "https://a.example/2", "Bottleneck slows GPU expansion.", "MIT", "ai", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("3", "Overnight missile strikes escalate regional conflict", "https://a.example/3", "NATO warns of war escalation.", "BBC", "world", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("4", "RBI holds interest rates steady as India inflation cools", "https://a.example/4", "Rupee and Sensex rally.", "Hindu", "india", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("5", "Oil prices climb as central banks weigh tariff impact", "https://a.example/5", "Global markets brace for higher inflation.", "CNBC", "markets", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("6", "NASA telescope spots water vapor on distant exoplanet", "https://a.example/6", "Major space discovery.", "Space", "science", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("7", "Major ransomware breach exposes millions of passwords", "https://a.example/7", "Cybersecurity teams rush patches.", "BC", "cyber", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("8", "Fintech startup raises $120M Series B led by global VCs", "https://a.example/8", "Founders plan expansion after funding round.", "CB", "startups", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("9", "Tesla and Rivian expand fast EV charging network across highways", "https://a.example/9", "New electric vehicle chargers cut wait times.", "Electrek", "auto", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("10", "Solar and wind output hit record share as coal emissions drop", "https://a.example/10", "Renewable grid transition accelerates.", "CT", "climate", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("11", "Clinical trial shows new sleep therapy improves long-term memory", "https://a.example/11", "Researchers report strong patient outcomes.", "BBC Health", "health", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("12", "Comprehensive meta-review identifies evidence-based strategies for reducing violence", "https://a.example/12", "Social policy review.", "Hacker News", "tech", "community", "2026-12-28T00:00:00+00:00"),
            RawItem("13", "High Court denies autopsy for truck driver killed in police encounter", "https://a.example/13", "Legal petition update.", "Hindu", "auto", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("14", "Telangana reports 3,524 NDPS cases in drug enforcement update", "https://a.example/14", "Police narcotics report.", "Hindu", "health", "editorial", "2026-12-28T00:00:00+00:00"),
            RawItem("15", "Quiz: Python beginner syntax test", "https://a.example/15", "Trivia quiz.", "Quiz", "tech", "community", "2026-12-28T00:00:00+00:00"),
        ]
        clusters, _ = DeduplicatorAgent().run(raw)
        sections, dropped, _ = RelevanceFilterAgent().run(clusters, profile)
        self.assertEqual(len(sections["ai"]), 2)
        self.assertEqual(len(sections["tech"]), 0)  # Violence study dropped!
        self.assertEqual(len(sections["auto"]), 1)  # Only Tesla/Rivian, NOT police encounter!
        self.assertEqual(len(sections["health"]), 1)  # Only sleep trial, NOT NDPS report!
        dropped_titles = " ".join(d.cluster.headline.lower() for d in dropped)
        self.assertIn("reducing violence", dropped_titles)
        self.assertIn("quiz:", dropped_titles)

    def test_public_html_hides_agents_and_never_copies_article_text(self) -> None:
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
            all_kept = [item for items in report.sections.values() for item in items]
            self.assertGreater(len(all_kept), 0)
            for item in all_kept:
                self.assertEqual(len(item.brief_paragraphs), 1)
                self.assertNotIn("account subscription benefits", item.brief_paragraphs[0].lower())
                self.assertNotIn("premium stories", item.brief_paragraphs[0].lower())

            md = render_markdown(report)
            page = render_html_dashboard(report, md)
            self.assertNotIn("Agent Desk", page)
            self.assertNotIn("Newsroom Agent Log", page)
            self.assertNotIn("Wire Collector Agent", page)
            self.assertNotIn("Account subscription benefits", page)
            self.assertIn("Quick brief", page)
            self.assertIn("Read article →", page)
            self.assertIn("Owner Pipeline Log", md)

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
                "sections": {"ai": [{}], "world": [{}]},
                "stats": {"noise_reduction_pct": 85},
            })
            self.assertEqual(len(CloudStateStore(state_file).list_recent_dates()), 1)

    def test_gemini_header_and_original_summaries(self) -> None:
        captured: dict = {}

        def fake_post(url, payload, headers=None):
            captured["url"] = url
            captured["headers"] = headers or {}
            return {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-secret-key", "GEMINI_MODEL": "gemini-3.5-flash-lite"}):
            client = FreeLLMClient(provider="gemini")
            with patch.object(client, "_post_json", side_effect=fake_post):
                res = client.generate_json("sys", "user")
        self.assertEqual(res, {"ok": True})
        self.assertNotIn("test-secret-key", captured["url"])
        self.assertEqual(captured["headers"].get("x-goog-api-key"), "test-secret-key")

        keys = ("ai", "tech", "world", "india", "markets", "startups", "auto", "climate", "science", "health", "cyber")
        sections = {}
        for k in keys:
            c = StoryCluster(
                cluster_id=f"cid-{k}", headline=f"Headline for {k}", original_headline=f"Headline for {k}",
                neutral_summary="Short RSS teaser.", primary_url=f"https://example.com/{k}",
                sources=["Source"], all_urls=[{"source": "Source", "url": f"https://example.com/{k}", "title": k}],
                category=k, trust_tier="editorial", published_at="2026-12-28T00:00:00+00:00",
                source_count=1, verification_status="single-source",
            )
            sections[k] = [ScoredCluster(cluster=c, relevance_score=8.0, beat=k, sub_tag="doing", matched_topics=[], is_learning=False, kept=True, decision_reason="ok")]

        class FakeLLM:
            enabled = True
            mode_label = "llm:gemini"
            last_error = None
            calls = 0

            def generate_json(self, sys_p, user_p):
                self.calls += 1
                items = json.loads(user_p.split(":\n", 1)[1])
                return {
                    "tldr": ["B1", "B2", "B3", "B4"],
                    "notes": [
                        {
                            "id": i["id"],
                            "summary": f"Original short summary written in our own words for {i['beat']} developments today.",
                            "why_it_matters": f"Custom impact note for {i['beat']}",
                        }
                        for i in items
                    ],
                }

        fake_llm = FakeLLM()
        report, _ = EditorAgent().run(
            sections=sections,
            beat_labels={k: k.title() for k in keys},
            filtered_noise=[],
            prior_logs=[],
            profile={},
            stats={"feed_count": 45, "total_published": 11, "raw_collected": 100, "noise_reduction_pct": 89},
            llm=fake_llm,
            enrich_live=False,
        )
        self.assertEqual(fake_llm.calls, 1)
        self.assertEqual(report.llm_mode, "llm:gemini")
        for k in keys:
            self.assertIn("Original short summary", report.sections[k][0].brief_paragraphs[0])
            self.assertEqual(report.sections[k][0].why_it_matters, f"Custom impact note for {k}")

    def test_relevance_filter_handles_missing_score_and_malformed_llm_rows(self) -> None:
        profile = load_json_config("config/profile.json")
        c = StoryCluster(
            cluster_id="cid-1", headline="AI chip startup announces new inference processor",
            original_headline="AI chip startup announces new inference processor",
            neutral_summary="New AI accelerator cuts datacenter latency.",
            primary_url="https://example.com/ai-chip", sources=["TC"],
            all_urls=[{"source": "TC", "url": "https://example.com/ai-chip", "title": "AI chip"}],
            category="ai", trust_tier="editorial", published_at="2027-01-01T01:00:00+00:00",
            source_count=1, verification_status="single-source",
        )

        class MissingScoreLLM:
            enabled = True
            mode_label = "llm:gemini"
            last_error = None

            def generate_json(self, sys_p, user_p):
                return {
                    "items": [
                        "malformed-entry",
                        {"id": "cid-1", "beat": "ai", "sub_tag": "fastest"},
                    ]
                }

        sections, _, log = RelevanceFilterAgent().run([c], profile, llm=MissingScoreLLM())
        self.assertEqual(len(sections["ai"]), 1)
        self.assertEqual(sections["ai"][0].sub_tag, "fastest")
        self.assertEqual(log.mode, "llm:gemini")


if __name__ == "__main__":
    unittest.main()
