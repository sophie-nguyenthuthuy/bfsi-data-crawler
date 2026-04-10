"""
Shared requests.Session with:
  - browser-like User-Agent
  - automatic retry on transient errors
  - configurable rate-limiting delay between requests
"""
import time
import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

RETRY_STRATEGY = Retry(
    total=3,
    backoff_factor=1.5,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET", "HEAD"],
    raise_on_status=False,
)


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    adapter = HTTPAdapter(max_retries=RETRY_STRATEGY)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class RateLimitedSession:
    """Thin wrapper that enforces a minimum delay between requests."""

    def __init__(self, delay: float = 1.0, timeout: int = 15):
        self._session = make_session()
        self.delay = delay
        self.timeout = timeout
        self._last_request: float = 0.0

    def get(self, url: str, **kwargs) -> requests.Response:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        try:
            resp = self._session.get(url, timeout=self.timeout, **kwargs)
            self._last_request = time.monotonic()
            return resp
        except requests.RequestException as exc:
            logger.warning("GET %s failed: %s", url, exc)
            raise
