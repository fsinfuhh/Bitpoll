import socket

import pytest

NAMES = {
    "public.example": "93.184.216.34",
    "new-calendar.example": "93.184.216.34",
    "evil.example": "127.0.0.1",
}


@pytest.fixture
def fake_dns(monkeypatch):
    """Resolve the test names without real DNS; IP literals and localhost go to the real function."""
    real = socket.getaddrinfo

    def fake(host, port, *args, **kwargs):
        if host in NAMES:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (NAMES[host], port))]
        return real(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake)
