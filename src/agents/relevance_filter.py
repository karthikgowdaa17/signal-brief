"""Agent 3: Relevance Filter Agent.

Scores every deduplicated event cluster strictly against the user's profile
(`config/profile.json`), blocks muted noise keywords, separates daily signals
from learning deep-dives, and keeps an auditable drop log.
"""

from __future__ import annotations

import math
import re
import time
from datetime import datetime, timezone
from typing import Any

from ..llm import FreeLLMClient
from ..models import AgentStepLog, ScoredCluster, StoryCluster
from .collector import parse_timestamp

_LEARNING_INDICATORS = (
    "guide", "tutorial", "deep dive", "deep-dive", "how to", "how we", "explained",
    "primer", "architecture", "lessons learned", "postmortem", "mental model",
    "step by step", "from scratch", "build your own", "internals", "handbook",
    "course", "cheat sheet", "benchmark", "comparison", "why ", "understanding ",
)


def _keyword_in_text(keyword: str, text_lower: str) -> bool:
    kw = keyword.lower().strip()
    if not kw:
        return False
    if " " in kw or "-" in kw:
        return kw in text_lower
    return bool(re.search(rf"\b{re.escape(kw)}\b", text_lower))


class RelevanceFilterAgent:
    """Role: Score stories against personal interests & learning goals, drop noise."""

    name = "Relevance Filter Agent"
    role = "Scores against personal interests, boosts learning value, and blocks noise"

    def run(
        self,
        clusters: list[StoryCluster],
        profile: dict[str, Any],
        llm: FreeLLMClient | None = None,
    ) -> tuple[list[ScoredCluster], list[ScoredCluster], list[ScoredCluster], AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        interests = profile.get("interests", [])
        learning_goals = profile.get("learning_goals", [])
        muted_keywords = [k.lower().strip() for k in profile.get("muted_keywords", []) if k.strip()]
        max_signals = int(profile.get("max_signals", 7))
        max_learning = int(profile.get("max_learning", 3))
        min_score = float(profile.get("min_relevance_score", 3.0))

        now = datetime.now(timezone.utc)
        scored_all: list[ScoredCluster] = []
        muted_count = 0

        for cluster in clusters:
            title_lower = cluster.headline.lower()
            body_lower = f"{cluster.headline} {cluster.neutral_summary}".lower()

            # Hard mute filter first — instant noise block
            muted_hit = next((kw for kw in muted_keywords if _keyword_in_text(kw, body_lower)), None)
            if muted_hit:
                muted_count += 1
                scored_all.append(
                    ScoredCluster(
                        cluster=cluster,
                        relevance_score=0.0,
                        matched_topics=[],
                        is_learning=False,
                        kept=False,
                        decision_reason=f"Blocked by muted topic: '{muted_hit}'",
                        read_minutes=1,
                    )
                )
                continue

            # Weighted interest matching (title counts stronger than summary)
            score = 0.0
            matched_topics: list[str] = []
            for interest in interests:
                weight = float(interest.get("weight", 1.0))
                topic_hits = 0
                for kw in interest.get("keywords", []):
                    if _keyword_in_text(kw, title_lower):
                        score += 1.6 * weight
                        topic_hits += 1
                    elif _keyword_in_text(kw, body_lower):
                        score += 0.75 * weight
                        topic_hits += 1
                if topic_hits > 0:
                    matched_topics.append(interest["topic"])

            # Check learning goal & tutorial signals (avoid putting breaking news like "Python security patch" in Learning)
            goal_hits = [g for g in learning_goals if _keyword_in_text(g, body_lower)]
            specific_goal_hits = [g for g in goal_hits if " " in g.strip()]
            has_tutorial_shape = any(ind in title_lower for ind in _LEARNING_INDICATORS)
            is_news_alert = any(
                w in title_lower
                for w in ("security patch", "vulnerability", "outage", "acquisition", "lawsuit", "raises ", "expands ")
            )
            is_learning = not is_news_alert and (
                cluster.category == "learning"
                or cluster.trust_tier in {"tutorial", "expert-blog"}
                or has_tutorial_shape
                or bool(specific_goal_hits)
            )
            if goal_hits:
                score += 1.8 if is_learning else 1.0
            elif has_tutorial_shape:
                score += 0.8

            # Corroboration & trust boost
            if cluster.verification_status == "multi-source":
                score += 1.6
            elif cluster.verification_status == "primary-source":
                score += 1.0
            elif cluster.trust_tier == "editorial":
                score += 0.4

            # Mild recency boost (decays over 72h)
            age_hours = max(0.0, (now - parse_timestamp(cluster.published_at)).total_seconds() / 3600.0)
            score += max(0.0, 1.0 - (age_hours / 72.0))

            # Penalize clickbait slightly
            if cluster.clickbait_flags:
                score -= min(1.5, 0.6 * len(cluster.clickbait_flags))

            # Compress cleanly into 0..10 range with smooth curve
            normalized = round(min(10.0, max(0.0, 10.0 * (1.0 - math.exp(-score / 5.0)))), 1)
            est_minutes = 4 if is_learning else (2 if len(cluster.neutral_summary) > 180 else 1)

            reason = (
                f"Matched {', '.join(matched_topics[:2])}"
                if matched_topics
                else ("Matches learning format" if is_learning else "Low overlap with profile interests")
            )
            if cluster.verification_status == "multi-source":
                reason += f" • {cluster.source_count} sources confirmed"
            elif goal_hits:
                reason += f" • goal: {goal_hits[0]}"

            scored_all.append(
                ScoredCluster(
                    cluster=cluster,
                    relevance_score=normalized,
                    matched_topics=matched_topics,
                    is_learning=is_learning,
                    kept=False,
                    decision_reason=reason,
                    read_minutes=est_minutes,
                )
            )

        # Optional 1-call LLM re-ranking of top candidates
        mode = "heuristic"
        candidates = sorted(
            [s for s in scored_all if s.relevance_score > 0],
            key=lambda x: x.relevance_score,
            reverse=True,
        )[:25]
        if llm and llm.enabled and candidates:
            ok, llm_err = self._rerank_with_llm(candidates, profile, llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM re-rank failed; using deterministic relevance scores.")
            elif ok:
                mode = llm.mode_label
                notes.append(f"LLM re-ranked {len(candidates)} candidate stories against your profile.")

        # Split into Learning Picks vs Top Signals within daily caps
        ranked = sorted(scored_all, key=lambda x: x.relevance_score, reverse=True)
        top_signals: list[ScoredCluster] = []
        learning_picks: list[ScoredCluster] = []
        dropped: list[ScoredCluster] = []

        for item in ranked:
            if item.decision_reason.startswith("Blocked by muted topic"):
                dropped.append(item)
                continue
            if item.relevance_score < min_score:
                item.decision_reason = f"Below threshold ({item.relevance_score:.1f} < {min_score:.1f})"
                dropped.append(item)
                continue

            if item.is_learning and len(learning_picks) < max_learning:
                item.kept = True
                learning_picks.append(item)
            elif len(top_signals) < max_signals:
                item.kept = True
                top_signals.append(item)
            else:
                item.decision_reason = f"Over daily reading cap (score {item.relevance_score:.1f})"
                dropped.append(item)

        notes.append(
            f"Kept {len(top_signals)} signals + {len(learning_picks)} learning picks; "
            f"filtered out {len(dropped)} items ({muted_count} hard-muted)."
        )
        duration_ms = int((time.perf_counter() - t0) * 1000)
        log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(clusters),
            items_out=len(top_signals) + len(learning_picks),
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )
        return top_signals, learning_picks, dropped, log

    def _rerank_with_llm(
        self,
        candidates: list[ScoredCluster],
        profile: dict[str, Any],
        llm: FreeLLMClient,
    ) -> tuple[bool, str | None]:
        compact = [
            {
                "id": s.cluster.cluster_id,
                "headline": s.cluster.headline,
                "summary": s.cluster.neutral_summary[:160],
                "base_score": s.relevance_score,
                "is_learning": s.is_learning,
            }
            for s in candidates
        ]
        user_profile_summary = {
            "role": profile.get("role", ""),
            "location": profile.get("location", ""),
            "topics": [i["topic"] for i in profile.get("interests", [])],
            "learning_goals": profile.get("learning_goals", []),
        }
        system_prompt = (
            "You are a strict Relevance Filter Agent protecting a busy human's attention. "
            "Score each story 0.0-10.0 strictly against the reader's profile and learning goals. "
            "Penalize fluff/rumors/ads; boost practical engineering, verified news, and reusable concepts. "
            'Return strict JSON: {"scores": [{"id": "...", "score": 8.2, "is_learning": false, "reason": "short reason"}]}'
        )
        result = llm.generate_json(
            system_prompt,
            f"Profile: {user_profile_summary}\nStories: {compact}",
        )
        if not isinstance(result, dict) or "scores" not in result:
            return False, llm.last_error or "Invalid LLM JSON schema in RelevanceFilterAgent"

        by_id = {s.cluster.cluster_id: s for s in candidates}
        for row in result.get("scores", []):
            cid = row.get("id")
            if cid in by_id:
                try:
                    by_id[cid].relevance_score = round(min(10.0, max(0.0, float(row["score"]))), 1)
                except (TypeError, ValueError):
                    pass
                if isinstance(row.get("is_learning"), bool):
                    by_id[cid].is_learning = row["is_learning"]
                if row.get("reason"):
                    by_id[cid].decision_reason = str(row["reason"]).strip()
        return True, None
