import sqlite3
import json
import csv
from pathlib import Path
from datetime import datetime
from typing import List, Optional
from .models import Article

DB_PATH = Path(__file__).parent.parent / "data" / "bfsi.db"
OUTPUT_DIR = Path(__file__).parent.parent / "output"

DDL = """
CREATE TABLE IF NOT EXISTS articles (
    id          TEXT PRIMARY KEY,
    url         TEXT UNIQUE NOT NULL,
    title       TEXT NOT NULL,
    source_id   TEXT NOT NULL,
    source_name TEXT NOT NULL,
    group_name  TEXT NOT NULL,
    topic       TEXT NOT NULL,
    language    TEXT NOT NULL,
    description TEXT,
    content     TEXT,
    image_url   TEXT,
    published_at TEXT,
    crawled_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_source    ON articles(source_id);
CREATE INDEX IF NOT EXISTS idx_topic     ON articles(topic);
CREATE INDEX IF NOT EXISTS idx_pub_date  ON articles(published_at);
CREATE INDEX IF NOT EXISTS idx_language  ON articles(language);
"""


class Storage:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript(DDL)

    def save(self, article: Article) -> bool:
        """Insert article; returns True if new, False if duplicate."""
        d = article.to_dict()
        sql = """
            INSERT OR IGNORE INTO articles
            (id, url, title, source_id, source_name, group_name, topic, language,
             description, content, image_url, published_at, crawled_at)
            VALUES
            (:id, :url, :title, :source_id, :source_name, :group, :topic, :language,
             :description, :content, :image_url, :published_at, :crawled_at)
        """
        with self._conn() as conn:
            cur = conn.execute(sql, d)
            return cur.rowcount > 0

    def save_many(self, articles: List[Article]) -> tuple[int, int]:
        """Returns (new, duplicate) counts."""
        new, dupes = 0, 0
        for a in articles:
            if self.save(a):
                new += 1
            else:
                dupes += 1
        return new, dupes

    def exists(self, url: str) -> bool:
        uid = __import__("hashlib").sha256(url.encode()).hexdigest()[:24]
        with self._conn() as conn:
            row = conn.execute("SELECT 1 FROM articles WHERE id=?", (uid,)).fetchone()
            return row is not None

    def query(
        self,
        source_id: Optional[str] = None,
        topic: Optional[str] = None,
        group: Optional[str] = None,
        language: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[dict]:
        clauses, params = [], []
        if source_id:
            clauses.append("source_id = ?")
            params.append(source_id)
        if topic:
            clauses.append("topic = ?")
            params.append(topic)
        if group:
            clauses.append("group_name = ?")
            params.append(group)
        if language:
            clauses.append("language = ?")
            params.append(language)
        if since:
            clauses.append("crawled_at >= ?")
            params.append(since.isoformat())
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)
        sql = f"SELECT * FROM articles {where} ORDER BY crawled_at DESC LIMIT ?"
        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def stats(self) -> dict:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            by_source = conn.execute(
                "SELECT source_name, COUNT(*) as n FROM articles GROUP BY source_id ORDER BY n DESC"
            ).fetchall()
            by_topic = conn.execute(
                "SELECT topic, COUNT(*) as n FROM articles GROUP BY topic ORDER BY n DESC"
            ).fetchall()
            return {
                "total": total,
                "by_source": [dict(r) for r in by_source],
                "by_topic": [dict(r) for r in by_topic],
            }

    # ── Export ──────────────────────────────────────────────────────────

    def export_json(self, filename: Optional[str] = None, **filters) -> Path:
        rows = self.query(**filters, limit=999_999)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        if not filename:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"bfsi_articles_{ts}.json"
        path = OUTPUT_DIR / filename
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def export_csv(self, filename: Optional[str] = None, **filters) -> Path:
        rows = self.query(**filters, limit=999_999)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        if not filename:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"bfsi_articles_{ts}.csv"
        path = OUTPUT_DIR / filename
        if rows:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        return path
