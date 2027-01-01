"""Chief News Editor module (copyright-safe original AI summaries + links).

Never scrapes or republishes verbatim paragraphs from publisher article pages.
Uses only clean RSS headline/teaser metadata as grounding context and asks
Gemini to write short, original 2-sentence summaries in its own words, plus a
concise 'Why it matters' note and direct link back to the original publisher.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

from ..llm import FreeLLMClient
from ..models import AgentStepLog, BriefingReport, ScoredCluster
from .collector import is_boilerplate_text

_SUBTAG_LABELS = {
    "fastest": "Fastest / Breakthrough",
    "slowest": "Slowest / Bottleneck",
    "risk": "Risk / Concern",
    "doing": "AI Update",
    "company": "Company Move",
    "industry": "Tech Industry",
    "conflict": "Conflict & Security",
    "politics": "Global Politics",
    "concern": "Global Concern",
    "startup": "Startup Move",
    "funding": "Funding Round",
    "exit": "M&A / IPO",
    "ev": "Electric Vehicles",
    "autonomy": "Autonomous Tech",
    "mobility": "Mobility",
    "cleantech": "Clean Energy",
    "weather": "Extreme Weather",
    "medical": "Medical Research",
    "wellness": "Health & Wellness",
    "biotech": "Biotech & Trials",
    "policy": "Policy & Governance",
    "business": "Business",
    "energy": "Energy & Commodities",
    "markets": "Markets",
    "economy": "Economy",
    "space": "Space",
    "climate": "Climate & Energy",
    "science": "Research & Discovery",
    "breach": "Data Breach / Attack",
    "scam": "Scam / Phishing Alert",
    "security": "Security Update",
}

_IMPACT_BY_TAG = {
    "fastest": "Reflects rapid AI capability, pricing, or deployment momentum.",
    "slowest": "Highlights real-world friction slowing faster AI rollouts.",
    "risk": "Points to safety, privacy, job, or security risks worth monitoring.",
    "doing": "Shows how AI products are being built and put into everyday use.",
    "company": "Signals where major tech companies are focusing product and investment bets.",
    "industry": "Tracks structural shifts across software, chips, and digital services.",
    "conflict": "Active security development with potential regional and humanitarian impact.",
    "politics": "Policy or diplomatic shift affecting alliances, regulation, or trade.",
    "concern": "Broad economic, climate, or humanitarian pressure affecting households.",
    "startup": "Tracks emerging startup momentum and founder activity.",
    "funding": "Shows where venture capital is flowing right now.",
    "exit": "Signals M&A or public-market appetite across startups.",
    "ev": "Tracks EV adoption, batteries, and charging infrastructure.",
    "autonomy": "Follows progress and hurdles in self-driving mobility.",
    "mobility": "Highlights changes across vehicles and transport networks.",
    "cleantech": "Clean-energy progress shaping power costs and grid stability.",
    "weather": "Extreme weather and climate risks affecting infrastructure and agriculture.",
    "medical": "Medical findings and healthcare developments worth tracking.",
    "wellness": "Evidence-based updates on sleep, nutrition, fitness, and longevity.",
    "biotech": "Clinical-trial and therapy developments that could reshape care.",
    "policy": "Regulatory or government move affecting businesses and citizens in India.",
    "business": "Tracks Indian corporate, manufacturing, and export developments.",
    "energy": "Energy price shifts directly affect inflation and transport costs.",
    "markets": "Key signal for investors watching markets, rates, and capital flows.",
    "economy": "Macroeconomic trend affecting jobs, prices, and household budgets.",
    "space": "Milestone advancing space exploration, satellites, or astronomy.",
    "climate": "Climate and energy-transition update with long-term policy impact.",
    "science": "Notable research finding shaping future technology or understanding.",
    "breach": "Check affected services and rotate passwords if you hold an account.",
    "scam": "Alert to stay cautious of phishing links, impersonation, or online fraud.",
    "security": "Worth checking for patches, updates, and safer digital hygiene.",
}


def _safe_fallback_summary(item: ScoredCluster) -> str:
    """Short non-verbatim fallback summary when no AI key is available."""
    source = item.cluster.sources[0] if item.cluster.sources else "the publisher"
    tag = _SUBTAG_LABELS.get(item.sub_tag, item.beat.title())
    if item.cluster.verification_status == "multi-source":
        return (
            f"{tag} update corroborated across {item.cluster.source_count} outlets including {source}. "
            "Open the original report for full details and reporting."
        )
    return (
        f"Latest {tag.lower()} report from {source}. "
        "Open the original article for complete context, quotes, and full details."
    )


def _build_key_points(item: ScoredCluster) -> list[str]:
    source_list = ", ".join(item.cluster.sources[:3])
    pts = [
        f"Confirmed by {item.cluster.source_count} independent outlets ({source_list})."
        if item.cluster.verification_status == "multi-source"
        else f"Source: {source_list}."
    ]
    pts.append(item.why_it_matters)
    return pts[:2]


def _build_situation_report(sections: dict[str, list[ScoredCluster]]) -> list[str]:
    bullets: list[str] = []
    for key, label in (
        ("ai", "AI"),
        ("tech", "Tech"),
        ("world", "World"),
        ("india", "India"),
        ("markets", "Markets"),
    ):
        items = sections.get(key, [])
        if not items:
            continue
        lead = items[0]
        if key == "world":
            lead = next((x for x in items if x.sub_tag == "conflict"), lead)
        bullets.append(f"{label}: {lead.cluster.headline}")
        if len(bullets) >= 4:
            break
    return bullets or ["Quiet news cycle — check back after the next update."]


class EditorAgent:
    """Role: Produce original AI-written summaries (zero copied article paragraphs) + links."""

    name = "Chief News Editor Agent"
    role = "Writes concise original summaries, 'Why it matters' notes, and front-page briefing"

    def run(
        self,
        sections: dict[str, list[ScoredCluster]],
        beat_labels: dict[str, str],
        filtered_noise: list[ScoredCluster],
        prior_logs: list[AgentStepLog],
        profile: dict[str, Any],
        stats: dict[str, Any],
        llm: FreeLLMClient | None = None,
        briefing_date: str | None = None,
        enrich_live: bool = True,  # Kept for signature compatibility; never scrapes article HTML.
    ) -> tuple[BriefingReport, AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        all_kept = [item for items in sections.values() for item in items]

        # Populate safe non-verbatim defaults first (zero publisher copying!)
        for item in all_kept:
            raw_sum = item.cluster.neutral_summary
            if is_boilerplate_text(raw_sum):
                item.cluster.neutral_summary = ""
            item.why_it_matters = _IMPACT_BY_TAG.get(item.sub_tag, "Key update worth tracking today.")
            item.brief_paragraphs = [_safe_fallback_summary(item)]
            item.key_points = _build_key_points(item)
            item.read_minutes = 1

        tldr_bullets = _build_situation_report(sections)
        mode = "heuristic"

        if llm and llm.enabled and all_kept:
            new_tldr, summarized_count, llm_err = self._summarize_with_llm(sections, llm)
            if llm_err and summarized_count == 0:
                errors.append(llm_err)
                notes.append("LLM summarization unavailable; kept safe non-verbatim metadata summaries.")
            else:
                if new_tldr:
                    tldr_bullets = new_tldr
                mode = llm.mode_label
                notes.append(
                    f"Wrote original AI summaries & takeaways for {summarized_count}/{len(all_kept)} "
                    "stories (zero scraped publisher paragraphs)."
                )
        else:
            notes.append(
                f"Prepared {len(all_kept)} copyright-safe metadata summaries (no article scraping)."
            )

        # Refresh neutral_summary to match our original short summary (never verbatim scraped text)
        for item in all_kept:
            item.cluster.neutral_summary = item.brief_paragraphs[0]
            item.key_points = _build_key_points(item)

        now = datetime.now(timezone.utc)
        display_date = briefing_date or now.strftime("%Y-%m-%d")
        est_read = max(3, min(8, round(len(all_kept) * 0.08) or 4))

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
                "Original short summaries across AI, Tech, World Politics, Startups, Markets, EVs, Climate, Health, Science & Cyber.",
            ),
            reader_name=profile.get("name", "Reader"),
            llm_mode=overall_mode,
            estimated_read_minutes=est_read,
            tldr_bullets=tldr_bullets,
            sections=sections,
            beat_labels=beat_labels,
            filtered_noise=filtered_noise,
            stats=stats,
            agent_logs=all_logs,
        )
        return report, editor_log

    def _summarize_with_llm(
        self,
        sections: dict[str, list[ScoredCluster]],
        llm: FreeLLMClient,
    ) -> tuple[list[str], int, str | None]:
        all_items = [item for items in sections.values() for item in items]
        by_id = {s.cluster.cluster_id: s for s in all_items}
        batch_size = 16
        tldr_out: list[str] = []
        last_err: str | None = None
        summarized = 0

        for start in range(0, len(all_items), batch_size):
            chunk = all_items[start : start + batch_size]
            compact = []
            for s in chunk:
                teaser = s.cluster.neutral_summary
                if is_boilerplate_text(teaser):
                    teaser = ""
                compact.append(
                    {
                        "id": s.cluster.cluster_id,
                        "beat": s.beat,
                        "source": s.cluster.sources[0] if s.cluster.sources else "",
                        "headline": s.cluster.headline,
                        "teaser": teaser[:220],
                    }
                )

            include_tldr = start == 0
            if include_tldr:
                system_prompt = (
                    "You are the Editor-in-Chief of PulseBrief. "
                    "Write ORIGINAL, factual, neutral journalism strictly in your own words — "
                    "NEVER copy phrases verbatim from the teaser, NEVER mention subscriptions, paywalls, "
                    "or 'Premium Stories', and NEVER invent facts not supported by the headline/teaser. "
                    "Return strict JSON with: "
                    "(1) 'tldr': 4 crisp bullets connecting today's biggest AI, tech, world, and market news; "
                    "(2) 'notes': for EVERY item, include 'id', 'summary' (2 short original sentences, ~30-45 words), "
                    "'why_it_matters' (1 concise sentence on real-world impact), and optional cleaned 'headline'. "
                    'Schema: {"tldr": ["..."], "notes": [{"id": "...", "headline": "...", "summary": "...", "why_it_matters": "..."}]}'
                )
            else:
                system_prompt = (
                    "You are the Editor-in-Chief of PulseBrief. "
                    "Write ORIGINAL, factual, neutral journalism strictly in your own words — "
                    "NEVER copy phrases verbatim from the teaser, NEVER mention subscriptions, paywalls, "
                    "or 'Premium Stories', and NEVER invent facts not supported by the headline/teaser. "
                    "For EVERY item, return 'id', 'summary' (2 short original sentences, ~30-45 words), "
                    "'why_it_matters' (1 concise sentence on real-world impact), and optional cleaned 'headline'. "
                    'Schema: {"notes": [{"id": "...", "headline": "...", "summary": "...", "why_it_matters": "..."}]}'
                )

            result = None
            for _attempt in range(2):
                res = llm.generate_json(
                    system_prompt,
                    f"Stories (JSON):\n{json.dumps(compact, ensure_ascii=False)}",
                )
                if isinstance(res, dict) and isinstance(res.get("notes"), list) and res["notes"]:
                    result = res
                    break
                last_err = llm.last_error or "Invalid LLM JSON schema"
            if result is None:
                continue

            for row in result["notes"]:
                if not isinstance(row, dict):
                    continue
                cid = row.get("id")
                if cid not in by_id:
                    continue
                summary = str(row.get("summary", "")).strip()
                if summary and not is_boilerplate_text(summary) and len(summary) >= 35:
                    by_id[cid].brief_paragraphs = [summary]
                    summarized += 1
                why = str(row.get("why_it_matters", "")).strip()
                if why and not is_boilerplate_text(why):
                    by_id[cid].why_it_matters = why
                cleaned_h = str(row.get("headline", "")).strip()
                if len(cleaned_h) >= 18 and not is_boilerplate_text(cleaned_h):
                    by_id[cid].cluster.headline = cleaned_h

            if include_tldr and isinstance(result.get("tldr"), list):
                tldr_out = [
                    str(b).strip()
                    for b in result["tldr"]
                    if str(b).strip() and not is_boilerplate_text(str(b))
                ][:4]

        return tldr_out, summarized, last_err
