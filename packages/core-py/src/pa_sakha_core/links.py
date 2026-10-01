"""Fetching a link the user gave (ADR 0025, #118): one page, once, for a sealed snapshot.

The server makes the request, so the address is where an attack comes in: a link, or a
redirect behind an innocent one, that points at this machine, the private network or a cloud
metadata service. The rules, each checked on every hop:

- http or https on its usual port, no credentials in the address;
- every address the name resolves to is on the public internet, and the connection goes to
  the address that was checked, not to the name again (a name can change its answer);
- redirects are followed by hand, a few at most, with the same checks;
- no proxy from the environment, no cookies, nothing of the user's in the request;
- only pages (HTML or plain text), cut at a size, inside a deadline.

One request per link the user asks for is not scraping (ADR 0012): nothing is crawled.
"""

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

import httpx2

from pa_sakha_core import webpage

MAX_BYTES = 2 * 1024 * 1024  # of the page that is read; the rest is left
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

Resolver = Callable[[str], Awaitable[list[str]]]


class LinkError(ValueError):
    """The link cannot be kept; the message is for the person."""


@dataclass(frozen=True)
class Fetched:
    url: str  # where the page was in the end, after redirects
    mime: str  # text/html or text/plain
    data: bytes  # the page as UTF-8, cut at MAX_BYTES
    title: str  # empty when the page gives none


def public(address: str) -> bool:
    """Whether an address is on the public internet: not this machine, a private or shared
    network, link-local (cloud metadata lives there) or any reserved range."""
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global


def parse(url: str) -> SplitResult:
    if len(url) > MAX_URL:
        raise LinkError("that link is too long")
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        raise LinkError("not a web address") from None
    if parts.scheme not in PORTS:
        raise LinkError("only http and https links")
    if not parts.hostname or parts.username is not None or parts.password is not None:
        raise LinkError("not a web address")
    if port not in (None, PORTS[parts.scheme]):
        raise LinkError("only the usual web ports")
    return parts


async def resolve(host: str) -> list[str]:
    """Every address the name has. Odd spellings of an address (a bare number, hex) come
    back as the address they mean, so the check that follows sees it."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        raise LinkError("that address was not found") from None
    return sorted({str(info[4][0]) for info in found})


def _decoded(raw: bytes, declared: str | None) -> str:
    """The page as text: the charset the server declared, else the one the page declares,
    else UTF-8; never an error."""
    named = _META_CHARSET.search(raw[:4096])
    for encoding in (declared, named.group(1).decode("ascii") if named else None, "utf-8"):
        if encoding:
            try:
                return raw.decode(encoding, errors="replace")
            except LookupError:
                continue
    return raw.decode("utf-8", errors="replace")


async def _fetch(url: str, resolver: Resolver, http: httpx2.AsyncClient) -> Fetched:
    for _ in range(MAX_REDIRECTS + 1):
        parts = parse(url)
        host = parts.hostname or ""
        addresses = await resolver(host)
        if not addresses or not all(public(a) for a in addresses):
            raise LinkError("that address is not on the public internet")
        address = addresses[0]
        pinned = f"[{address}]" if ":" in address else address
        target = urlunsplit((parts.scheme, pinned, parts.path or "/", parts.query, ""))
        headers = {"Host": host, "User-Agent": AGENT, "Accept": "text/html, text/plain;q=0.8"}
        try:
            async with http.stream(
                "GET", target, headers=headers, extensions={"sni_hostname": host}
            ) as response:
                if response.status_code in REDIRECTS and "location" in response.headers:
                    url = urljoin(url, response.headers["location"])
                    continue
                if response.status_code != 200:
                    raise LinkError(f"the page answered {response.status_code}")
                mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if mime not in PAGE_TYPES:
                    raise LinkError("only web pages for now")
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw += chunk
                    if len(raw) >= MAX_BYTES:
                        break
                text = _decoded(bytes(raw[:MAX_BYTES]), response.charset_encoding)
        except httpx2.HTTPError:
            raise LinkError("the page could not be fetched") from None
        if mime == "text/plain":
            return Fetched(url, mime, text.encode(), "")
        return Fetched(url, HTML, text.encode(), webpage.read(text)[0])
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


LinkFetcher = Callable[[str], Awaitable[Fetched]]  # `fetch`, or a stand-in for tests
