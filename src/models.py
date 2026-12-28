"""Typed data contracts passed between the four specialized agents."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RawItem:
    """Normalized story collected by the Collector Agent from an RSS/Atom feed."""

    id: str
    title: str
    url: str
    summary: str
    source: str
    category: str
    trust_tier: str
    published_at: str  # ISO-8601 UTC string

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StoryCluster:
    """Deduplicated event cluster produced by the Deduplicator & Fact-Checker Agent."""

    cluster_id: str
    headline: str
    original_headline: str
    neutral_summary: str
    primary_url: str
    sources: list[str]
    all_urls: list[dict[str, str]]  # [{"source": ..., "url": ..., "title": ...}]
    category: str
    trust_tier: str
    published_at: str
    source_count: int
    verification_status: str  # "multi-source" | "primary-source" | "single-source" | "opinion"
    clickbait_flags: list[str] = field(default_factory=list)
    fact_check_note: str = ""
    merged_items: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScoredCluster:
    """Cluster evaluated against the user's profile by the Relevance Filter Agent."""

    cluster: StoryCluster
    relevance_score: float  # 0.0 to 10.0
    matched_topics: list[str]
    is_learning: bool
    kept: bool
    decision_reason: str
    why_it_matters: str = ""
    learning_takeaway: str = ""
    read_minutes: int = 2

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


@dataclass
class AgentStepLog:
    """Audit record documenting exactly what one agent received, did, and handed off."""

    agent_name: str
    role: str
    mode: str  # "heuristic" | "llm:gemini" | "llm:groq" | ...
    items_in: int
    items_out: int
    duration_ms: int
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BriefingReport:
    """Final 3-minute briefing produced by the Morning Editor Agent."""

    generated_at: str  # ISO-8601 UTC string
    briefing_date: str  # YYYY-MM-DD (local/display)
    reader_name: str
    llm_mode: str
    estimated_read_minutes: int
    tldr_bullets: list[str]
    top_signals: list[ScoredCluster]
    learning_picks: list[ScoredCluster]
    filtered_noise: list[ScoredCluster]
    stats: dict[str, Any]
    agent_logs: list[AgentStepLog]

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "briefing_date": self.briefing_date,
            "reader_name": self.reader_name,
            "llm_mode": self.llm_mode,
            "estimated_read_minutes": self.estimated_read_minutes,
            "tldr_bullets": self.tldr_bullets,
            "top_signals": [item.to_dict() for item in self.top_signals],
            "learning_picks": [item.to_dict() for item in self.learning_picks],
            "filtered_noise": [item.to_dict() for item in self.filtered_noise],
            "stats": self.stats,
            "agent_logs": [log.to_dict() for log in self.agent_logs],
        }
