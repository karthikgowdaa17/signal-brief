"""Typed data contracts passed between the newsroom pipeline stages."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RawItem:
    """Normalized story collected from an RSS/Atom/RDF feed."""

    id: str
    title: str
    url: str
    summary: str
    source: str
    category: str  # beat hint: ai|tech|world|india|markets|science|cyber
    trust_tier: str
    published_at: str  # ISO-8601 UTC string

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StoryCluster:
    """Deduplicated event cluster produced by the Fact & Dedupe Desk."""

    cluster_id: str
    headline: str
    original_headline: str
    neutral_summary: str
    primary_url: str
    sources: list[str]
    all_urls: list[dict[str, str]]
    category: str
    trust_tier: str
    published_at: str
    source_count: int
    verification_status: str  # multi-source|primary-source|single-source|opinion
    clickbait_flags: list[str] = field(default_factory=list)
    fact_check_note: str = ""
    merged_items: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoredCluster:
    """Story classified into a newsroom section with rich brief paragraphs."""

    cluster: StoryCluster
    relevance_score: float
    beat: str  # ai|tech|world|india|markets|science|cyber
    sub_tag: str
    matched_topics: list[str]
    is_learning: bool
    kept: bool
    decision_reason: str
    why_it_matters: str = ""
    brief_paragraphs: list[str] = field(default_factory=list)
    key_points: list[str] = field(default_factory=list)
    learning_takeaway: str = ""
    read_minutes: int = 2

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentStepLog:
    """Internal audit record saved to Markdown archive & Actions summary (not shown to public readers)."""

    agent_name: str
    role: str
    mode: str
    items_in: int
    items_out: int
    duration_ms: int
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BriefingReport:
    """Final published edition containing all 7 reader-facing news sections."""

    generated_at: str
    briefing_date: str
    reader_name: str
    llm_mode: str
    estimated_read_minutes: int
    tldr_bullets: list[str]
    sections: dict[str, list[ScoredCluster]]
    beat_labels: dict[str, str]
    filtered_noise: list[ScoredCluster]
    stats: dict[str, Any]
    agent_logs: list[AgentStepLog]
    site_title: str = "PulseBrief"
    site_tagline: str = "Clear briefings on AI, Technology, Geopolitics, Markets, Science & Digital Safety — updated daily."

    def public_dict(self) -> dict[str, Any]:
        """Reader-facing JSON payload (omits internal agent logs & noise lists)."""
        return {
            "generated_at": self.generated_at,
            "briefing_date": self.briefing_date,
            "site_title": self.site_title,
            "site_tagline": self.site_tagline,
            "estimated_read_minutes": self.estimated_read_minutes,
            "tldr_bullets": self.tldr_bullets,
            "beat_labels": self.beat_labels,
            "sections": {
                key: [item.to_dict() for item in items]
                for key, items in self.sections.items()
            },
            "stats": {
                "feed_count": self.stats.get("feed_count", 0),
                "total_published": sum(len(v) for v in self.sections.values()),
            },
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.public_dict()
        data["reader_name"] = self.reader_name
        data["llm_mode"] = self.llm_mode
        data["filtered_noise"] = [item.to_dict() for item in self.filtered_noise]
        data["stats"] = self.stats
        data["agent_logs"] = [log.to_dict() for log in self.agent_logs]
        return data
