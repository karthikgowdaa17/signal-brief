"""Agent 2: Deduplicator & Fact-Checker Agent.

Groups duplicate coverage of the same event across independent outlets, flags
clickbait or hype phrasing, strips sensational noise, and labels verification
confidence (multi-source / primary-source / single-source / opinion).
"""

from __future__ import annotations

import hashlib
import re
import time
from difflib import SequenceMatcher

from ..llm import FreeLLMClient
from ..models import AgentStepLog, RawItem, StoryCluster

_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "this",
    "that", "it", "its", "how", "why", "what", "when", "where", "who", "will",
    "new", "now", "just", "over", "into", "about", "after", "more", "than", "says",
}

_CLICKBAIT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\byou won'?t believe\b", re.I), "sensational phrasing"),
    (re.compile(r"\bshocking\b|\bmind[- ]blowing\b|\bjaw[- ]dropping\b", re.I), "hype adjective"),
    (re.compile(r"\bgame[- ]?changer\b|\brevolutionary\b|\bdestroys\b|\bkills\b", re.I), "exaggerated claim"),
    (re.compile(r"\bbreaking\s*[!:]+", re.I), "urgency bait"),
    (re.compile(r"!{2,}|\?!+"), "excessive punctuation"),
    (re.compile(r"^\s*(?:watch|must[- ]read|unbelievable)[:!\s]", re.I), "clickbait prefix"),
    (re.compile(r"\b\d+\s+(?:insane|crazy|secret|shocking)\s+(?:ways|things|tricks|reasons)\b", re.I), "listicle hype"),
]

_TRUST_RANK = {"primary": 4, "editorial": 3, "expert-blog": 2, "tutorial": 2, "community": 1}


def _title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", title.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _clean_headline(title: str) -> tuple[str, list[str]]:
    """Detect clickbait flags and gently normalize excessive hype punctuation."""
    flags: list[str] = []
    for pattern, label in _CLICKBAIT_PATTERNS:
        if pattern.search(title):
            flags.append(label)

    # Flag yelling ALL-CAPS words (ignoring common acronyms <= 5 chars like AI/LLM/UPI/API)
    all_caps_words = [w for w in re.findall(r"\b[A-Z]{6,}\b", title)]
    if all_caps_words:
        flags.append("excessive caps")

    cleaned = title.strip()
    cleaned = re.sub(
        r"^\s*(?:BREAKING|WATCH|SHOCKING|MUST[- ]READ)\s*[:\-!|]+\s*",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"!{2,}", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if all_caps_words:
        for w in all_caps_words:
            cleaned = cleaned.replace(w, w.capitalize())
    return cleaned or title.strip(), list(dict.fromkeys(flags))


def _are_same_story(
    title_a: str,
    tokens_a: set[str],
    title_b: str,
    tokens_b: set[str],
) -> bool:
    """Fast deterministic similarity check to merge duplicate outlet coverage."""
    if not tokens_a or not tokens_b:
        return False
    overlap = len(tokens_a & tokens_b)
    if overlap < 2:
        return False
    union = len(tokens_a | tokens_b)
    jaccard = overlap / union if union else 0.0
    if overlap >= 3 and jaccard >= 0.42:
        return True
    # Only run expensive SequenceMatcher on plausible lexical matches
    if jaccard >= 0.25 or overlap >= 3:
        return SequenceMatcher(None, title_a, title_b).ratio() >= 0.78
    return False


class DeduplicatorAgent:
    """Role: Cluster duplicate coverage, strip clickbait, and verify source backing."""

    name = "Deduplicator & Fact-Checker Agent"
    role = "Groups duplicate events, strips clickbait, and checks source corroboration"

    def run(
        self,
        raw_items: list[RawItem],
        llm: FreeLLMClient | None = None,
    ) -> tuple[list[StoryCluster], AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        # Step 1: Greedy clustering weighted by trust tier & newest timestamp
        ordered = sorted(
            raw_items,
            key=lambda x: (_TRUST_RANK.get(x.trust_tier, 1), x.published_at),
            reverse=True,
        )
        groups: list[list[RawItem]] = []
        group_keys: list[tuple[str, set[str]]] = []
        for item in ordered:
            t_low = item.title.lower()
            t_toks = _title_tokens(item.title)
            matched_idx = None
            for idx, (lead_low, lead_toks) in enumerate(group_keys):
                if _are_same_story(t_low, t_toks, lead_low, lead_toks):
                    matched_idx = idx
                    break
            if matched_idx is not None:
                groups[matched_idx].append(item)
            else:
                groups.append([item])
                group_keys.append((t_low, t_toks))

        # Step 2: Convert each group into a StoryCluster with verification labels
        clusters: list[StoryCluster] = []
        merged_total = 0
        flagged_clickbait_total = 0

        for group in groups:
            # Prefer highest-trust outlet as canonical headline/link
            group_sorted = sorted(
                group,
                key=lambda x: (_TRUST_RANK.get(x.trust_tier, 1), len(x.summary)),
                reverse=True,
            )
            lead = group_sorted[0]
            clean_head, flags = _clean_headline(lead.title)
            if flags:
                flagged_clickbait_total += 1

            unique_sources = list(dict.fromkeys(item.source for item in group_sorted))
            source_count = len(unique_sources)
            if len(group_sorted) > 1:
                merged_total += len(group_sorted) - 1

            if source_count >= 2:
                verification = "multi-source"
                fact_note = f"Corroborated across {source_count} independent feeds."
            elif lead.trust_tier == "primary":
                verification = "primary-source"
                fact_note = "Published directly by primary source/engineering blog."
            elif lead.trust_tier in {"expert-blog", "tutorial"}:
                verification = "opinion"
                fact_note = "Single practitioner/tutorial source; best read as perspective or guide."
            else:
                verification = "single-source"
                fact_note = "Reported by 1 feed so far; treat unconfirmed claims cautiously."

            if flags:
                fact_note += f" Clickbait trimmed ({', '.join(flags)})."

            # Pick the richest clean summary across duplicates
            best_summary = max((i.summary for i in group_sorted), key=len, default="")
            cluster_id = hashlib.sha1(lead.url.encode("utf-8")).hexdigest()[:10]

            clusters.append(
                StoryCluster(
                    cluster_id=cluster_id,
                    headline=clean_head,
                    original_headline=lead.title,
                    neutral_summary=best_summary or "No summary provided by feed; open original link for details.",
                    primary_url=lead.url,
                    sources=unique_sources,
                    all_urls=[
                        {"source": i.source, "url": i.url, "title": i.title}
                        for i in group_sorted
                    ],
                    category=lead.category,
                    trust_tier=lead.trust_tier,
                    published_at=max(i.published_at for i in group_sorted),
                    source_count=source_count,
                    verification_status=verification,
                    clickbait_flags=flags,
                    fact_check_note=fact_note,
                    merged_items=len(group_sorted),
                )
            )

        notes.append(
            f"Grouped {len(raw_items)} stories into {len(clusters)} unique events "
            f"(merged {merged_total} duplicates)."
        )
        if flagged_clickbait_total:
            notes.append(f"Flagged and toned down clickbait phrasing in {flagged_clickbait_total} headline(s).")

        # Step 3: Optional single compact LLM pass to de-clickbait & tighten top cluster notes
        mode = "heuristic"
        if llm and llm.enabled and clusters:
            refined_count, llm_err = self._refine_with_llm(clusters[:25], llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM refinement unavailable; kept deterministic fact-check results.")
            else:
                mode = llm.mode_label
                notes.append(f"LLM refined {refined_count} neutral headlines/fact notes in 1 batch call.")

        duration_ms = int((time.perf_counter() - t0) * 1000)
        log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(raw_items),
            items_out=len(clusters),
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )
        return clusters, log

    def _refine_with_llm(
        self, clusters: list[StoryCluster], llm: FreeLLMClient
    ) -> tuple[int, str | None]:
        compact = [
            {
                "id": c.cluster_id,
                "headline": c.headline,
                "summary": c.neutral_summary[:220],
                "sources": c.source_count,
            }
            for c in clusters
        ]
        system_prompt = (
            "You are a neutral Fact-Checker & Copy Editor agent. "
            "For each news item, strip hype/clickbait from the headline, write a crisp factual "
            "1-sentence neutral_summary (no invented facts), and a brief fact_check_note. "
            'Return strict JSON: {"items": [{"id": "...", "headline": "...", "neutral_summary": "...", "fact_check_note": "..."}]}'
        )
        import json as _json

        result = llm.generate_json(
            system_prompt,
            f"Audit these clusters (JSON):\n{_json.dumps(compact, ensure_ascii=False)}",
        )
        if not isinstance(result, dict) or not isinstance(result.get("items"), list):
            return 0, llm.last_error or "Invalid LLM JSON schema in DeduplicatorAgent"

        by_id = {c.cluster_id: c for c in clusters}
        updated = 0
        for row in result["items"]:
            if not isinstance(row, dict):
                continue
            cid = row.get("id")
            if cid in by_id:
                if row.get("headline"):
                    by_id[cid].headline = str(row["headline"]).strip()
                if row.get("neutral_summary"):
                    by_id[cid].neutral_summary = str(row["neutral_summary"]).strip()
                if row.get("fact_check_note"):
                    by_id[cid].fact_check_note = str(row["fact_check_note"]).strip()
                updated += 1
        return updated, None
