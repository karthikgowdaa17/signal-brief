"""Beat Classifier & Risk Analyst module (supports all 7 news sections).

Assigns each story to one of:
  - ai       (fastest | slowest | risk | doing)
  - tech     (company | industry)
  - world    (conflict | politics | concern)
  - india    (business | policy | startup)
  - markets  (economy | markets | energy)
  - science  (space | science | climate)
  - cyber    (breach | scam | security)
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

_BEAT_ORDER = (
    "ai", "tech", "world", "india", "markets", "startups",
    "auto", "climate", "science", "health", "cyber",
)


def _kw_count(keywords: list[str], text_lower: str) -> tuple[int, list[str]]:
    hits: list[str] = []
    for kw in keywords:
        token = kw.lower().strip()
        if not token:
            continue
        matched = (
            token in text_lower
            if (" " in token or "-" in token or ":" in token or "&" in token)
            else bool(re.search(rf"\b{re.escape(token)}\b", text_lower))
        )
        if matched:
            hits.append(token)
    return len(hits), hits


def _pick_sub_tag(
    beat: str,
    title_lower: str,
    body_lower: str,
    ai_dims: dict[str, list[str]],
    world_dims: dict[str, list[str]],
) -> str:
    full = f"{title_lower} {body_lower}"
    if beat == "ai":
        scores = {}
        for dim in ("risk", "slowest", "fastest"):
            t_cnt, _ = _kw_count(ai_dims.get(dim, []), title_lower)
            b_cnt, _ = _kw_count(ai_dims.get(dim, []), body_lower)
            scores[dim] = t_cnt * 2.2 + b_cnt * 0.9
        best_dim, best_score = max(scores.items(), key=lambda kv: kv[1])
        return best_dim if best_score >= 1.5 else "doing"

    if beat == "world":
        scores = {}
        for dim in ("conflict", "economy_concerns", "politics"):
            t_cnt, _ = _kw_count(world_dims.get(dim, []), title_lower)
            b_cnt, _ = _kw_count(world_dims.get(dim, []), body_lower)
            scores[dim] = t_cnt * 2.2 + b_cnt * 0.9
        best_dim, best_score = max(scores.items(), key=lambda kv: kv[1])
        if best_score < 1.2:
            return "politics"
        return "concern" if best_dim == "economy_concerns" else best_dim

    if beat == "tech":
        company_kws = [
            "google", "alphabet", "apple", "microsoft", "meta", "amazon", "nvidia",
            "amd", "intel", "tsmc", "samsung", "netflix", "adobe", "oracle",
            "salesforce", "acquisition", "merger", "layoff", "layoffs", "earnings", "ceo",
        ]
        return "company" if _kw_count(company_kws, full)[0] >= 1 else "industry"

    if beat == "india":
        if _kw_count(["startup", "funding", "ipo", "zomato", "swiggy", "flipkart", "sarvam", "paytm", "razorpay", "upi"], full)[0] >= 1:
            return "startup"
        if _kw_count(["modi", "parliament", "government", "bill", "court", "policy", "election", "rbi", "sebi"], full)[0] >= 1:
            return "policy"
        return "business"

    if beat == "markets":
        if _kw_count(["oil", "crude", "gas", "energy", "opec", "commodity", "gold"], full)[0] >= 1:
            return "energy"
        if _kw_count(["stock", "stocks", "nasdaq", "s&p", "sensex", "nifty", "earnings", "ipo", "wall street"], full)[0] >= 1:
            return "markets"
        return "economy"

    if beat == "startups":
        if _kw_count(["raised", "raises", "funding", "series a", "series b", "series c", "seed round", "venture capital", "vc"], full)[0] >= 1:
            return "funding"
        if _kw_count(["acquires", "acquired", "acquisition", "ipo", "exit", "valuation", "unicorn"], full)[0] >= 1:
            return "exit"
        return "startup"

    if beat == "auto":
        if _kw_count(["waymo", "robotaxi", "autonomous", "self-driving", "fsd", "autopilot"], full)[0] >= 1:
            return "autonomy"
        if _kw_count(["ev", "evs", "electric", "tesla", "rivian", "lucid", "byd", "charging", "charger"], full)[0] >= 1:
            return "ev"
        return "mobility"

    if beat == "climate":
        if _kw_count(["solar", "wind", "renewable", "grid", "hydrogen", "geothermal", "clean energy", "battery"], full)[0] >= 1:
            return "cleantech"
        if _kw_count(["storm", "flood", "wildfire", "drought", "heatwave", "warming", "hurricane"], full)[0] >= 1:
            return "weather"
        return "climate"

    if beat == "science":
        if _kw_count(["nasa", "isro", "esa", "spacex", "rocket", "orbit", "mars", "moon", "satellite", "telescope", "galaxy", "space", "astronaut"], full)[0] >= 1:
            return "space"
        return "science"

    if beat == "health":
        if _kw_count(["sleep", "diet", "nutrition", "exercise", "fitness", "mental health", "longevity", "aging"], full)[0] >= 1:
            return "wellness"
        if _kw_count(["biotech", "gene", "trial", "clinical", "fda", "drug", "therapy", "vaccine"], full)[0] >= 1:
            return "biotech"
        return "medical"

    if beat == "cyber":
        if _kw_count(["breach", "ransomware", "leaked", "stolen", "hacked", "compromised"], full)[0] >= 1:
            return "breach"
        if _kw_count(["scam", "scams", "phishing", "fraud", "impersonation", "fake"], full)[0] >= 1:
            return "scam"
        return "security"

    return "industry"


class RelevanceFilterAgent:
    """Role: Assign stories to 11 news sections, tag AI speed/risk & conflicts, and block noise."""

    name = "Beat Classifier & Risk Analyst Agent"
    role = "Assigns 11 news sections, tags AI momentum/risks & conflicts, and filters spam"

    def run(
        self,
        clusters: list[StoryCluster],
        profile: dict[str, Any],
        llm: FreeLLMClient | None = None,
    ) -> tuple[dict[str, list[ScoredCluster]], list[ScoredCluster], AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []

        beats_cfg = profile.get("beats", {})
        active_beats = [b for b in _BEAT_ORDER if b in beats_cfg] or list(beats_cfg.keys())
        ai_dims = profile.get("ai_dimensions", {})
        world_dims = profile.get("world_dimensions", {})
        muted_keywords = [k.lower().strip() for k in profile.get("muted_keywords", []) if k.strip()]
        max_per_beat = profile.get("max_per_beat", {})
        max_per_source = int(profile.get("max_per_source", 4))
        min_score = float(profile.get("min_relevance_score", 1.6))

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
                        beat=cluster.category if cluster.category in active_beats else "tech",
                        sub_tag="filtered",
                        matched_topics=[],
                        is_learning=False,
                        kept=False,
                        decision_reason=f"Blocked noise: '{muted_hit}'",
                        read_minutes=1,
                    )
                )
                continue

            beat_scores: dict[str, float] = {}
            beat_hits: dict[str, list[str]] = {}
            for beat_key in active_beats:
                kws = beats_cfg.get(beat_key, {}).get("keywords", [])
                t_cnt, t_hits = _kw_count(kws, title_lower)
                b_cnt, b_hits = _kw_count(kws, body_lower)
                hint_bonus = 2.6 if cluster.category == beat_key else 0.0
                beat_scores[beat_key] = t_cnt * 2.1 + b_cnt * 0.7 + hint_bonus
                beat_hits[beat_key] = list(dict.fromkeys([*t_hits, *b_hits]))

            chosen_beat = max(beat_scores.items(), key=lambda kv: kv[1])[0]
            raw_score = beat_scores[chosen_beat]

            # Guard cyber & conflict stories from staying buried in general tech
            if chosen_beat == "tech" and beat_scores.get("cyber", 0) >= 4.2:
                chosen_beat = "cyber"
            elif chosen_beat == "tech" and beat_scores.get("world", 0) >= 4.2:
                chosen_beat = "world"

            sub_tag = _pick_sub_tag(chosen_beat, title_lower, body_lower, ai_dims, world_dims)
            if sub_tag in ("fastest", "slowest", "risk", "conflict", "breach"):
                raw_score += 1.4
            elif sub_tag in ("company", "space", "startup", "concern"):
                raw_score += 0.8

            if cluster.verification_status == "multi-source":
                raw_score += 2.2
            elif cluster.verification_status == "primary-source":
                raw_score += 1.2
            elif cluster.trust_tier == "editorial":
                raw_score += 0.6

            age_hours = max(0.0, (now - parse_timestamp(cluster.published_at)).total_seconds() / 3600.0)
            raw_score += max(0.0, 1.8 * (1.0 - age_hours / 72.0))

            if cluster.clickbait_flags:
                raw_score -= min(1.5, 0.5 * len(cluster.clickbait_flags))

            normalized = round(min(10.0, max(0.0, 10.0 * (1.0 - math.exp(-raw_score / 5.5)))), 1)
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
                    read_minutes=2,
                )
            )

        mode = "heuristic"
        # Shortlist up to 16 top stories per beat so Gemini audits EVERY story that could be published
        shortlist_ids: set[str] = set()
        per_beat_preview: dict[str, list[ScoredCluster]] = {b: [] for b in active_beats}
        for s in sorted(
            [x for x in scored_all if x.relevance_score > 0 and not x.decision_reason.startswith("Blocked noise")],
            key=lambda x: x.relevance_score,
            reverse=True,
        ):
            if len(per_beat_preview[s.beat]) < 16:
                per_beat_preview[s.beat].append(s)
                shortlist_ids.add(s.cluster.cluster_id)
        candidates = [s for s in scored_all if s.cluster.cluster_id in shortlist_ids]

        # Deterministic negative guards for common keyword false-positives
        for s in candidates:
            low_t = s.cluster.headline.lower()
            if s.beat == "tech" and any(w in low_t for w in ("reducing violence", "reducing crime", "homicide", "violent crime", "murder rate")):
                s.relevance_score = 0.0
                s.decision_reason = "Off-topic for Tech & Companies"
            elif s.beat == "auto" and any(w in low_t for w in ("police encounter", "autopsy", "shot dead", "murder", "drug seizure")):
                s.beat = "india"
            elif s.beat == "health" and any(w in low_t for w in ("ndps", "narcotics", "drug enforcement", "drug seizure", "arrested with")):
                s.beat = "india"
            elif s.beat == "startups" and any(w in low_t for w in ("avalanche", "snowfall", "earthquake", "flood", "killed in")):
                s.beat = "world"

        if llm and llm.enabled and candidates:
            ok, llm_err = self._classify_with_llm(candidates, active_beats, llm)
            if llm_err:
                errors.append(llm_err)
                notes.append("LLM classification unavailable; kept rule-based beat assignments.")
            elif ok:
                mode = llm.mode_label
                notes.append(f"LLM audited sections and tags for all {len(candidates)} candidate stories.")

        sections: dict[str, list[ScoredCluster]] = {b: [] for b in active_beats}
        source_counts: dict[str, Counter[str]] = {b: Counter() for b in active_beats}
        dropped: list[ScoredCluster] = []

        ranked = sorted(scored_all, key=lambda x: x.relevance_score, reverse=True)
        for item in ranked:
            if item.decision_reason.startswith(("Blocked noise", "Off-topic")):
                dropped.append(item)
                continue
            if item.relevance_score < min_score:
                item.decision_reason = f"Below threshold ({item.relevance_score:.1f} < {min_score:.1f})"
                dropped.append(item)
                continue

            beat = item.beat if item.beat in sections else active_beats[0]
            cap = int(max_per_beat.get(beat, 10))
            lead_source = item.cluster.sources[0] if item.cluster.sources else "unknown"

            if len(sections[beat]) >= cap:
                item.decision_reason = f"Section cap reached ({beat}, score {item.relevance_score:.1f})"
                dropped.append(item)
                continue
            if source_counts[beat][lead_source] >= max_per_source:
                item.decision_reason = f"Source diversity cap ({lead_source} in {beat})"
                dropped.append(item)
                continue

            item.kept = True
            sections[beat].append(item)
            source_counts[beat][lead_source] += 1

        total_kept = sum(len(v) for v in sections.values())
        dist = ", ".join(f"{b}={len(v)}" for b, v in sections.items())
        notes.append(f"Published {total_kept} stories across {len(sections)} sections ({dist}).")
        notes.append(f"Filtered out {len(dropped)} items ({muted_count} hard-muted noise).")

        duration_ms = int((time.perf_counter() - t0) * 1000)
        log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(clusters),
            items_out=total_kept,
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )
        return sections, dropped, log

    def _classify_with_llm(
        self,
        candidates: list[ScoredCluster],
        active_beats: list[str],
        llm: FreeLLMClient,
    ) -> tuple[bool, str | None]:
        import json as _json

        by_id = {s.cluster.cluster_id: s for s in candidates}
        valid = set(active_beats)
        valid_tags = {
            "ai": {"fastest", "slowest", "risk", "doing"},
            "tech": {"company", "industry"},
            "world": {"conflict", "politics", "concern"},
            "india": {"business", "policy", "startup"},
            "markets": {"economy", "markets", "energy"},
            "startups": {"funding", "exit", "startup"},
            "auto": {"ev", "autonomy", "mobility"},
            "climate": {"cleantech", "weather", "climate"},
            "science": {"space", "science"},
            "health": {"medical", "wellness", "biotech"},
            "cyber": {"breach", "scam", "security"},
        }
        batch_size = 45
        updated_any = False
        last_err: str | None = None

        for start in range(0, len(candidates), batch_size):
            chunk = candidates[start : start + batch_size]
            compact = [
                {
                    "id": s.cluster.cluster_id,
                    "headline": s.cluster.headline,
                    "source": s.cluster.sources[0] if s.cluster.sources else "",
                    "teaser": s.cluster.neutral_summary[:140],
                    "current_beat": s.beat,
                }
                for s in chunk
            ]
            system_prompt = (
                f"You are a strict Newsroom Section Editor. Assign each story to the SINGLE best section in {active_beats}, "
                "OR return 'drop' if the story does NOT genuinely belong to any of those sections "
                "(e.g. crime/violence studies, police encounters, drug arrests, generic trivia, unrelated accidents). "
                "Example: a crime-reduction study is 'drop', NOT 'tech'; a truck driver police encounter is 'india', NOT 'auto'; "
                "drug-arrest statistics are 'india', NOT 'health'. "
                f"Also set sub_tag strictly from the allowed list for that beat: {valid_tags}, and score (0.0-10.0). "
                'Return strict JSON: {"items": [{"id": "...", "beat": "ai", "sub_tag": "risk", "score": 8.4}]}'
            )
            result = llm.generate_json(
                system_prompt,
                f"Stories (JSON):\n{_json.dumps(compact, ensure_ascii=False)}",
            )
            if not isinstance(result, dict) or not isinstance(result.get("items"), list):
                last_err = llm.last_error or "Invalid LLM JSON schema"
                continue

            for row in result["items"]:
                if not isinstance(row, dict):
                    continue
                cid = row.get("id")
                if cid not in by_id:
                    continue
                b = str(row.get("beat", "")).lower().strip()
                if b == "drop":
                    by_id[cid].relevance_score = 0.0
                    by_id[cid].decision_reason = "Off-topic (dropped by editor)"
                    updated_any = True
                    continue
                if b in valid:
                    old_beat = by_id[cid].beat
                    by_id[cid].beat = b
                    tag = str(row.get("sub_tag", "")).lower().strip()
                    if tag in valid_tags.get(b, set()):
                        by_id[cid].sub_tag = tag
                    elif old_beat != b:
                        # Reset to first valid tag of new beat so it never carries a foreign tag
                        by_id[cid].sub_tag = sorted(valid_tags.get(b, {"industry"}))[0]
                    updated_any = True
                raw_score = row.get("score")
                if raw_score is not None:
                    try:
                        by_id[cid].relevance_score = round(min(10.0, max(0.0, float(raw_score))), 1)
                    except (TypeError, ValueError):
                        pass

        return updated_any, None if updated_any else last_err
