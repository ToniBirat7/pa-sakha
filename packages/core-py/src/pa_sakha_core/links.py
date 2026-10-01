"""Fetching a link the user gave (ADR 0025, #118): one page, once, for a sealed snapshot.

The server makes the request, so the address is where an attack comes in: a link, or a
redirect behind an innocent one, that points at this machine, the private network or a cloud
metadata service. The rules, each checked on every hop:

- http or https on its usual port, no credentials in the address;
- every address the name resolves to is on the public internet, and the connection goes to
  the address that was checked, not to the name again (a name can change its answer);
- redirects are followed by hand, a few at most, with the same checks;
- no proxy from the environment, no cookies, nothing of the user's in the request;
- only pages (HTML or plain text) up to a size, never a part of one, inside a deadline;
- the charset is decided as a browser decides it, so the page cannot be read one way here and
  another way by its visitors.

One request per link the user asks for is not scraping (ADR 0012): nothing is crawled.
"""

import asyncio
import ipaddress
import re
import socket
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

import httpx2
import webencodings

MAX_BYTES = 2 * 1024 * 1024  # a page larger than this is refused, never read in part
MAX_REDIRECTS = 5
TIMEOUT_S = 10.0  # each of connecting and reading
DEADLINE_S = 20.0  # the whole fetch, redirects included
MAX_URL = 2_000
PORTS = {"http": 80, "https": 443}
HTML = "text/html"
PAGE_TYPES = (HTML, "application/xhtml+xml", "text/plain")
AGENT = "pa-sakha-link-capture/1"
REDIRECTS = (301, 302, 303, 307, 308)
_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w-]+)", re.IGNORECASE)
_NOT_IN_A_URL = re.compile(r"[\x00-\x20\x7f\\]")
# IPv6 ranges that carry an IPv4 address inside them, or stand for this machine: a private
# address can hide in any of them, and no public site lives there.
_CARRIERS = tuple(
    ipaddress.ip_network(n)
    for n in (
        "::/96",  # IPv4-compatible, and the unspecified and loopback addresses
        "::ffff:0:0:0/96",  # IPv4-translated
        "64:ff9b::/96",  # NAT64
        "64:ff9b:1::/48",  # NAT64, local use
        "2002::/16",  # 6to4
        "2001::/32",  # Teredo
    )
)

Resolver = Callable[[str], Awaitable[list[str]]]


class LinkError(ValueError):
    """The link cannot be kept; the message is for the person."""


@dataclass(frozen=True)
class Fetched:
    url: str  # where the page was in the end, after redirects
    mime: str  # text/html or text/plain
    data: bytes  # the whole page, as UTF-8


def public(address: str) -> bool:
    """Whether an address is on the public internet: not this machine, a private or shared
    network, link-local (cloud metadata lives there), multicast, any reserved range, or an
    IPv6 form that carries an IPv4 address inside it."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return public(str(ip.ipv4_mapped))
        if ip.is_site_local or any(ip in carrier for carrier in _CARRIERS):
            return False
    return ip.is_global and not ip.is_multicast


@dataclass(frozen=True)
class Target:
    scheme: str
    host: str  # as ASCII: the name to resolve, and to send as Host and in TLS
    path: str
    query: str


def parse(url: str) -> Target:
    """The parts of a link the fetch may use, or LinkError: http or https on its usual port,
    a host name that can be written in ASCII, no credentials, no characters a URL cannot
    hold."""
    if len(url) > MAX_URL:
        raise LinkError("that link is too long")
    if _NOT_IN_A_URL.search(url):
        raise LinkError("not a web address")
    try:
        parts: SplitResult = urlsplit(url)
        port = parts.port
    except ValueError:
        raise LinkError("not a web address") from None
    if parts.scheme not in PORTS:
        raise LinkError("only http and https links")
    if not parts.hostname or parts.username is not None or parts.password is not None:
        raise LinkError("not a web address")
    if port not in (None, PORTS[parts.scheme]):
        raise LinkError("only the usual web ports")
    host = parts.hostname.rstrip(".")
    if ":" not in host:  # a name, possibly in another script: its ASCII form, or none
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            raise LinkError("not a web address") from None
    if not host:
        raise LinkError("not a web address")
    return Target(parts.scheme, host, parts.path or "/", parts.query)


async def resolve(host: str) -> list[str]:
    """Every address the name has, IPv4 first. Odd spellings of an address (a bare number,
    hex) come back as the address they mean, so the check that follows sees it."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError, UnicodeError:
        raise LinkError("that address was not found") from None
    return sorted({str(info[4][0]) for info in found}, key=lambda a: (":" in a, a))


def _decoded(raw: bytes, declared: str | None) -> str:
    """The page as text, by the rules browsers follow: a byte order mark, else the charset
    the server declared, else the one the page declares, else UTF-8. A label browsers do not
    know (UTF-7, which turns a comment into markup) is not a charset."""
    named = _META_CHARSET.search(raw[:4096])
    for label in (declared, named.group(1).decode("ascii", "replace") if named else None):
        encoding = webencodings.lookup(label) if label else None
        if encoding is not None:
            return webencodings.decode(raw, encoding, errors="replace")[0]
    return webencodings.decode(raw, webencodings.UTF8, errors="replace")[0]


async def _page(http: httpx2.AsyncClient, target: Target, address: str) -> Fetched | str:
    """One request to one checked address: the page, or where it redirects to."""
    pinned = f"[{address}]" if ":" in address else address
    url = urlunsplit((target.scheme, pinned, target.path, target.query, ""))
    named = f"[{target.host}]" if ":" in target.host else target.host
    headers = {"Host": named, "User-Agent": AGENT, "Accept": "text/html, text/plain;q=0.8"}
    async with http.stream(
        "GET", url, headers=headers, extensions={"sni_hostname": target.host}
    ) as response:
        if response.status_code in REDIRECTS and "location" in response.headers:
            return str(response.headers["location"])
        if response.status_code != 200:
            raise LinkError(f"the page answered {response.status_code}")
        mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if mime not in PAGE_TYPES:
            raise LinkError("only web pages for now")
        raw = bytearray()
        async for chunk in response.aiter_bytes():
            raw += chunk
            if len(raw) > MAX_BYTES:
                # Never a part of a page: the styles that hide text may come after the cut.
                raise LinkError("that page is too large")
        text = _decoded(bytes(raw), response.charset_encoding)
    return Fetched("", "text/plain" if mime == "text/plain" else HTML, text.encode())


async def _fetch(url: str, resolver: Resolver, http: httpx2.AsyncClient) -> Fetched:
    url = url.strip()
    for _ in range(MAX_REDIRECTS + 1):
        target = parse(url)
        addresses = await resolver(target.host)
        if not addresses or not all(public(a) for a in addresses):
            raise LinkError("that address is not on the public internet")
        got: Fetched | str | None = None
        for address in addresses:  # the next address only when this one cannot be reached
            try:
                got = await _page(http, target, address)
                break
            except httpx2.ConnectError, httpx2.ConnectTimeout:
                continue
            except httpx2.HTTPError, httpx2.InvalidURL, UnicodeError:
                raise LinkError("the page could not be fetched") from None
        if got is None:
            raise LinkError("the page could not be fetched")
        if isinstance(got, Fetched):
            return Fetched(url, got.mime, got.data)
        try:
            url = urljoin(url, got).strip()
        except ValueError:
            raise LinkError("not a web address") from None
    raise LinkError("too many redirects")


async def fetch(
    url: str,
    *,
    resolver: Resolver = resolve,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> Fetched:
    """The page behind `url`, or LinkError with a reason for the person. `resolver` and
    `transport` are for tests."""
    try:
        async with (
            asyncio.timeout(DEADLINE_S),
            httpx2.AsyncClient(
                timeout=TIMEOUT_S, follow_redirects=False, trust_env=False, transport=transport
            ) as http,
        ):
            return await _fetch(url, resolver, http)
    except TimeoutError:
        raise LinkError("the page took too long") from None


class Throttle:
    """At most `limit` tries per key in `window_s` seconds, counted in this process: a link
    that fails costs a fetch too, so tries are counted, not what was kept."""

    def __init__(
        self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit, self._window, self._clock = limit, window_s, clock
        self._tries: dict[object, deque[float]] = {}

    def allow(self, key: object) -> bool:
        now = self._clock()
        for idle in [k for k, tries in self._tries.items() if now - tries[-1] > self._window]:
            del self._tries[idle]
        tries = self._tries.setdefault(key, deque())
        while tries and now - tries[0] > self._window:
            tries.popleft()
        if len(tries) >= self._limit:
            return False
        tries.append(now)
        return True


LinkFetcher = Callable[[str], Awaitable[Fetched]]  # `fetch`, or a stand-in for tests
