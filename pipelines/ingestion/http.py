"""Polite HTTP client for source adapters.

What "polite" means here (see docs/DATA_SOURCES.md, ethics guardrails):
- identifies itself with a descriptive User-Agent;
- waits at least `min_interval` seconds between requests to the same host;
- retries only transient failures (network errors, 429, 5xx) with exponential backoff,
  honouring `Retry-After` when the server sends it;
- checks robots.txt before fetching (RFC 9309 semantics: a 4xx robots.txt means
  "no rules", while an unreachable/5xx robots.txt means "do not crawl").

It never tries to get around authentication, CAPTCHAs or blocks.
"""

from __future__ import annotations

import logging
import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

import requests

from zariya_common.config.settings import get_settings
from zariya_common.utilities.timeutils import utc_now

log = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
# Network-level failures worth retrying. ChunkedEncodingError = connection dropped while the body was
# still downloading (seen live from AMIS on 2026-11-27: "Connection broken: ConnectionResetError 10054").
TRANSIENT_ERRORS = (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError,
                    requests.exceptions.ContentDecodingError)
MAX_RETRY_AFTER_SECONDS = 120.0


class FetchError(RuntimeError):
    """Raised when a request still fails after all retries."""


class RobotsDisallowed(RuntimeError):
    """Raised when robots.txt does not allow fetching a URL."""


@dataclass(frozen=True)
class HttpResult:
    method: str
    request_url: str
    final_url: str
    status_code: int
    content: bytes
    content_type: str | None
    headers: dict[str, str]
    fetched_at: datetime
    elapsed_seconds: float
    attempts: int
    params: dict[str, Any] | None = None
    form_keys: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class PoliteHttpClient:
    def __init__(
        self,
        *,
        user_agent: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        min_interval: float | None = None,
        backoff_base: float = 2.0,
        respect_robots: bool = True,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        cfg = get_settings()
        self.user_agent = user_agent or cfg.user_agent
        self.timeout = timeout if timeout is not None else cfg.request_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else cfg.max_retries
        self.min_interval = min_interval if min_interval is not None else cfg.min_seconds_between_requests
        self.backoff_base = backoff_base
        self.respect_robots = respect_robots
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = self.user_agent
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | bool] = {}
        self.request_count = 0

    # ------------------------------------------------------------------ public API
    def get(self, url: str, *, params: Mapping[str, Any] | None = None,
            headers: Mapping[str, str] | None = None) -> HttpResult:
        return self._request("GET", url, params=dict(params) if params else None, headers=headers)

    def post(self, url: str, *, data: Mapping[str, Any],
             headers: Mapping[str, str] | None = None) -> HttpResult:
        return self._request("POST", url, data=dict(data), headers=headers)

    def robots_status(self, url: str) -> str:
        """Return 'allowed', 'disallowed', 'no_robots_file' or 'robots_unreachable' (for audit notes)."""
        parser = self._robots_for(url)
        if parser is True:
            return "no_robots_file"
        if parser is False:
            return "robots_unreachable"
        return "allowed" if parser.can_fetch(self.user_agent, url) else "disallowed"

    def allowed_by_robots(self, url: str) -> bool:
        return self.robots_status(url) in ("allowed", "no_robots_file")

    # ------------------------------------------------------------------ internals
    @staticmethod
    def _host_key(url: str) -> str:
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}".lower()

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | bool:
        key = self._host_key(url)
        if key not in self._robots:
            robots_url = f"{key}/robots.txt"
            try:
                res = self._send("GET", robots_url, check_robots=False)
            except FetchError:
                self._robots[key] = False  # unreachable -> do not crawl (RFC 9309 §2.3.1.4)
            else:
                if 400 <= res.status_code < 500:
                    self._robots[key] = True  # no robots.txt -> no restrictions (RFC 9309 §2.3.1.3)
                elif not res.ok:
                    self._robots[key] = False
                else:
                    parser = urllib.robotparser.RobotFileParser()
                    parser.parse(res.text.splitlines())
                    self._robots[key] = parser
        return self._robots[key]

    def _wait_turn(self, url: str) -> None:
        key = self._host_key(url)
        last = self._last_request_at.get(key)
        if last is not None:
            remaining = self.min_interval - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at[key] = self._clock()

    def _backoff_seconds(self, attempt: int, response: requests.Response | None) -> float:
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.strip().isdigit():
                return min(float(retry_after), MAX_RETRY_AFTER_SECONDS)
        return self.backoff_base ** attempt  # 1, 2, 4, ... seconds

    def _request(self, method: str, url: str, **kwargs: Any) -> HttpResult:
        return self._send(method, url, check_robots=self.respect_robots, **kwargs)

    def _send(self, method: str, url: str, *, check_robots: bool,
              params: dict[str, Any] | None = None, data: dict[str, Any] | None = None,
              headers: Mapping[str, str] | None = None) -> HttpResult:
        if check_robots and not self.allowed_by_robots(url):
            raise RobotsDisallowed(f"robots.txt does not allow {url} ({self.robots_status(url)})")

        last_error: str = ""
        for attempt in range(self.max_retries + 1):
            self._wait_turn(url)
            started = self._clock()
            fetched_at = utc_now()
            response: requests.Response | None = None
            try:
                self.request_count += 1
                response = self.session.request(method, url, params=params, data=data,
                                                headers=dict(headers or {}), timeout=self.timeout)
            except TRANSIENT_ERRORS as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                log.warning("%s %s failed (attempt %d): %s", method, url, attempt + 1, last_error)
            else:
                if response.status_code not in RETRYABLE_STATUS or attempt == self.max_retries:
                    return HttpResult(
                        method=method,
                        request_url=url,
                        final_url=response.url,
                        status_code=response.status_code,
                        content=response.content,
                        content_type=response.headers.get("Content-Type"),
                        headers={k: v for k, v in response.headers.items()
                                 if k.lower() in ("content-type", "last-modified", "etag", "date",
                                                  "content-length", "server")},
                        fetched_at=fetched_at,
                        elapsed_seconds=round(self._clock() - started, 3),
                        attempts=attempt + 1,
                        params=params,
                        form_keys=sorted(data.keys()) if data else [],
                    )
                last_error = f"HTTP {response.status_code}"
                log.warning("%s %s returned %s (attempt %d)", method, url, response.status_code, attempt + 1)
            if attempt < self.max_retries:
                self._sleep(self._backoff_seconds(attempt, response))
        raise FetchError(f"{method} {url} failed after {self.max_retries + 1} attempts: {last_error}")
