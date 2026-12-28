"""Wire Collector module + stdlib article paragraph extractor.

Polls free global RSS/Atom/RDF feeds across 7 topics, cleans HTML & Hacker News
boilerplate, preserves full RSS descriptions, and provides a gentle stdlib `<p>`
extractor to fetch real opening paragraphs for published stories.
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
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from ..models import AgentStepLog, RawItem

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_HN_BOILERPLATE_RE = re.compile(
    r"Article URL:.*?Points:\s*(\d+)\s*#\s*Comments:\s*(\d+)", re.I
)
_BOILERPLATE_PHRASES = (
    "cookie", "subscribe", "sign up for", "newsletter", "all rights reserved",
    "terms of service", "privacy policy", "enable javascript", "advertisement",
    "read more:", "follow us on", "share this article", "copyright ©",
    "skip to content", "log in", "already a subscriber", "support our journalism",
    "gift this article", "listen to this article", "you are using an outdated browser",
    "accept all", "manage preferences", "breaking news alerts", "get the app",
    "related stories", "most read", "recommended for you", "sign in to comment",
    "comments are closed", "photo by", "image source", "getty images", "reuters/",
    "account subscription benefits", "premium stories", "unlimited access",
    "digital edition", "e-paper", "to enjoy uninterrupted", "sign up to read",
    "log in to continue", "continue reading by subscribing",
)
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "source", "fbclid", "gclid", "mc_cid", "mc_eid", "ocid", "at_medium",
    "at_campaign",
}


def is_boilerplate_text(text: str) -> bool:
    """Return True if a snippet looks like a paywall, subscription, or cookie banner."""
    low = text.lower()
    return any(
        marker in low
        for marker in (
            "account subscription benefits",
            "premium stories",
            "already a subscriber",
            "subscribe now",
            "unlimited access",
            "continue reading by subscribing",
            "sign up to read",
            "to enjoy uninterrupted",
            "enable javascript",
            "accept all cookies",
        )
    )


def clean_html_text(value: str | None, max_len: int = 500) -> str:
    """Strip HTML tags, paywall banners, and boilerplate into clean grounding text."""
    if not value:
        return ""
    text = html.unescape(value)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _WS_RE.sub(" ", text).strip()

    if is_boilerplate_text(text):
        return ""

    hn_match = _HN_BOILERPLATE_RE.search(text)
    if hn_match:
        points, comments = hn_match.group(1), hn_match.group(2)
        return f"Community discussion on Hacker News ({points} points, {comments} comments)."

    if len(text) > max_len:
        text = text[: max_len - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return text


class _ParagraphExtractor(HTMLParser):
    """Minimal stdlib HTML parser extracting visible body paragraphs."""

    _SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_p = False
        self._buf: list[str] = []
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif t == "p" and self._skip_depth == 0:
            self._in_p = True
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "p" and self._in_p:
            self._in_p = False
            text = _WS_RE.sub(" ", "".join(self._buf)).strip()
            if len(text) >= 65:
                self.paragraphs.append(text)
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_p and self._skip_depth == 0:
            self._buf.append(data)


def fetch_article_paragraphs(url: str, max_paragraphs: int = 3, timeout: int = 6) -> list[str]:
    """Fetch 2-3 clean opening body paragraphs from an article URL (stdlib only).

    Returns [] gracefully on timeouts, paywalls, non-HTML responses, or blocked sites.
    """
    if not url.startswith(("http://", "https://")):
        return []
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "").lower()
            if "html" not in ctype:
                return []
            raw_bytes = resp.read(350_000)  # cap download size for speed & tiny RAM
        html_text = raw_bytes.decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return []

    parser = _ParagraphExtractor()
    try:
        parser.feed(html_text)
    except Exception:
        return []

    clean_paras: list[str] = []
    seen_prefix: set[str] = set()
    for p in parser.paragraphs:
        lower = p.lower()
        if any(phrase in lower for phrase in _BOILERPLATE_PHRASES):
            continue
        if p.count(".") == 0 and len(p) < 110:
            continue
        if len(p) > 480:
            p = p[:477].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
        prefix = lower[:45]
        if prefix in seen_prefix:
            continue
        seen_prefix.add(prefix)
        clean_paras.append(p)
        if len(clean_paras) >= max_paragraphs:
            break
    return clean_paras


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

        raw_summary = _child_text(entry, ("description", "summary", "content"))
        summary = clean_html_text(raw_summary, max_len=500)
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
    """Role: Poll global RSS/Atom/RDF feeds across all 7 news topics."""

    name = "Wire Collector Agent"
    role = "Polls 28 global feeds across AI, Tech, Geopolitics, India, Markets, Science & Cyber"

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
            return parse_feed_xml(xml_bytes, feed_meta), None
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
                        summary=clean_html_text(entry.get("summary", ""), max_len=1200),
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
