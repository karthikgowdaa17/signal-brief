"""Agent 4: Chief News Editor Agent.

Synthesizes the daily public edition covering:
  - What is going on in Tech & Companies
  - AI Pulse: what AI is doing, fastest breakthroughs, slowest bottlenecks, and risks
  - Geopolitics, Global Politics, Conflicts & World Concerns
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from ..llm import FreeLLMClient
from ..models import AgentStepLog, BriefingReport, ScoredCluster

_SUBTAG_LABELS = {
    "fastest": "AI Fastest / Breakthrough",
    "slowest": "AI Slowest / Bottleneck",
    "risk": "AI Risk / Problem for Us",
    "doing": "What AI Is Doing",
    "company": "Company Move",
    "industry": "Tech Industry",
    "conflict": "Conflict / War Watch",
    "politics": "Global Politics",
    "concern": "Global Concern",
}


def _heuristic_context(item: ScoredCluster) -> str:
    tag_label = _SUBTAG_LABELS.get(item.sub_tag, item.beat.title())
    if item.cluster.verification_status == "multi-source":
        return f"{tag_label} — confirmed across {item.cluster.source_count} independent outlets."
    if item.cluster.verification_status == "primary-source":
        return f"{tag_label} — direct primary release from {item.cluster.sources[0]}."
    if item.sub_tag == "risk":
        return "Highlights a real-world safety, privacy, job, or security risk worth watching."
    if item.sub_tag == "slowest":
        return "Signals friction, cost, compute, or rollout limits slowing AI progress."
    if item.sub_tag == "fastest":
        return "Tracks rapid capability, product, or adoption momentum in AI."
    if item.sub_tag == "conflict":
        return "Key military or escalation update — follow multi-source reporting carefully."
    return f"{tag_label} — reported by {item.cluster.sources[0]}."


def _build_situation_report(
    ai_stories: list[ScoredCluster],
    tech_stories: list[ScoredCluster],
    world_stories: list[ScoredCluster],
) -> list[str]:
    bullets: list[str] = []
    if ai_stories:
        bullets.append(f"AI Pulse: {ai_stories[0].cluster.headline}")
    if tech_stories:
        bullets.append(f"Tech & Companies: {tech_stories[0].cluster.headline}")
    if world_stories:
        conflict_lead = next((w for w in world_stories if w.sub_tag == "conflict"), world_stories[0])
        bullets.append(f"World & Geopolitics: {conflict_lead.cluster.headline}")
    if not bullets:
        bullets.append("Quiet edition: no major stories cleared the wire threshold today.")
    return bullets


class EditorAgent:
    """Role: Compose the front-page Situation Report and crisp per-story context."""

    name = "Chief News Editor Agent"
    role = "Writes the front-page Situation Report covering AI, Tech Companies & World Affairs"

    def run(
        self,
        ai_stories: list[ScoredCluster],
        tech_stories: list[ScoredCluster],
        world_stories: list[ScoredCluster],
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

        all_kept = [*ai_stories, *tech_stories, *world_stories]
        for item in all_kept:
            item.why_it_matters = _heuristic_context(item)
        tldr_bullets = _build_situation_report(ai_stories, tech_stories, world_stories)

        mode = "heuristic"
        if llm and llm.enabled and all_kept:
            new_tldr, llm_err = self._polish_with_llm(ai_stories, tech_stories, world_stories, llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM synthesis unavailable; kept grounded heuristic briefing.")
            else:
                if new_tldr:
                    tldr_bullets = new_tldr
                mode = llm.mode_label
                notes.append(f"LLM wrote Situation Report & plain-English takeaways for {len(all_kept)} stories.")
        else:
            notes.append(
                f"Edited front page: {len(ai_stories)} AI, {len(tech_stories)} Tech & Companies, "
                f"{len(world_stories)} World & Geopolitics stories."
            )

        now = datetime.now(timezone.utc)
        display_date = briefing_date or now.strftime("%Y-%m-%d")
        est_read = max(2, min(7, round(len(all_kept) * 0.25) or 2))

        duration_ms = int((time.perf_counter() - t0) * 1000)
        editor_log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(all_kept),
            items_out=1,
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )

        all_logs = [*prior_logs, editor_log]
        llm_modes = sorted({l.mode for l in all_logs if l.mode.startswith("llm:")})
        overall_mode = llm_modes[0] if llm_modes else "heuristic"

        report = BriefingReport(
            generated_at=now.isoformat(),
            briefing_date=display_date,
            site_title=profile.get("site_title", "PulseBrief"),
            site_tagline=profile.get(
                "site_tagline",
                "AI, Tech Industry & Global Affairs — Distilled by 4 Newsroom Agents",
            ),
            reader_name=profile.get("name", "Global Reader"),
            llm_mode=overall_mode,
            estimated_read_minutes=est_read,
            tldr_bullets=tldr_bullets,
            ai_stories=ai_stories,
            tech_stories=tech_stories,
            world_stories=world_stories,
            filtered_noise=filtered_noise,
            stats=stats,
            agent_logs=all_logs,
        )
        return report, editor_log

    def _polish_with_llm(
        self,
        ai_stories: list[ScoredCluster],
        tech_stories: list[ScoredCluster],
        world_stories: list[ScoredCluster],
        llm: FreeLLMClient,
    ) -> tuple[list[str], str | None]:
        compact = [
            {
                "id": s.cluster.cluster_id,
                "beat": s.beat,
                "sub_tag": s.sub_tag,
                "headline": s.cluster.headline,
                "summary": s.cluster.neutral_summary[:200],
            }
            for s in (*ai_stories[:8], *tech_stories[:8], *world_stories[:10])
        ]
        system_prompt = (
            "You are the Chief Editor of PulseBrief, a calm, authoritative public news page covering "
            "AI (what it's doing, fastest breakthroughs, slowest bottlenecks, and real-world risks), "
            "Tech & Companies, and Geopolitics/World Conflicts. "
            "Never exaggerate or invent facts outside the provided summaries. "
            "Return strict JSON: "
            '{"tldr": ["1 crisp AI summary sentence", "1 crisp Tech/Companies sentence", "1 crisp World/Geopolitics sentence"], '
            '"notes": [{"id": "...", "why_it_matters": "1 concise plain-English sentence explaining impact"}]}'
        )
        result = llm.generate_json(system_prompt, f"Stories:\n{compact}")
        if not isinstance(result, dict):
            return [], llm.last_error or "Invalid LLM JSON schema in EditorAgent"

        by_id = {s.cluster.cluster_id: s for s in (*ai_stories, *tech_stories, *world_stories)}
        for row in result.get("notes", []):
            cid = row.get("id")
            if cid in by_id and row.get("why_it_matters"):
                by_id[cid].why_it_matters = str(row["why_it_matters"]).strip()
        tldr = [str(b).strip() for b in result.get("tldr", []) if str(b).strip()][:3]
        return tldr, None
