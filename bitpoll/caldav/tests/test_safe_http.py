import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from django.core.exceptions import ValidationError

from bitpoll.caldav import safe_http
from bitpoll.caldav.safe_http import UnsafeURL, check_public_url, make_dav_client, validate_public_url

BLOCKED = [
    "http://127.0.0.1/",
    "http://localhost/",
    "http://[::1]/",
    "http://[::ffff:127.0.0.1]/",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.1/",
    "http://2130706433/",  # decimal form of 127.0.0.1
    "http://evil.example/",  # name resolves to 127.0.0.1
    "http://127.0.0.1\\@public.example/",  # parser-differential trick
    "ftp://public.example/",
]


@pytest.mark.parametrize("url", BLOCKED)
def test_blocks_internal_targets(fake_dns, url):
    with pytest.raises(UnsafeURL):
        check_public_url(url)


def test_allows_public_urls(fake_dns):
    check_public_url("https://public.example/cal/")
    check_public_url("https://user:pass@public.example/cal/")  # credentials are fine at fetch time


def test_form_validator(fake_dns):
    validate_public_url("https://public.example/cal/")
    with pytest.raises(ValidationError, match="credentials"):
        validate_public_url("https://user:pass@public.example/")
    # same message for every other reason, so the form can't be used to probe the network
    for url in ("http://127.0.0.1/", "http://evil.example/"):
        with pytest.raises(ValidationError) as exc:
            validate_public_url(url)
        assert exc.value.messages == ["This host is not allowed."]


@pytest.fixture
def redirect_server():
    """Local server: /start answers 302 -> /secret."""
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            if self.path == "/start":
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/secret")
            else:
                self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server, hits
    server.shutdown()
    server.server_close()


def test_redirect_to_internal_address_is_blocked(monkeypatch, redirect_server):
    """The important one: does the guard see every hop with the installed caldav version?"""
    server, hits = redirect_server
    start_url = f"http://127.0.0.1:{server.server_port}/start"

    # let only the entry URL through (our test server is on loopback); everything else is really checked
    real_check = safe_http.check_public_url
    monkeypatch.setattr(safe_http, "check_public_url", lambda url: None if url == start_url else real_check(url))

    with pytest.raises(Exception):  # UnsafeURL, possibly wrapped by caldav
        make_dav_client(start_url).request(start_url, "GET", "")

    assert hits == ["/start"]  # /start was requested, the redirect target never was
