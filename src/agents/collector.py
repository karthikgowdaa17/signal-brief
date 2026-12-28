"""Agent 1: Wire Collector Agent.

Polls free global RSS/Atom/RDF feeds covering AI, tech companies, geopolitics,
and world conflicts using Python's stdlib only. Cleans HTML, strips Hacker News
metadata boilerplate, removes tracking query params, and drops old/seen links.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from ..models import AgentStepLog, RawItem

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_HN_BOILERPLATE_RE = re.compile(
    r"Article URL:.*?Points:\s*(\d+)\s*#\s*Comments:\s*(\d+)", re.I
)
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "source", "fbclid", "gclid", "mc_cid", "mc_eid", "ocid", "at_medium",
    "at_campaign",
}


def clean_html_text(value: str | None, max_len: int = 380) -> str:
    """Strip HTML tags, boilerplate, and collapse whitespace into clean plain text."""
    if not value:
        return ""
    text = html.unescape(value)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _WS_RE.sub(" ", text).strip()

    # Turn raw Hacker News RSS boilerplate into a clean editorial summary
    hn_match = _HN_BOILERPLATE_RE.search(text)
    if hn_match:
        points, comments = hn_match.group(1), hn_match.group(2)
        return f"Widely discussed across the tech community ({points} points, {comments} comments on Hacker News)."

    if len(text) > max_len:
        text = text[: max_len - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return text


def normalize_url(url: str) -> str:
    """Strip common tracking query parameters so duplicate URLs match reliably."""
    url = url.strip()
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url)
    query = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    return urllib.parse.urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/") or "/",
            urllib.parse.urlencode(query),
            "",
        )
    )


def parse_timestamp(raw: str | None) -> datetime:
    """Parse RSS (RFC 2822), Atom, or RDF ISO-8601 timestamps; default to UTC now."""
    now = datetime.now(timezone.utc)
    if not raw:
        return now
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass
    try:
        iso = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return now


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _child_text(elem: ET.Element, names: tuple[str, ...]) -> str:
    for child in elem:
        if _local_name(child.tag) in names:
            if child.text and child.text.strip():
                return child.text.strip()
            joined = "".join(child.itertext()).strip()
            if joined:
                return joined
    return ""


def _atom_link(elem: ET.Element) -> str:
    fallback = ""
    for child in elem:
        if _local_name(child.tag) == "link":
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate").lower()
            if href and rel == "alternate":
                return href
            if href and not fallback:
                fallback = href
            if not href and child.text and child.text.strip():
                fallback = child.text.strip()
    return fallback


def parse_feed_xml(xml_bytes: bytes, feed_meta: dict[str, Any]) -> list[RawItem]:
    """Parse RSS 2.0, Atom, or RDF XML bytes into normalized RawItem records."""
    text = xml_bytes.decode("utf-8", errors="replace")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    root = ET.fromstring(text)
    root_name = _local_name(root.tag)

    entries: list[ET.Element] = []
    if root_name == "feed":
        entries = [el for el in root if _local_name(el.tag) == "entry"]
    else:
        for child in root.iter():
            if _local_name(child.tag) == "item":
                entries.append(child)

    beat_hint = feed_meta.get("beat") or feed_meta.get("category", "tech")
    items: list[RawItem] = []
    for entry in entries:
        title = clean_html_text(_child_text(entry, ("title",)), max_len=240)
        raw_url = _atom_link(entry) or _child_text(entry, ("link", "id"))
        url = normalize_url(raw_url)
        if not title or not url.startswith(("http://", "https://")):
            continue

        raw_summary = _child_text(entry, ("summary", "description", "encoded", "content"))
        summary = clean_html_text(raw_summary, max_len=360)
        raw_date = _child_text(entry, ("published", "pubdate", "updated", "date"))
        published_at = parse_timestamp(raw_date).isoformat()

        item_id = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        items.append(
            RawItem(
                id=item_id,
                title=title,
                url=url,
                summary=summary,
                source=feed_meta["name"],
                category=beat_hint,
                trust_tier=feed_meta.get("trust_tier", "editorial"),
                published_at=published_at,
            )
        )
    return items


class CollectorAgent:
    """Role: Poll global AI, tech industry, and geopolitics wire feeds."""

    name = "Wire Collector Agent"
    role = "Polls global AI, tech & world RSS/Atom/RDF feeds, cleans text, and drops stale links"

    def __init__(self, timeout: int = 10, max_workers: int = 8) -> None:
        self.timeout = timeout
        self.max_workers = max_workers

    def _fetch_single_feed(self, feed_meta: dict[str, Any]) -> tuple[list[RawItem], str | None]:
        req = urllib.request.Request(
            feed_meta["url"],
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; PulseBrief/1.0; +https://github.com/karthikgowdaa17/signal-brief)",
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                xml_bytes = resp.read()
            items = parse_feed_xml(xml_bytes, feed_meta)
            return items, None
        except (urllib.error.URLError, ET.ParseError, TimeoutError, ValueError, OSError) as exc:
            return [], f"{feed_meta['name']}: {exc}"

    def run(
        self,
        feeds: list[dict[str, Any]],
        max_age_hours: int = 72,
        seen_urls: set[str] | None = None,
        demo_fixture_path: str | Path | None = None,
    ) -> tuple[list[RawItem], AgentStepLog]:
        t0 = time.perf_counter()
        notes: list[str] = []
        errors: list[str] = []
        raw_items: list[RawItem] = []

        if demo_fixture_path is not None:
            fixture_data = json.loads(Path(demo_fixture_path).read_text(encoding="utf-8"))
            now = datetime.now(timezone.utc)
            for idx, entry in enumerate(fixture_data["items"]):
                hours_ago = entry.get("hours_ago", idx % 20 + 1)
                pub = (now - timedelta(hours=hours_ago)).isoformat()
                url = normalize_url(entry["url"])
                raw_items.append(
                    RawItem(
                        id=hashlib.sha1(url.encode("utf-8")).hexdigest()[:12],
                        title=clean_html_text(entry["title"], max_len=240),
                        url=url,
                        summary=clean_html_text(entry.get("summary", ""), max_len=360),
                        source=entry["source"],
                        category=entry.get("beat", entry.get("category", "tech")),
                        trust_tier=entry.get("trust_tier", "editorial"),
                        published_at=pub,
                    )
                )
            notes.append(f"Loaded {len(raw_items)} sample items from offline fixture.")
            mode = "demo-fixture"
        else:
            enabled_feeds = [f for f in feeds if f.get("enabled", True)]
            notes.append(f"Polling {len(enabled_feeds)} live global RSS/Atom/RDF feeds.")
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                futures = {pool.submit(self._fetch_single_feed, feed): feed for feed in enabled_feeds}
                for fut in as_completed(futures):
                    items, err = fut.result()
                    if err:
                        errors.append(err)
                    else:
                        raw_items.extend(items)
            ok_count = len(enabled_feeds) - len(errors)
            notes.append(f"Fetched {len(raw_items)} entries from {ok_count}/{len(enabled_feeds)} feeds.")
            mode = "rss-live"

        cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
        seen_urls = seen_urls or set()
        unique_urls: set[str] = set()
        fresh_items: list[RawItem] = []
        skipped_old = 0
        skipped_seen = 0
        skipped_dup_url = 0

        for item in raw_items:
            if item.url in unique_urls:
                skipped_dup_url += 1
                continue
            unique_urls.add(item.url)
            if item.url in seen_urls:
                skipped_seen += 1
                continue
            pub_dt = parse_timestamp(item.published_at)
            if demo_fixture_path is None and pub_dt < cutoff:
                skipped_old += 1
                continue
            fresh_items.append(item)

        if skipped_dup_url or skipped_seen or skipped_old:
            notes.append(
                f"Removed {skipped_dup_url} duplicate URLs, {skipped_seen} already published, "
                f"and {skipped_old} older than {max_age_hours}h."
            )

        fresh_items.sort(key=lambda x: x.published_at, reverse=True)
        duration_ms = int((time.perf_counter() - t0) * 1000)
        log = AgentStepLog(
            agent_name=self.name,
            role=self.role,
            mode=mode,
            items_in=len(raw_items),
            items_out=len(fresh_items),
            duration_ms=duration_ms,
            notes=notes,
            errors=errors,
        )
        return fresh_items, log
