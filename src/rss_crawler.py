"""
Generic RSS crawler.
Reads one or more RSS/Atom feed URLs defined in sources.yaml and
returns a list of Article objects.
"""
import logging
import re
import feedparser
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List, Optional
from bs4 import BeautifulSoup

from .models import Article
from .session import RateLimitedSession

logger = logging.getLogger(__name__)


def _parse_date(entry: feedparser.FeedParserDict) -> Optional[datetime]:
    """Try all common date fields in a feed entry."""
    for field in ("published", "updated", "created"):
        raw = entry.get(f"{field}_parsed") or entry.get(field)
        if raw is None:
            continue
        try:
            if isinstance(raw, str):
                return parsedate_to_datetime(raw).astimezone(timezone.utc)
            # struct_time from feedparser
            import time as _time
            return datetime(*raw[:6], tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def _extract_image(entry: feedparser.FeedParserDict) -> str:
    """Pull the best image URL out of a feed entry."""
    # media:content / media:thumbnail
    for mc in entry.get("media_content", []):
        if mc.get("url"):
            return mc["url"]
    for mt in entry.get("media_thumbnail", []):
        if mt.get("url"):
            return mt["url"]

    # enclosure
    for enc in entry.get("enclosures", []):
        if enc.get("type", "").startswith("image"):
            return enc.get("href", "")

    # img tag inside description/summary
    for field in ("summary", "content"):
        html = ""
        if field == "content" and entry.get("content"):
            html = entry["content"][0].get("value", "")
        else:
            html = entry.get(field, "")
        if html:
            soup = BeautifulSoup(html, "lxml")
            img = soup.find("img")
            if img and img.get("src"):
                return img["src"]
    return ""


def _clean_html(html: str) -> str:
    """Strip HTML tags and collapse whitespace."""
    if not html or len(html) < 10 or "<" not in html:
        return re.sub(r"\s+", " ", html).strip() if html else ""
    text = BeautifulSoup(html, "lxml").get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


class RSSCrawler:
    def __init__(self, source_config: dict, session: Optional[RateLimitedSession] = None):
        self.cfg = source_config
        self.session = session or RateLimitedSession(delay=1.0)

    def crawl(self) -> List[Article]:
        articles: List[Article] = []
        feeds = self.cfg.get("feeds", [])
        if not feeds:
            logger.warning("[%s] No feeds configured.", self.cfg["id"])
            return articles

        for feed_cfg in feeds:
            feed_url = feed_cfg.get("url", "")
            topic = feed_cfg.get("topic", self.cfg.get("group", "general"))
            try:
                items = self._crawl_feed(feed_url, topic)
                logger.info("[%s] %s → %d items", self.cfg["id"], feed_url, len(items))
                articles.extend(items)
            except Exception as exc:
                logger.warning("[%s] Feed failed (%s): %s", self.cfg["id"], feed_url, exc)

        return articles

    def _crawl_feed(self, feed_url: str, topic: str) -> List[Article]:
        # feedparser can accept a URL directly; we pass the raw bytes via
        # our session so rate-limiting and headers are respected.
        try:
            resp = self.session.get(feed_url)
            if resp.status_code != 200:
                logger.warning("[%s] HTTP %d for %s", self.cfg["id"], resp.status_code, feed_url)
                return []
            raw = resp.content
        except Exception as exc:
            logger.warning("[%s] Request error: %s", self.cfg["id"], exc)
            return []

        feed = feedparser.parse(raw)

        if not feed.entries:
            reason = str(feed.bozo_exception) if feed.bozo else "empty feed"
            logger.warning("[%s] No entries from %s (%s)", self.cfg["id"], feed_url, reason)
            return []

        articles = []
        for entry in feed.entries:
            url = entry.get("link") or entry.get("id", "")
            if not url:
                continue
            title = _clean_html(entry.get("title", "")).strip()
            if not title:
                continue

            # Description: prefer summary over content
            description = _clean_html(
                entry.get("summary", "") or (
                    entry["content"][0]["value"] if entry.get("content") else ""
                )
            )[:1000]

            articles.append(
                Article(
                    url=url,
                    title=title,
                    source_id=self.cfg["id"],
                    source_name=self.cfg["name"],
                    group=self.cfg.get("group", ""),
                    topic=topic,
                    language=self.cfg.get("language", "vi"),
                    description=description,
                    image_url=_extract_image(entry),
                    published_at=_parse_date(entry),
                )
            )

        return articles
