"""
Generic HTML crawler driven by CSS selectors defined in sources.yaml.

Flow:
  1. Fetch the listing page(s)
  2. Extract article links using `selectors.article_links`
  3. For each link, fetch the article page and extract fields
  4. Return a list of Article objects

`fetch_content` is opt-in (--fetch-content flag) because it multiplies
request volume. Without it, only listing-page metadata is returned.
"""
import logging
import re
import time
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from dateutil import parser as dateparser

from .models import Article
from .session import RateLimitedSession

logger = logging.getLogger(__name__)

MAX_ARTICLES_PER_LISTING = 50  # guard against runaway scraping


def _abs_url(href: str, base: str) -> str:
    if href.startswith("http"):
        return href
    return urljoin(base, href)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip() if text else ""


def _parse_date(text: str) -> Optional[datetime]:
    if not text:
        return None
    try:
        return dateparser.parse(text, dayfirst=True, fuzzy=True).replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _first(soup: BeautifulSoup, selectors: str) -> Optional[str]:
    """Try comma-separated CSS selectors, return first match's text."""
    for sel in [s.strip() for s in selectors.split(",")]:
        el = soup.select_one(sel)
        if el:
            return _clean(el.get_text())
    return None


def _first_attr(soup: BeautifulSoup, selectors: str, attr: str) -> str:
    for sel in [s.strip() for s in selectors.split(",")]:
        el = soup.select_one(sel)
        if el and el.get(attr):
            return el[attr]
    return ""


def _extract_links(soup: BeautifulSoup, selector: str, base_url: str) -> List[str]:
    urls = []
    seen = set()
    for sel in [s.strip() for s in selector.split(",")]:
        for a in soup.select(sel):
            href = a.get("href", "")
            if href and href not in seen:
                seen.add(href)
                urls.append(_abs_url(href, base_url))
    return urls


class HTMLCrawler:
    def __init__(
        self,
        source_config: dict,
        session: Optional[RateLimitedSession] = None,
        fetch_content: bool = False,
    ):
        self.cfg = source_config
        self.session = session or RateLimitedSession(delay=1.5)
        self.fetch_content = fetch_content
        self.sel = source_config.get("selectors", {})

    # ── Public ──────────────────────────────────────────────────────────

    def crawl(self) -> List[Article]:
        articles: List[Article] = []
        listings = self._build_listing_urls()
        for listing_url, topic in listings:
            try:
                items = self._crawl_listing(listing_url, topic)
                logger.info("[%s] %s → %d items", self.cfg["id"], listing_url, len(items))
                articles.extend(items)
            except Exception as exc:
                logger.warning("[%s] Listing failed (%s): %s", self.cfg["id"], listing_url, exc)
        return articles

    # ── Internals ────────────────────────────────────────────────────────

    def _build_listing_urls(self) -> List[tuple[str, str]]:
        default_topic = self.cfg.get("group", "general")
        results = [(self.cfg["listing_url"], default_topic)]
        for extra in self.cfg.get("extra_listings", []):
            results.append((extra["url"], extra.get("topic", default_topic)))
        return results

    def _crawl_listing(self, listing_url: str, topic: str) -> List[Article]:
        soup = self._fetch_soup(listing_url)
        if soup is None:
            return []

        link_sel = self.sel.get("article_links", "a")
        links = _extract_links(soup, link_sel, listing_url)
        links = links[:MAX_ARTICLES_PER_LISTING]

        articles = []
        for url in links:
            try:
                article = self._build_article(url, topic)
                if article:
                    articles.append(article)
            except Exception as exc:
                logger.debug("[%s] Article failed (%s): %s", self.cfg["id"], url, exc)

        return articles

    def _build_article(self, url: str, topic: str) -> Optional[Article]:
        if self.fetch_content:
            soup = self._fetch_soup(url)
        else:
            soup = None

        # Title: from article page if available, else use URL path as fallback
        title = ""
        if soup:
            title = _first(soup, self.sel.get("title", "h1")) or ""
        if not title:
            # Derive readable title from URL path (best-effort)
            path = urlparse(url).path.rstrip("/").split("/")[-1]
            title = re.sub(r"[-_]", " ", path).strip()
        if not title:
            return None

        description = ""
        content = ""
        image_url = ""
        published_at = None

        if soup:
            description = _first(soup, self.sel.get("description", ".sapo,.lead")) or ""
            if self.fetch_content:
                content_el = soup.select_one(self.sel.get("content", ".article-content"))
                content = _clean(content_el.get_text()) if content_el else ""
            date_text = _first(soup, self.sel.get("date", "time,.date")) or ""
            published_at = _parse_date(date_text)
            img_sel = self.sel.get("image", "img")
            image_url = _first_attr(soup, img_sel, "src") or _first_attr(soup, img_sel, "data-src")

        return Article(
            url=url,
            title=title[:500],
            source_id=self.cfg["id"],
            source_name=self.cfg["name"],
            group=self.cfg.get("group", ""),
            topic=topic,
            language=self.cfg.get("language", "vi"),
            description=description[:1000],
            content=content,
            image_url=image_url,
            published_at=published_at,
        )

    def _fetch_soup(self, url: str) -> Optional[BeautifulSoup]:
        try:
            resp = self.session.get(url)
            if resp.status_code != 200:
                logger.debug("[%s] HTTP %d: %s", self.cfg["id"], resp.status_code, url)
                return None
            # Detect encoding from headers or meta charset
            resp.encoding = resp.apparent_encoding or "utf-8"
            return BeautifulSoup(resp.text, "lxml")
        except Exception as exc:
            logger.debug("[%s] Fetch error (%s): %s", self.cfg["id"], url, exc)
            return None
