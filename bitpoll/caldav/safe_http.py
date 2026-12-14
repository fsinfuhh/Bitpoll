import ipaddress
import logging
import socket
from urllib.parse import urlsplit

from caldav import DAVClient
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)

# Set to e.g. {80, 443, 5232} to also restrict ports. None = any port.
ALLOWED_PORTS = {80, 443, 5232}


class UnsafeURL(ValueError):
    """Raised when a URL points somewhere we must not connect to."""


def check_public_url(url):
    """Raise UnsafeURL unless `url` is http(s) and every address its host resolves to is a public one. Credentials in the URL are allowed here."""
    if not url:
        raise UnsafeURL("empty url")

    if not isinstance(url, str):
        raise UnsafeURL("url must be a string")

    # Reject characters that are unused in normal URLs, including control characters and backslashes
    if "\\" in url or any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise UnsafeURL("suspicious characters in URL")

    try:
        parsed = urlsplit(url)
    except ValueError:
        raise UnsafeURL("unparseable URL")

    if parsed.scheme not in ('http', 'https'):
        raise UnsafeURL("scheme not allowed")

    host = parsed.hostname
    if not host:
        raise UnsafeURL("no host in url")

    lowered = host.lower().rstrip('.')
    if lowered == 'localhost' or lowered.endswith(('.localhost', '.local', '.internal')):
        raise UnsafeURL("host not allowed")

    try:
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    except ValueError:
        raise UnsafeURL("bad port")

    if ALLOWED_PORTS is not None and port not in ALLOWED_PORTS:
        raise UnsafeURL("port not allowed")

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise UnsafeURL("cannot resolve host")

    if not infos:
        raise UnsafeURL("cannot resolve host")

    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped  # ::ffff:127.0.0.1 -> 127.0.0.1
        if not ip.is_global or ip.is_multicast:
            # log the host only(url could contain a password)
            logger.warning("Blocked non-public addresses for host %r", host)
            raise UnsafeURL("address not allowed")


def validate_public_url(value):
    """Django form validator for the URL subfield."""
    try:
        parsed = urlsplit(value)
    except ValueError:
        raise ValidationError("This host is not allowed.")
    if parsed.username is not None or parsed.password is not None:
        raise ValidationError("Do not put credentials in the URL.")
    try:
        check_public_url(value)
    except UnsafeURL:
        raise ValidationError("This host is not allowed.")


def make_dav_client(url):
    """Create a DAVClient with checked outgoing request via check_public_url."""
    # enable_rfc6764=False: no DNS-based service discovery (lookups for names that were never validated)
    client = DAVClient(url, timeout=10, enable_rfc6764=False)

    session = getattr(client, 'session', None)
    if session is None or not hasattr(session, 'send'):
        raise RuntimeError("caldav client has no usable session")

    session.trust_env = False

    original_send = session.send

    def guarded_send(request, *args, **kwargs):
        check_public_url(request.url)
        return original_send(request, *args, **kwargs)

    session.send = guarded_send
    return client
