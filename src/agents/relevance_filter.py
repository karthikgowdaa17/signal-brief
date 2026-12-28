"""Agent 3: Beat Classifier & Risk Analyst Agent.

Assigns every deduplicated event to one of three newsroom desks:
  - `ai`    (sub-tags: fastest | slowest | risk | doing)
  - `tech`  (sub-tags: company | industry)
  - `world` (sub-tags: conflict | politics | concern)

Hard-blocks noise (quizzes, celebrity gossip, crypto spam, coupons), enforces
per-source diversity so no single outlet floods a section, and keeps an
auditable transparency log of everything filtered out.
"""

from __future__ import annotations

import math
import re
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from ..llm import FreeLLMClient
from ..models import AgentStepLog, ScoredCluster, StoryCluster
from .collector import parse_timestamp


def _kw_count(keywords: list[str], text_lower: str) -> tuple[int, list[str]]:
    hits: list[str] = []
    for kw in keywords:
        token = kw.lower().strip()
        if not token:
            continue
        matched = (
            token in text_lower
            if (" " in token or "-" in token or ":" in token)
            else bool(re.search(rf"\b{re.escape(token)}\b", text_lower))
        )
        if matched:
            hits.append(token)
    return len(hits), hits


def _classify_ai_dimension(title_lower: str, body_lower: str, dims: dict[str, list[str]]) -> str:
    scores = {}
    for dim in ("risk", "slowest", "fastest"):
        t_cnt, _ = _kw_count(dims.get(dim, []), title_lower)
        b_cnt, _ = _kw_count(dims.get(dim, []), body_lower)
        scores[dim] = t_cnt * 2.2 + b_cnt * 0.9
    best_dim, best_score = max(scores.items(), key=lambda kv: kv[1])
    return best_dim if best_score >= 1.5 else "doing"


def _classify_world_dimension(title_lower: str, body_lower: str, dims: dict[str, list[str]]) -> str:
    scores = {}
    for dim in ("conflict", "economy_concerns", "politics"):
        t_cnt, _ = _kw_count(dims.get(dim, []), title_lower)
        b_cnt, _ = _kw_count(dims.get(dim, []), body_lower)
        scores[dim] = t_cnt * 2.2 + b_cnt * 0.9
    best_dim, best_score = max(scores.items(), key=lambda kv: kv[1])
    if best_score < 1.2:
        return "politics"
    return "concern" if best_dim == "economy_concerns" else best_dim


def _classify_tech_dimension(title_lower: str, body_lower: str) -> str:
    company_kws = [
        "google", "alphabet", "apple", "microsoft", "meta", "amazon", "nvidia",
        "amd", "intel", "tsmc", "samsung", "tesla", "spacex", "netflix", "uber",
        "openai", "anthropic", "infosys", "tcs", "reliance", "flipkart", "startup",
        "funding", "ipo", "acquisition", "merger", "layoff", "layoffs", "earnings",
        "revenue", "billion", "million", "deal", "ceo",
    ]
    cnt, _ = _kw_count(company_kws, f"{title_lower} {body_lower}")
    return "company" if cnt >= 1 else "industry"


class RelevanceFilterAgent:
    """Role: Assign newsroom beats, AI speed/risk tags, conflict watch, and block noise."""

    name = "Beat Classifier & Risk Analyst Agent"
    role = "Categorizes AI (fastest/slowest/risks), Tech & Companies, and Geopolitics/Conflicts"

    def run(
        self,
        clusters: list[StoryCluster],
        profile: dict[str, Any],
        llm: FreeLLMClient | None = None,
    ) -> tuple[list[ScoredCluster], list[ScoredCluster], list[ScoredCluster], list[ScoredCluster], AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        beats_cfg = profile.get("beats", {})
        ai_dims = profile.get("ai_dimensions", {})
        world_dims = profile.get("world_dimensions", {})
        muted_keywords = [k.lower().strip() for k in profile.get("muted_keywords", []) if k.strip()]

        max_ai = int(profile.get("max_ai_stories", 8))
        max_tech = int(profile.get("max_tech_stories", 8))
        max_world = int(profile.get("max_world_stories", 10))
        max_per_source = int(profile.get("max_per_source", 3))
        min_score = float(profile.get("min_relevance_score", 2.2))

        now = datetime.now(timezone.utc)
        scored_all: list[ScoredCluster] = []
        muted_count = 0

        for cluster in clusters:
            title_lower = cluster.headline.lower()
            body_lower = f"{cluster.headline} {cluster.neutral_summary}".lower()

            muted_hit = next(
                (kw for kw in muted_keywords if _kw_count([kw], body_lower)[0] > 0), None
            )
            if muted_hit:
                muted_count += 1
                scored_all.append(
                    ScoredCluster(
                        cluster=cluster,
                        relevance_score=0.0,
                        beat=cluster.category if cluster.category in ("ai", "tech", "world") else "tech",
                        sub_tag="filtered",
                        matched_topics=[],
                        is_learning=False,
                        kept=False,
                        decision_reason=f"Blocked noise: '{muted_hit}'",
                        read_minutes=1,
                    )
                )
                continue

            # Score each newsroom beat (title weighted heavier than body + slight feed beat hint)
            beat_scores: dict[str, float] = {}
            beat_hits: dict[str, list[str]] = {}
            for beat_key in ("ai", "tech", "world"):
                kws = beats_cfg.get(beat_key, {}).get("keywords", [])
                t_cnt, t_hits = _kw_count(kws, title_lower)
                b_cnt, b_hits = _kw_count(kws, body_lower)
                hint_bonus = 1.6 if cluster.category == beat_key else 0.0
                beat_scores[beat_key] = t_cnt * 2.1 + b_cnt * 0.75 + hint_bonus
                beat_hits[beat_key] = list(dict.fromkeys([*t_hits, *b_hits]))

            chosen_beat = max(beat_scores.items(), key=lambda kv: kv[1])[0]
            raw_score = beat_scores[chosen_beat]

            # Strong world/conflict news should stay in world even if feed was general tech
            if beat_scores["world"] >= 4.0 and chosen_beat == "tech":
                chosen_beat = "world"

            # Assign sub-tag for the chosen beat
            if chosen_beat == "ai":
                sub_tag = _classify_ai_dimension(title_lower, body_lower, ai_dims)
                if sub_tag in ("fastest", "slowest", "risk"):
                    raw_score += 1.2
            elif chosen_beat == "world":
                sub_tag = _classify_world_dimension(title_lower, body_lower, world_dims)
                if sub_tag == "conflict":
                    raw_score += 1.8
                elif sub_tag == "concern":
                    raw_score += 1.0
            else:
                sub_tag = _classify_tech_dimension(title_lower, body_lower)
                if sub_tag == "company":
                    raw_score += 0.8

            # Corroboration & trust boosts
            if cluster.verification_status == "multi-source":
                raw_score += 2.2
            elif cluster.verification_status == "primary-source":
                raw_score += 1.2
            elif cluster.trust_tier == "editorial":
                raw_score += 0.6

            # Freshness bonus (stronger for breaking world/tech news)
            age_hours = max(0.0, (now - parse_timestamp(cluster.published_at)).total_seconds() / 3600.0)
            raw_score += max(0.0, 1.8 * (1.0 - age_hours / 72.0))

            if cluster.clickbait_flags:
                raw_score -= min(1.5, 0.5 * len(cluster.clickbait_flags))

            normalized = round(min(10.0, max(0.0, 10.0 * (1.0 - math.exp(-raw_score / 5.5)))), 1)
            est_minutes = 2 if len(cluster.neutral_summary) > 160 else 1

            label = beats_cfg.get(chosen_beat, {}).get("label", chosen_beat.title())
            reason = f"{label} ({sub_tag})"
            if cluster.verification_status == "multi-source":
                reason += f" · {cluster.source_count} sources confirmed"

            scored_all.append(
                ScoredCluster(
                    cluster=cluster,
                    relevance_score=normalized,
                    beat=chosen_beat,
                    sub_tag=sub_tag,
                    matched_topics=beat_hits[chosen_beat][:4],
                    is_learning=False,
                    kept=False,
                    decision_reason=reason,
                    read_minutes=est_minutes,
                )
            )

        # Optional 1-call LLM classification & importance check on top candidates
        mode = "heuristic"
        candidates = sorted(
            [s for s in scored_all if s.relevance_score > 0],
            key=lambda x: x.relevance_score,
            reverse=True,
        )[:32]
        if llm and llm.enabled and candidates:
            ok, llm_err = self._classify_with_llm(candidates, llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM classification unavailable; kept deterministic beat assignments.")
            elif ok:
                mode = llm.mode_label
                notes.append(f"LLM reviewed & refined beats/risk tags for {len(candidates)} top stories.")

        # Select balanced stories per beat while enforcing per-source diversity
        ai_stories: list[ScoredCluster] = []
        tech_stories: list[ScoredCluster] = []
        world_stories: list[ScoredCluster] = []
        dropped: list[ScoredCluster] = []

        source_counts: dict[str, Counter[str]] = {
            "ai": Counter(),
            "tech": Counter(),
            "world": Counter(),
        }
        caps = {"ai": max_ai, "tech": max_tech, "world": max_world}
        buckets = {"ai": ai_stories, "tech": tech_stories, "world": world_stories}

        ranked = sorted(scored_all, key=lambda x: x.relevance_score, reverse=True)
        for item in ranked:
            if item.decision_reason.startswith("Blocked noise"):
                dropped.append(item)
                continue
            if item.relevance_score < min_score:
                item.decision_reason = f"Below threshold ({item.relevance_score:.1f} < {min_score:.1f})"
                dropped.append(item)
                continue

            beat = item.beat if item.beat in buckets else "tech"
            bucket = buckets[beat]
            lead_source = item.cluster.sources[0] if item.cluster.sources else "unknown"

            if len(bucket) >= caps[beat]:
                item.decision_reason = f"Section cap reached ({beat}, score {item.relevance_score:.1f})"
                dropped.append(item)
                continue
            if source_counts[beat][lead_source] >= max_per_source:
                item.decision_reason = f"Source diversity cap ({lead_source} in {beat})"
                dropped.append(item)
                continue

            item.kept = True
            bucket.append(item)
            source_counts[beat][lead_source] += 1

        # Also ensure AI section shows balanced dimensions if we have stories
        ai_dims_summary = Counter(s.sub_tag for s in ai_stories)
        world_dims_summary = Counter(s.sub_tag for s in world_stories)
        notes.append(
            f"Published {len(ai_stories)} AI ({dict(ai_dims_summary)}), "
            f"{len(tech_stories)} Tech & Companies, "
            f"{len(world_stories)} World/Geopolitics ({dict(world_dims_summary)})."
        )
        notes.append(f"Filtered out {len(dropped)} items ({muted_count} hard-muted noise).")

        duration_ms = int((time.perf_counter() - t0) * 1000)
        log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(clusters),
            items_out=len(ai_stories) + len(tech_stories) + len(world_stories),
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )
        return ai_stories, tech_stories, world_stories, dropped, log

    def _classify_with_llm(self, candidates: list[ScoredCluster], llm: FreeLLMClient) -> tuple[bool, str | None]:
        compact = [
            {
                "id": s.cluster.cluster_id,
                "headline": s.cluster.headline,
                "summary": s.cluster.neutral_summary[:150],
                "current_beat": s.beat,
                "current_tag": s.sub_tag,
            }
            for s in candidates
        ]
        system_prompt = (
            "You are a Senior Newsroom Beat Classifier & Risk Analyst. "
            "For each story, assign: "
            "beat ('ai', 'tech', or 'world'), "
            "sub_tag (for ai: 'fastest', 'slowest', 'risk', or 'doing'; "
            "for tech: 'company' or 'industry'; "
            "for world: 'conflict', 'politics', or 'concern'), "
            "and importance score (0.0-10.0). "
            'Return strict JSON: {"items": [{"id": "...", "beat": "ai", "sub_tag": "risk", "score": 8.4}]}'
        )
        result = llm.generate_json(system_prompt, f"Classify these stories:\n{compact}")
        if not isinstance(result, dict) or "items" not in result:
            return False, llm.last_error or "Invalid LLM JSON schema in RelevanceFilterAgent"

        by_id = {s.cluster.cluster_id: s for s in candidates}
        valid_tags = {
            "ai": {"fastest", "slowest", "risk", "doing"},
            "tech": {"company", "industry"},
            "world": {"conflict", "politics", "concern"},
        }
        for row in result.get("items", []):
            cid = row.get("id")
            if cid not in by_id:
                continue
            beat = str(row.get("beat", "")).lower()
            tag = str(row.get("sub_tag", "")).lower()
            if beat in valid_tags:
                by_id[cid].beat = beat
                if tag in valid_tags[beat]:
                    by_id[cid].sub_tag = tag
            try:
                by_id[cid].relevance_score = round(min(10.0, max(0.0, float(row["score"]))), 1)
            except (TypeError, ValueError):
                pass
        return True, None
