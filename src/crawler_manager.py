"""
CrawlerManager — loads sources.yaml, selects sources based on filters,
instantiates the correct crawler type, runs them, and persists results.
"""
import logging
from pathlib import Path
from typing import List, Optional

import yaml

from .models import Article
from .storage import Storage
from .session import RateLimitedSession
from .rss_crawler import RSSCrawler
from .html_crawler import HTMLCrawler

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent.parent / "config" / "sources.yaml"


def _load_sources(config_path: Path = CONFIG_PATH) -> List[dict]:
    with open(config_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("sources", [])


class CrawlerManager:
    def __init__(
        self,
        config_path: Path = CONFIG_PATH,
        delay: float = 1.2,
        fetch_content: bool = False,
    ):
        self.sources = _load_sources(config_path)
        self.fetch_content = fetch_content
        self._session = RateLimitedSession(delay=delay)
        self.storage = Storage()

    # ── Source selection helpers ─────────────────────────────────────────

    def list_sources(self) -> List[dict]:
        return [
            {
                "id": s["id"],
                "name": s["name"],
                "type": s["type"],
                "tier": s.get("tier", "-"),
                "group": s.get("group", "-"),
                "language": s.get("language", "vi"),
            }
            for s in self.sources
        ]

    def _filter_sources(
        self,
        source_ids: Optional[List[str]] = None,
        groups: Optional[List[str]] = None,
        tiers: Optional[List[int]] = None,
        language: Optional[str] = None,
    ) -> List[dict]:
        result = self.sources
        if source_ids:
            result = [s for s in result if s["id"] in source_ids]
        if groups:
            result = [s for s in result if s.get("group") in groups]
        if tiers:
            result = [s for s in result if s.get("tier") in tiers]
        if language:
            result = [s for s in result if s.get("language") == language]
        return result

    # ── Crawl entry-point ────────────────────────────────────────────────

    def run(
        self,
        source_ids: Optional[List[str]] = None,
        groups: Optional[List[str]] = None,
        tiers: Optional[List[int]] = None,
        language: Optional[str] = None,
        save: bool = True,
    ) -> tuple[List[Article], dict]:
        """
        Run crawlers and optionally persist results.
        Returns (all_articles, summary_stats).
        """
        targets = self._filter_sources(source_ids, groups, tiers, language)
        if not targets:
            logger.warning("No sources matched the given filters.")
            return [], {}

        all_articles: List[Article] = []
        per_source: dict = {}

        for src_cfg in targets:
            src_id = src_cfg["id"]
            logger.info("── Crawling [%s] %s ──", src_cfg["type"].upper(), src_id)
            try:
                articles = self._run_one(src_cfg)
            except Exception as exc:
                logger.error("[%s] Unhandled error: %s", src_id, exc)
                articles = []

            new, dupes = (0, 0)
            if save and articles:
                new, dupes = self.storage.save_many(articles)

            per_source[src_id] = {
                "total": len(articles),
                "new": new,
                "duplicates": dupes,
            }
            all_articles.extend(articles)
            logger.info("[%s] done — %d total, %d new", src_id, len(articles), new)

        return all_articles, per_source

    def _run_one(self, src_cfg: dict) -> List[Article]:
        crawler_type = src_cfg.get("type", "rss")
        if crawler_type == "rss":
            return RSSCrawler(src_cfg, session=self._session).crawl()
        elif crawler_type == "html":
            return HTMLCrawler(
                src_cfg, session=self._session, fetch_content=self.fetch_content
            ).crawl()
        else:
            logger.warning("[%s] Unknown crawler type: %s", src_cfg["id"], crawler_type)
            return []
