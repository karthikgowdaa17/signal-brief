"""Chief News Editor module.

Enriches published stories with real, meaningful multi-paragraph briefs pulled
directly from the article page (stdlib HTML extractor, zero paid APIs) or
refined by an optional free-tier LLM. Produces crisp takeaways and a
cross-beat Situation Report for the front page.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any

from ..llm import FreeLLMClient
from ..models import AgentStepLog, BriefingReport, ScoredCluster
from .collector import fetch_article_paragraphs

_SUBTAG_LABELS = {
    "fastest": "Fastest / Breakthrough",
    "slowest": "Slowest / Bottleneck",
    "risk": "Risk / Problem for Us",
    "doing": "What AI Is Doing",
    "company": "Company Move",
    "industry": "Tech Industry",
    "conflict": "Conflict & Security",
    "politics": "Global Politics",
    "concern": "Global Concern",
    "startup": "Startup & Tech",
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
    "funding": "Funding Round",
    "exit": "M&A / IPO",
    "startup": "Startup Move",
    "ev": "Electric Vehicles",
    "autonomy": "Autonomous Tech",
    "mobility": "Mobility",
    "cleantech": "Clean Energy",
    "weather": "Extreme Weather",
    "medical": "Medical Research",
    "wellness": "Health & Wellness",
    "biotech": "Biotech & Trials",
}

_IMPACT_BY_TAG = {
    "fastest": "Shows how rapidly AI capabilities, pricing, or real-world deployment are accelerating.",
    "slowest": "Highlights real-world friction — power, chips, costs, or safety limits — holding back faster AI rollouts.",
    "risk": "Points to concrete safety, privacy, job, medical, or security risks that affect everyday users and companies.",
    "doing": "Gives a practical snapshot of how AI products are being built and put into everyday use.",
    "company": "Signals where major tech companies are placing their money, talent, and product bets next.",
    "industry": "Tracks structural shifts shaping software, hardware, and the broader digital economy.",
    "conflict": "Active security or military development with potential regional, humanitarian, and energy-market ripple effects.",
    "politics": "Policy and diplomatic moves that can reshape global alliances, regulations, and trade.",
    "concern": "Broad economic, supply-chain, or humanitarian pressure affecting ordinary households worldwide.",
    "startup": "Reflects investor momentum, hiring trends, and new business models emerging in startups.",
    "funding": "Shows where venture capital is flowing right now and which sectors investors are backing.",
    "exit": "Signals consolidation, liquidity, or public-market appetite across tech startups.",
    "ev": "Tracks how EV pricing, batteries, and charging infrastructure are evolving for everyday drivers.",
    "autonomy": "Shows real-world progress and regulatory hurdles in self-driving and robotaxi rollouts.",
    "mobility": "Highlights shifts reshaping cars, transit, and urban transportation.",
    "cleantech": "Advances in solar, wind, grids, and storage shaping electricity costs and clean energy adoption.",
    "weather": "Climate and extreme-weather developments affecting infrastructure, food, and insurance.",
    "medical": "Health findings and healthcare developments worth knowing for patients and families.",
    "wellness": "Evidence-backed insights on sleep, diet, fitness, mental health, and long-term vitality.",
    "biotech": "Progress in clinical trials, therapies, and regulatory approvals that could change treatment.",
    "policy": "Government or regulatory action likely to affect businesses, markets, and everyday citizens in India.",
    "business": "Tracks how Indian enterprises, consumers, and infrastructure are adapting to shifting demand.",
    "energy": "Changes in energy prices and supply directly influence inflation, transport, and manufacturing costs.",
    "markets": "Key signal for investors, founders, and borrowers watching valuations, rates, and capital flows.",
    "economy": "Macroeconomic trend affecting jobs, household costs, and business spending over the coming quarters.",
    "space": "Long-horizon milestone advancing satellites, exploration, and communications infrastructure.",
    "climate": "Environmental and clean-energy shift shaping long-term grid stability, weather risk, and policy.",
    "science": "Notable research finding that could influence medicine, engineering, or future everyday technology.",
    "breach": "Check whether affected platforms, credentials, or work systems apply to you and rotate passwords if needed.",
    "scam": "Important alert to watch out for impersonation, phishing links, or automated fraud attempts.",
    "security": "Worth tracking for software updates, patches, and safer everyday digital hygiene.",
}


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'])", text.strip())
    return [p.strip() for p in parts if len(p.strip()) >= 35]


def _build_grounded_paragraphs(item: ScoredCluster, extracted: list[str]) -> list[str]:
    """Combine RSS lead + real fetched opening paragraphs without duplicating text."""
    summary = item.cluster.neutral_summary.strip()
    is_hn_meta = "on Hacker News)." in summary
    paras: list[str] = []
    seen_prefixes: set[str] = set()

    def _add(p: str) -> None:
        cleaned = re.sub(r"\s+", " ", p).strip()
        if not cleaned or len(cleaned) < 40:
            return
        prefix = cleaned.lower()[:45]
        if prefix in seen_prefixes:
            return
        # Skip near-identical echo of an earlier paragraph
        if any(cleaned.lower()[:30] in existing.lower() for existing in paras):
            return
        seen_prefixes.add(prefix)
        paras.append(cleaned)

    if extracted:
        for p in extracted[:3]:
            _add(p)
        if not is_hn_meta and len(paras) < 3:
            _add(summary)
    elif not is_hn_meta:
        # Group long RSS summary cleanly into 2 crisp paragraphs if possible
        sents = _split_sentences(summary)
        if len(sents) >= 4:
            _add(" ".join(sents[:2]))
            _add(" ".join(sents[2:4]))
        elif len(sents) >= 2:
            _add(sents[0])
            _add(" ".join(sents[1:]))
        else:
            _add(summary)
    else:
        _add(summary)

    if not paras:
        _add(
            f"Reported by {item.cluster.sources[0]} under {_SUBTAG_LABELS.get(item.sub_tag, item.beat.title())}. "
            "Open the original source link below for full reporting and details."
        )

    # Always append concise framing if we only got 1 short paragraph
    if len(paras) == 1 and len(paras[0]) < 240:
        impact = _IMPACT_BY_TAG.get(item.sub_tag, "")
        if impact:
            paras.append(impact)

    # Update clean short preview summary to the richest first paragraph
    if is_hn_meta and extracted:
        item.cluster.neutral_summary = extracted[0]
    return paras[:3]


def _build_key_points(item: ScoredCluster) -> list[str]:
    points: list[str] = []
    source_list = ", ".join(item.cluster.sources[:3])
    if item.cluster.verification_status == "multi-source":
        points.append(f"Confirmed by {item.cluster.source_count} independent outlets ({source_list}).")
    else:
        points.append(f"Reported by {source_list}.")
    impact = _IMPACT_BY_TAG.get(item.sub_tag)
    if impact:
        points.append(impact)
    if item.matched_topics:
        points.append("Key themes: " + ", ".join(t.title() for t in item.matched_topics[:3]) + ".")
    return points[:3]


def _build_heuristic_why(item: ScoredCluster) -> str:
    base = _IMPACT_BY_TAG.get(item.sub_tag, "Key update worth tracking today.")
    if item.cluster.verification_status == "multi-source":
        return f"Confirmed across {item.cluster.source_count} outlets. {base}"
    return base


def _build_situation_report(sections: dict[str, list[ScoredCluster]]) -> list[str]:
    highlights = [
        ("ai", "AI"),
        ("tech", "Tech"),
        ("world", "World"),
        ("india", "India"),
        ("markets", "Markets"),
    ]
    bullets: list[str] = []
    for key, label in highlights:
        items = sections.get(key, [])
        if not items:
            continue
        lead = items[0]
        if key == "world":
            lead = next((x for x in items if x.sub_tag == "conflict"), lead)
        bullets.append(f"{label}: {lead.cluster.headline}")
        if len(bullets) >= 4:
            break
    if not bullets:
        bullets.append("Quiet news cycle — check back after the next daily update.")
    return bullets


class EditorAgent:
    """Role: Enrich published stories with multi-paragraph briefs & write the Front Page."""

    name = "Chief News Editor Agent"
    role = "Fetches full context paragraphs, writes plain-English takeaways, and builds the front page"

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
        enrich_live: bool = True,
    ) -> tuple[BriefingReport, AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        all_kept = [item for items in sections.values() for item in items]

        # Step 1: Fetch real opening paragraphs for published stories (only ~25-45 URLs max)
        extracted_map: dict[str, list[str]] = {}
        if enrich_live and all_kept:
            need_fetch = [
                s for s in all_kept
                if len(s.cluster.neutral_summary) < 380 or "on Hacker News)." in s.cluster.neutral_summary
            ]
            if need_fetch:
                with ThreadPoolExecutor(max_workers=12) as pool:
                    fut_map = {
                        pool.submit(fetch_article_paragraphs, s.cluster.primary_url, 3, 5): s.cluster.cluster_id
                        for s in need_fetch
                    }
                    for fut in as_completed(fut_map):
                        cid = fut_map[fut]
                        try:
                            paras = fut.result()
                            if paras:
                                extracted_map[cid] = paras
                        except Exception:
                            continue
                notes.append(f"Enriched {len(extracted_map)}/{len(need_fetch)} stories with real article paragraphs.")

        # Step 2: Compose grounded multi-paragraph briefs & key takeaways
        for item in all_kept:
            item.brief_paragraphs = _build_grounded_paragraphs(item, extracted_map.get(item.cluster.cluster_id, []))
            item.why_it_matters = _build_heuristic_why(item)
            item.key_points = _build_key_points(item)
            word_count = sum(len(p.split()) for p in item.brief_paragraphs)
            item.read_minutes = max(1, round(word_count / 120) or 1)

        tldr_bullets = _build_situation_report(sections)

        # Step 3: Optional 1-call LLM editorial polish when free key is configured
        mode = "heuristic"
        if llm and llm.enabled and all_kept:
            new_tldr, llm_err = self._polish_with_llm(sections, llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM polish unavailable; kept grounded article paragraphs.")
            else:
                if new_tldr:
                    tldr_bullets = new_tldr
                mode = llm.mode_label
                notes.append("LLM polished front-page briefing and key story takeaways.")
        else:
            notes.append(f"Edited {len(all_kept)} rich briefs across {len(sections)} sections.")

        now = datetime.now(timezone.utc)
        display_date = briefing_date or now.strftime("%Y-%m-%d")
        est_read = max(3, min(10, round(sum(s.read_minutes for s in all_kept[:18]) * 0.35) or 4))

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
                "Clear briefings on AI, Technology, Geopolitics, Markets, Science & Digital Safety — updated daily.",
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

    def _polish_with_llm(
        self,
        sections: dict[str, list[ScoredCluster]],
        llm: FreeLLMClient,
    ) -> tuple[list[str], str | None]:
        import json as _json

        all_items = [item for items in sections.values() for item in items]
        by_id = {s.cluster.cluster_id: s for s in all_items}
        batch_size = 55
        tldr_out: list[str] = []
        last_err: str | None = None
        updated_any = False

        for start in range(0, len(all_items), batch_size):
            chunk = all_items[start : start + batch_size]
            compact = [
                {
                    "id": s.cluster.cluster_id,
                    "beat": s.beat,
                    "tag": s.sub_tag,
                    "headline": s.cluster.headline,
                    "text": " ".join(s.brief_paragraphs)[:380],
                }
                for s in chunk
            ]
            include_tldr = start == 0
            if include_tldr:
                system_prompt = (
                    "You are the Editor-in-Chief of PulseBrief, a calm, authoritative global news publication. "
                    "Write clear, balanced, factual journalism with zero hype and no invented facts. "
                    "Provide: (1) 'tldr' — 4 crisp, insightful front-page bullets connecting today's top "
                    "developments across AI, Tech, World/Conflicts, and Markets/India; "
                    "(2) 'notes' — for every story, a unique, story-specific 2-sentence 'why_it_matters' "
                    "explaining concrete real-world impact, and an optional cleaned 'headline' if the original "
                    "is awkward or clickbait. "
                    'Return strict JSON: {"tldr": ["..."], "notes": [{"id": "...", "why_it_matters": "...", "headline": "..."}]}'
                )
            else:
                system_prompt = (
                    "You are the Editor-in-Chief of PulseBrief. "
                    "Write clear, balanced, factual journalism with zero hype and no invented facts. "
                    "For every story, write a unique, story-specific 2-sentence 'why_it_matters' explaining "
                    "concrete real-world impact (and an optional cleaned 'headline' only if clickbait). "
                    'Return strict JSON: {"notes": [{"id": "...", "why_it_matters": "...", "headline": "..."}]}'
                )

            result = llm.generate_json(
                system_prompt,
                f"Edition stories (JSON):\n{_json.dumps(compact, ensure_ascii=False)}",
            )
            if not isinstance(result, dict):
                last_err = llm.last_error or "Invalid LLM JSON schema"
                continue

            for row in result.get("notes", []):
                cid = row.get("id")
                if cid not in by_id:
                    continue
                if row.get("why_it_matters"):
                    by_id[cid].why_it_matters = str(row["why_it_matters"]).strip()
                    updated_any = True
                if row.get("headline"):
                    cleaned_h = str(row["headline"]).strip()
                    if len(cleaned_h) >= 18:
                        by_id[cid].cluster.headline = cleaned_h

            if include_tldr:
                tldr_out = [str(b).strip() for b in result.get("tldr", []) if str(b).strip()][:4]

        if not updated_any and not tldr_out:
            return [], last_err or "LLM returned no usable editorial updates"
        return tldr_out, None
