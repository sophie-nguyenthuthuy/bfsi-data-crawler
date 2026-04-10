from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional
import hashlib
import json


@dataclass
class Article:
    url: str
    title: str
    source_id: str        # e.g. "cafef"
    source_name: str      # e.g. "CafeF"
    group: str            # e.g. "bfsi_native"
    topic: str            # e.g. "banking", "securities"
    language: str         # "vi" or "en"
    description: str = ""
    content: str = ""
    image_url: str = ""
    published_at: Optional[datetime] = None
    crawled_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def id(self) -> str:
        return hashlib.sha256(self.url.encode()).hexdigest()[:24]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        d["published_at"] = self.published_at.isoformat() if self.published_at else None
        d["crawled_at"] = self.crawled_at.isoformat()
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)
