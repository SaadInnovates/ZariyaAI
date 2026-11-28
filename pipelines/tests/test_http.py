"""PoliteHttpClient tests with a fake session (no network)."""

import pytest
import requests

from pipelines.ingestion.http import FetchError, PoliteHttpClient, RobotsDisallowed


class FakeResponse:
    def __init__(self, status=200, body=b"ok", headers=None, url="http://h/x"):
        self.status_code = status
        self.content = body
        self.text = body.decode()
        self.headers = headers or {"Content-Type": "text/html"}
        self.url = url


class FakeSession:
    def __init__(self, script):
        self.script = list(script)  # list of (url_substring, response_or_exception)
        self.headers = {}
        self.calls = []

    def request(self, method, url, **kw):
        self.calls.append((method, url))
        for i, (match, outcome) in enumerate(self.script):
            if match in url:
                self.script.pop(i)
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome
        raise AssertionError(f"unexpected request {url}")


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(round(s, 3))
        self.t += s


def client(script, **kw):
    clock = Clock()
    c = PoliteHttpClient(session=FakeSession(script), sleep=clock.sleep, clock=clock.now,
                         min_interval=kw.pop("min_interval", 5), max_retries=kw.pop("max_retries", 2),
                         user_agent="TestBot/1", **kw)
    return c, clock


def test_missing_robots_means_allowed_and_ua_is_set():
    c, _ = client([("robots.txt", FakeResponse(404)), ("/page", FakeResponse(200, b"hello"))])
    r = c.get("http://h/page")
    assert r.ok and r.text == "hello" and r.attempts == 1
    assert c.session.headers["User-Agent"] == "TestBot/1"
    assert c.robots_status("http://h/page") == "no_robots_file"


def test_robots_disallow_is_respected():
    robots = FakeResponse(200, b"User-agent: *\nDisallow: /private\n")
    c, _ = client([("robots.txt", robots)])
    with pytest.raises(RobotsDisallowed):
        c.get("http://h/private/data")


def test_unreachable_robots_means_do_not_crawl():
    c, _ = client([("robots.txt", requests.ConnectionError("down"))] * 3)
    with pytest.raises(RobotsDisallowed):
        c.get("http://h/page")


def test_retries_transient_errors_with_backoff_then_succeeds():
    c, clock = client([("robots.txt", FakeResponse(404)),
                       ("/p", FakeResponse(503)), ("/p", requests.Timeout("slow")), ("/p", FakeResponse(200))],
                      min_interval=0)
    r = c.get("http://h/p")
    assert r.ok and r.attempts == 3
    assert clock.sleeps == [1.0, 2.0]  # exponential backoff 2**0, 2**1


def test_retry_after_header_is_honoured():
    c, clock = client([("robots.txt", FakeResponse(404)),
                       ("/p", FakeResponse(429, headers={"Retry-After": "7"})), ("/p", FakeResponse(200))],
                      min_interval=0)
    c.get("http://h/p")
    assert 7.0 in clock.sleeps


def test_gives_up_after_max_retries():
    c, _ = client([("robots.txt", FakeResponse(404))] + [("/p", requests.ConnectionError("x"))] * 3, min_interval=0)
    with pytest.raises(FetchError):
        c.get("http://h/p")


def test_non_retryable_status_is_returned_not_retried():
    c, _ = client([("robots.txt", FakeResponse(404)), ("/p", FakeResponse(404))], min_interval=0)
    r = c.get("http://h/p")
    assert r.status_code == 404 and r.attempts == 1


def test_min_interval_between_requests_to_same_host():
    c, clock = client([("robots.txt", FakeResponse(404)), ("/a", FakeResponse()), ("/b", FakeResponse())],
                      min_interval=5)
    c.get("http://h/a")
    c.get("http://h/b")
    assert clock.sleeps.count(5.0) >= 2  # robots->a and a->b each waited the full interval


def test_post_records_form_keys_only():
    c, _ = client([("robots.txt", FakeResponse(404)), ("/f", FakeResponse())], min_interval=0)
    r = c.post("http://h/f", data={"b": "2", "a": "1"})
    assert r.form_keys == ["a", "b"] and r.method == "POST"


def test_connection_dropped_mid_body_is_retried():
    """Regression: AMIS reset the connection while the body was downloading (ChunkedEncodingError)."""
    broken = requests.exceptions.ChunkedEncodingError("Connection broken: ConnectionResetError(10054)")
    c, clock = client([("robots.txt", FakeResponse(404)), ("/p", broken), ("/p", FakeResponse(200))], min_interval=0)
    r = c.get("http://h/p")
    assert r.ok and r.attempts == 2


def test_connection_dropped_mid_body_gives_fetch_error_after_retries():
    broken = requests.exceptions.ChunkedEncodingError("Connection broken")
    c, _ = client([("robots.txt", FakeResponse(404))] + [("/p", broken)] * 3, min_interval=0)
    with pytest.raises(FetchError):
        c.get("http://h/p")
