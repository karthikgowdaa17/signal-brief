"""Agent 4: Morning Editor Agent.

Synthesizes the filtered signals and learning picks into a calm, 3-minute
briefing with an executive TL;DR, personalized "Why it matters" lines, and
actionable learning takeaways.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from ..llm import FreeLLMClient
from ..models import AgentStepLog, BriefingReport, ScoredCluster


def _heuristic_why_it_matters(item: ScoredCluster) -> str:
    topic = item.matched_topics[0] if item.matched_topics else item.cluster.category.replace("-", " ").title()
    if item.cluster.verification_status == "multi-source":
        return f"Key update in {topic}, corroborated across {item.cluster.source_count} outlets."
    if item.cluster.verification_status == "primary-source":
        return f"Direct primary-source update relevant to {topic}."
    return f"Worth scanning for {topic} — {item.cluster.fact_check_note.lower()}"


def _heuristic_learning_takeaway(item: ScoredCluster) -> str:
    topic = item.matched_topics[0] if item.matched_topics else "decision-making"
    title_lower = item.cluster.headline.lower()
    if any(w in title_lower for w in ("how to", "tutorial", "step by step", "guide")):
        return f"Hands-on guide (~{item.read_minutes} min) — save for practice in {topic}."
    if "mental model" in title_lower or "decision" in title_lower:
        return f"Evergreen thinking tool (~{item.read_minutes} min) — useful across work and daily choices."
    if "evaluat" in title_lower or "benchmark" in title_lower or "test" in title_lower:
        return f"Engineering habit (~{item.read_minutes} min) — apply this check before shipping changes."
    return f"Deep-dive pick (~{item.read_minutes} min) to strengthen your grounding in {topic}."


def _build_heuristic_tldr(
    top_signals: list[ScoredCluster],
    learning_picks: list[ScoredCluster],
) -> list[str]:
    bullets: list[str] = []
    for item in top_signals[:2]:
        tag = item.matched_topics[0] if item.matched_topics else "Signal"
        bullets.append(f"{tag}: {item.cluster.headline}")
    if learning_picks:
        bullets.append(f"Learning pick: {learning_picks[0].cluster.headline}")
    elif len(top_signals) >= 3:
        tag = top_signals[2].matched_topics[0] if top_signals[2].matched_topics else "Signal"
        bullets.append(f"{tag}: {top_signals[2].cluster.headline}")
    if not bullets:
        bullets.append("Quiet morning: nothing cleared your signal threshold today.")
    return bullets


class EditorAgent:
    """Role: Compose a calm, 3-minute daily briefing with clear takeaways."""

    name = "Morning Editor Agent"
    role = "Synthesizes the 3-minute TL;DR, 'Why it matters', and learning takeaways"

    def run(
        self,
        top_signals: list[ScoredCluster],
        learning_picks: list[ScoredCluster],
        filtered_noise: list[ScoredCluster],
        prior_logs: list[AgentStepLog],
        profile: dict[str, Any],
        stats: dict[str, Any],
        llm: FreeLLMClient | None = None,
        briefing_date: str | None = None,
    ) -> tuple[BriefingReport, AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        # Populate grounded defaults first
        for item in top_signals:
            item.why_it_matters = _heuristic_why_it_matters(item)
        for item in learning_picks:
            item.why_it_matters = _heuristic_why_it_matters(item)
            item.learning_takeaway = _heuristic_learning_takeaway(item)
        tldr_bullets = _build_heuristic_tldr(top_signals, learning_picks)

        mode = "heuristic"
        kept = top_signals + learning_picks
        if llm and llm.enabled and kept:
            new_tldr, llm_err = self._polish_with_llm(top_signals, learning_picks, profile, llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM synthesis unavailable; used grounded heuristic briefing.")
            else:
                if new_tldr:
                    tldr_bullets = new_tldr
                mode = llm.mode_label
                notes.append(f"LLM edited {len(kept)} kept stories and wrote the 3-bullet TL;DR.")
        else:
            notes.append(f"Composed grounded briefing for {len(top_signals)} signals and {len(learning_picks)} learning picks.")

        now = datetime.now(timezone.utc)
        display_date = briefing_date or now.strftime("%Y-%m-%d")
        est_read = max(1, min(6, round(sum(s.read_minutes for s in kept) * 0.4) or 1))
        if not kept:
            est_read = 1

        duration_ms = int((time.perf_counter() - t0) * 1000)
        editor_log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(kept),
            items_out=1,
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )

        # Determine overall LLM mode label
        all_logs = [*prior_logs, editor_log]
        llm_modes = sorted({l.mode for l in all_logs if l.mode.startswith("llm:")})
        overall_mode = llm_modes[0] if llm_modes else "heuristic"

        report = BriefingReport(
            generated_at=now.isoformat(),
            briefing_date=display_date,
            reader_name=profile.get("name", "Morning Reader"),
            llm_mode=overall_mode,
            estimated_read_minutes=est_read,
            tldr_bullets=tldr_bullets,
            top_signals=top_signals,
            learning_picks=learning_picks,
            filtered_noise=filtered_noise,
            stats=stats,
            agent_logs=all_logs,
        )
        return report, editor_log

    def _polish_with_llm(
        self,
        top_signals: list[ScoredCluster],
        learning_picks: list[ScoredCluster],
        profile: dict[str, Any],
        llm: FreeLLMClient,
    ) -> tuple[list[str], str | None]:
        kept = [
            {
                "id": s.cluster.cluster_id,
                "section": "learning" if s in learning_picks else "signal",
                "headline": s.cluster.headline,
                "summary": s.cluster.neutral_summary[:240],
                "sources": s.cluster.sources,
            }
            for s in (*top_signals, *learning_picks)
        ]
        system_prompt = (
            "You are a calm, sharp Morning Briefing Editor. Write concisely like a trusted friend. "
            "Never hype, exaggerate, or invent facts not present in the provided summaries. "
            "Provide: (1) exactly 3 crisp TL;DR bullets connecting today's themes, "
            "(2) a 1-sentence 'why_it_matters' tailored to the reader for each story, "
            "(3) a 1-sentence 'learning_takeaway' for learning items. "
            'Return strict JSON: {"tldr": ["...", "...", "..."], "notes": [{"id": "...", "why_it_matters": "...", "learning_takeaway": "..."}]}'
        )
        user_prompt = (
            f"Reader: {profile.get('role', 'builder')} ({profile.get('location', 'Global')}). "
            f"Learning goals: {profile.get('learning_goals', [])}.\n"
            f"Stories: {kept}"
        )
        result = llm.generate_json(system_prompt, user_prompt)
        if not isinstance(result, dict):
            return [], llm.last_error or "Invalid LLM JSON schema in EditorAgent"

        by_id = {s.cluster.cluster_id: s for s in (*top_signals, *learning_picks)}
        for row in result.get("notes", []):
            cid = row.get("id")
            if cid in by_id:
                if row.get("why_it_matters"):
                    by_id[cid].why_it_matters = str(row["why_it_matters"]).strip()
                if row.get("learning_takeaway"):
                    by_id[cid].learning_takeaway = str(row["learning_takeaway"]).strip()
        tldr = [str(b).strip() for b in result.get("tldr", []) if str(b).strip()][:3]
        return tldr, None
