"""Fetching a link is a request the server makes for someone: where it may go is checked on
every hop (ADR 0025). No test here touches the network: names resolve through a table and
the transport is a function. The cases marked "review" are what an independent review got
past the first version."""

import httpx2
import pytest

from pa_sakha_core import links
from pa_sakha_core.links import Fetched, LinkError, Throttle, fetch, parse, public, resolve

NAMES = {
    "example.com": ["93.184.216.34"],
    "news.example": ["2606:2800:220:1:248:1893:25c8:1946"],
    "two.example": ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"],
    "intranet.example": ["10.0.0.5"],
    "both.example": ["93.184.216.34", "192.168.1.10"],
    "nowhere.example": [],
    "xn--bcher-kva.example": ["93.184.216.34"],
}
PAGE = b"<html><head><title>Dal bhat</title></head><body><p>Soak the lentils.</p></body></html>"
Handler = httpx2.MockTransport


async def table(host: str) -> list[str]:
    return NAMES.get(host, [host])  # an address is written as itself


def serving(content_type: str, content: bytes = PAGE, status: int = 200) -> Handler:
    headers = {"content-type": content_type}
    return Handler(lambda _: httpx2.Response(status, headers=headers, content=content))


async def get(url: str, transport: Handler) -> Fetched:
    return await fetch(url, resolver=table, transport=transport)


def never(request: httpx2.Request) -> httpx2.Response:
    raise AssertionError(f"requested {request.url}")


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        ("93.184.216.34", True),
        ("2606:2800:220:1:248:1893:25c8:1946", True),
        ("::ffff:93.184.216.34", True),
        ("127.0.0.1", False),
        ("10.0.0.5", False),
        ("172.16.0.1", False),
        ("192.168.1.10", False),
        ("100.64.0.1", False),  # carrier-grade NAT
        ("169.254.169.254", False),  # link-local: cloud metadata
        ("0.0.0.0", False),
        ("224.0.0.1", False),  # multicast
        ("::1", False),
        ("fd00::1", False),
        ("fe80::1", False),
        ("fec0::1", False),  # site-local
        ("ff0e::1", False),  # multicast
        ("::ffff:10.0.0.5", False),  # a private address written as IPv6
        # review: IPv6 forms that carry an IPv4 address were taken for public.
        ("64:ff9b::a00:5", False),  # NAT64 of 10.0.0.5
        ("64:ff9b::a9fe:a9fe", False),  # NAT64 of 169.254.169.254
        ("64:ff9b:1::a00:5", False),
        ("::a00:5", False),  # IPv4-compatible
        ("::ffff:0:a00:5", False),  # IPv4-translated
        ("2002:a00:5::1", False),  # 6to4 of 10.0.0.5
        ("2001:0:a00:5::1", False),  # Teredo
        ("not an address", False),
    ],
)
def test_only_addresses_on_the_public_internet_are_allowed(address: str, allowed: bool) -> None:
    assert public(address) is allowed


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:secret@example.com/",
        "https://example.com:8443/",
        "http://example.com:22/",
        "https:///nothing",
        "example.com/page",
        "https://example.com:port/",
        "https://example.com/" + "a" * 2_000,
        "http://example.com/a\x01b",  # review: a control character reached the client
        "http://example.com/a b",
        "http://example.com\\@evil.example/",
        "http://a..b/",  # review: an empty label raised instead of refusing
        "http://" + "a" * 64 + ".example/",
        "http://./",
    ],
)
def test_addresses_that_are_not_plain_web_links_are_refused(url: str) -> None:
    with pytest.raises(LinkError):
        parse(url)


def test_a_name_in_another_script_is_fetched_by_its_ascii_form() -> None:
    """review: such a link raised while the Host header was built."""
    target = parse("https://Bücher.example/katalog?q=1#top")
    assert (target.scheme, target.host, target.path, target.query) == (
        "https", "xn--bcher-kva.example", "/katalog", "q=1",
    )  # fmt: skip
    assert parse("https://example.com.").host == "example.com"  # the trailing dot is not sent
    assert parse("HTTPS://EXAMPLE.com").path == "/"


async def test_the_default_resolver_refuses_what_it_cannot_look_up() -> None:
    assert await resolve("127.0.0.1") == ["127.0.0.1"]
    assert await resolve("2130706433") == ["127.0.0.1"]  # an address written as one number
    with pytest.raises(LinkError, match="not found"):
        await resolve("a" * 64 + ".invalid")


async def test_the_page_is_fetched_from_the_address_that_was_checked() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        headers = {"content-type": "text/html; charset=utf-8"}
        return httpx2.Response(200, headers=headers, content=PAGE)

    got = await get("  https://example.com/recipes?id=7#top ", Handler(handler))
    assert got == Fetched("https://example.com/recipes?id=7#top", "text/html", PAGE)
    (request,) = seen
    # The connection goes to the checked address; the name travels in Host and in TLS.
    assert str(request.url) == "https://93.184.216.34/recipes?id=7"
    assert request.headers["host"] == "example.com"
    assert request.extensions["sni_hostname"] == "example.com"
    assert "cookie" not in request.headers and "authorization" not in request.headers
    await get("http://news.example/", Handler(handler))
    assert str(seen[-1].url) == "http://[2606:2800:220:1:248:1893:25c8:1946]/"
    await get("https://bücher.example/", Handler(handler))
    assert seen[-1].headers["host"] == "xn--bcher-kva.example"
    await get("http://[2606:2800:220:1:248:1893:25c8:1946]/", Handler(handler))
    assert seen[-1].headers["host"] == "[2606:2800:220:1:248:1893:25c8:1946]"  # review


async def test_the_next_address_is_tried_when_one_cannot_be_reached() -> None:
    """review: only the first address of a name was ever tried."""
    tried: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        tried.append(request.url.host)
        if request.url.host == "93.184.216.34":
            raise httpx2.ConnectError("unreachable", request=request)
        return httpx2.Response(200, headers={"content-type": "text/html"}, content=PAGE)

    assert (await get("https://two.example/", Handler(handler))).data == PAGE
    assert tried == ["93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"]


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/admin",
        "http://[64:ff9b::a9fe:a9fe]/latest/meta-data/",
        "http://[::ffff:10.0.0.5]/",
        "https://intranet.example/",
        "https://both.example/",  # one private address among its answers is enough
        "https://nowhere.example/",
    ],
)
async def test_a_link_to_a_private_address_is_never_requested(url: str) -> None:
    with pytest.raises(LinkError, match="public internet"):
        await get(url, Handler(never))


async def test_a_redirect_is_checked_like_the_link_itself() -> None:
    hops: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        hops.append(f"{request.headers['host']}{request.url.path}")
        if request.url.path == "/start":
            return httpx2.Response(302, headers={"location": "/moved"})
        if request.url.path == "/moved":
            return httpx2.Response(301, headers={"location": "https://intranet.example/admin"})
        raise AssertionError("the private address was requested")

    with pytest.raises(LinkError, match="public internet"):
        await get("https://example.com/start", Handler(handler))
    assert hops == ["example.com/start", "example.com/moved"]

    for location, why in (
        ("file:///etc/passwd", "http and https"),
        ("http://[64:ff9b::a9fe:a9fe]/latest/meta-data/", "public internet"),  # review
        ("https://example.com/a\x01b", "not a web address|could not be fetched"),
        ("https://bad host/", "not a web address"),
    ):
        redirecting = Handler(lambda _, to=location: httpx2.Response(302, headers={"location": to}))
        with pytest.raises(LinkError, match=why):
            await get("https://example.com/", redirecting)

    def forever(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"location": request.url.path + "x"})

    with pytest.raises(LinkError, match="too many redirects"):
        await get("https://example.com/", Handler(forever))


async def test_only_whole_pages_are_taken(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(LinkError, match="only web pages"):
        await get("https://example.com/a.pdf", serving("application/pdf"))
    with pytest.raises(LinkError, match="only web pages"):
        await get("https://example.com/a.png", serving("image/png"))
    with pytest.raises(LinkError, match="answered 404"):
        await get("https://example.com/gone", serving("text/html", status=404))
    plain = await get("https://example.com/notes.txt", serving("text/plain", b"just words"))
    assert (plain.mime, plain.data) == ("text/plain", b"just words")
    # review: a page cut at the limit lost the styles after the cut, and with them what they
    # hid. A page over the limit is refused, never read in part.
    monkeypatch.setattr(links, "MAX_BYTES", len(PAGE))
    assert (await get("https://example.com/fits", serving("text/html"))).data == PAGE
    monkeypatch.setattr(links, "MAX_BYTES", len(PAGE) - 1)
    with pytest.raises(LinkError, match="too large"):
        await get("https://example.com/long", serving("text/html"))


async def test_the_page_is_decoded_as_a_browser_decodes_it() -> None:
    async def text(content_type: str, content: bytes) -> str:
        got = await get("https://example.com/", serving(content_type, content))
        return got.data.decode()

    latin = "<title>Café</title><p>déjà vu</p>".encode("latin-1")
    assert "déjà vu" in await text("text/html; charset=iso-8859-1", latin)
    meta = '<meta charset="windows-1252"><title>Café</title>'.encode("cp1252")
    assert "Café" in await text("text/html", meta)
    assert "दाल भात" in await text("text/html", "<title>दाल भात</title>".encode())
    assert "ok" in await text("text/html; charset=no-such", b"<p>ok \xff</p>")
    # review: these labels raised, or (UTF-7) turned a comment into markup.
    for label in ("undefined", "idna", "utf-7", "rot13", "hex"):
        hidden = b"<!-- +AC0ALQA+ planted <!-- --><p>shown</p>"
        assert "+AC0ALQA+" in await text(f"text/html; charset={label}", hidden), label
        named = f"<meta charset={label}>".encode() + hidden
        assert "+AC0ALQA+" in await text("text/html", named), label
    bom = "﻿<p>नमस्ते</p>".encode("utf-16-le")
    assert "नमस्ते" in await text("text/html; charset=iso-8859-1", bom)  # the mark wins


async def test_a_server_that_fails_is_a_plain_refusal() -> None:
    def refused(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    def broken(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadError("reset", request=request)

    for handler in (refused, broken):
        with pytest.raises(LinkError, match="could not be fetched"):
            await get("https://example.com/", Handler(handler))


def test_tries_are_counted_per_person_within_a_window() -> None:
    now = [0.0]
    tries = Throttle(2, 60, clock=lambda: now[0])
    assert [tries.allow("a") for _ in range(3)] == [True, True, False]
    assert tries.allow("b")  # someone else is not held back
    now[0] = 61
    assert tries.allow("a")  # the window has passed
