"""Real-time live news aggregator with short-TTL caching and graceful fallback."""
from __future__ import annotations

import hashlib
import html
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Literal

import httpx

from .schemas import LiveNewsItem, LiveNewsResponse

NewsCategory = Literal["all", "world", "tech", "business", "science"]

_FEED_SOURCES: dict[str, list[tuple[str, str, str]]] = {
    "world": [("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "world")],
    "tech": [("Hacker News", "https://hnrss.org/frontpage", "tech")],
    "business": [("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "business")],
    "science": [("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", "science")],
}

_CACHE_TTL_SECONDS = 45.0
_cache: dict[str, tuple[float, LiveNewsResponse]] = {}
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str | None, max_len: int = 220) -> str:
    if not raw:
        return ""
    stripped = _TAG_RE.sub("", html.unescape(raw))
    collapsed = " ".join(stripped.split())
    if len(collapsed) > max_len:
        return collapsed[: max_len - 1].rstrip() + "…"
    return collapsed


def _parse_pub_date(raw: str | None) -> datetime:
    if raw:
        try:
            dt = parsedate_to_datetime(raw.strip())
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


def _parse_rss(xml_bytes: bytes, source: str, category: str) -> list[LiveNewsItem]:
    items: list[LiveNewsItem] = []
    root = ET.fromstring(xml_bytes)
    for node in root.findall(".//item")[:15]:
        title = _clean_text(node.findtext("title"), max_len=160)
        link = (node.findtext("link") or "").strip()
        if not title or not link:
            continue
        summary = _clean_text(node.findtext("description"), max_len=200) or f"Latest update from {source}."
        pub_dt = _parse_pub_date(node.findtext("pubDate"))
        item_id = hashlib.sha256(f"{source}:{link}".encode("utf-8")).hexdigest()[:16]
        items.append(
            LiveNewsItem(
                id=item_id,
                title=title,
                summary=summary,
                url=link,
                source=source,
                category=category,
                published_at=pub_dt,
            )
        )
    return items


def _fallback_items(category: str) -> list[LiveNewsItem]:
    now = datetime.now(timezone.utc)
    samples = [
        LiveNewsItem(
            id="fallback-world-1",
            title="Global markets and policy leaders react to new digital infrastructure initiatives",
            summary="Live news wire is temporarily using cached headlines while upstream RSS feeds reconnect.",
            url="https://www.bbc.com/news/world",
            source="Brief Wire",
            category="world",
            published_at=now,
        ),
        LiveNewsItem(
            id="fallback-tech-1",
            title="Open-source distributed systems and AI tooling continue rapid adoption across startups",
            summary="Engineering teams highlight reliability, observability, and real-time event pipelines.",
            url="https://news.ycombinator.com",
            source="Brief Tech",
            category="tech",
            published_at=now,
        ),
    ]
    if category == "all":
        return samples
    filtered = [item for item in samples if item.category == category]
    return filtered or samples[:1]


def fetch_live_news(category: NewsCategory = "all", limit: int = 15) -> LiveNewsResponse:
    now_mono = time.monotonic()
    cached = _cache.get(category)
    if cached and (now_mono - cached[0]) < _CACHE_TTL_SECONDS:
        resp = cached[1]
        return LiveNewsResponse(
            items=resp.items[:limit],
            category=resp.category,
            fetched_at=resp.fetched_at,
            live=resp.live,
        )

    sources = (
        _FEED_SOURCES["world"] + _FEED_SOURCES["tech"]
        if category == "all"
        else _FEED_SOURCES.get(category, _FEED_SOURCES["world"])
    )

    collected: list[LiveNewsItem] = []
    live_ok = False
    with httpx.Client(timeout=5.0, follow_redirects=True, headers={"User-Agent": "BriefNewsFeed/1.0"}) as client:
        for source_name, url, cat in sources:
            try:
                response = client.get(url)
                if response.status_code == 200 and response.content:
                    collected.extend(_parse_rss(response.content, source_name, cat))
                    live_ok = True
            except Exception:
                continue

    if not collected:
        collected = _fallback_items(category)

    collected.sort(key=lambda item: item.published_at, reverse=True)
    result = LiveNewsResponse(
        items=collected[:30],
        category=category,
        fetched_at=datetime.now(timezone.utc),
        live=live_ok,
    )
    _cache[category] = (now_mono, result)
    return LiveNewsResponse(
        items=result.items[:limit],
        category=result.category,
        fetched_at=result.fetched_at,
        live=result.live,
    )
