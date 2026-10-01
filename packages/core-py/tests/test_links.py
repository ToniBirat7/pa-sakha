"""Fetching a link is a request the server makes for someone: where it may go is checked on
every hop (ADR 0025). No test here touches the network: names resolve through a table and
the transport is a function."""

import httpx2
import pytest

from pa_sakha_core import links
from pa_sakha_core.links import Fetched, LinkError, fetch, parse, public

NAMES = {
    "example.com": ["93.184.216.34"],
    "news.example": ["2606:2800:220:1:248:1893:25c8:1946"],
    "intranet.example": ["10.0.0.5"],
    "both.example": ["93.184.216.34", "192.168.1.10"],
    "nowhere.example": [],
}
PAGE = b"<html><head><title>Dal bhat</title></head><body><p>Soak the lentils.</p></body></html>"


async def table(host: str) -> list[str]:
    if host not in NAMES:
        return [host]  # an address written as itself
    return NAMES[host]


def serving(handler: httpx2.MockTransport | None = None, **kwargs: object) -> httpx2.MockTransport:
    return handler or httpx2.MockTransport(
        lambda request: httpx2.Response(200, headers={"content-type": "text/html"}, **kwargs)  # type: ignore[arg-type]
    )


async def get(url: str, transport: httpx2.MockTransport) -> Fetched:
    return await fetch(url, resolver=table, transport=transport)


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        ("93.184.216.34", True),
        ("2606:2800:220:1:248:1893:25c8:1946", True),
        ("127.0.0.1", False),
        ("10.0.0.5", False),
        ("172.16.0.1", False),
        ("192.168.1.10", False),
        ("100.64.0.1", False),  # carrier-grade NAT
        ("169.254.169.254", False),  # link-local: cloud metadata
        ("0.0.0.0", False),
        ("::1", False),
        ("fd00::1", False),
        ("fe80::1", False),
        ("::ffff:10.0.0.5", False),  # a private address written as IPv6
        ("::ffff:93.184.216.34", True),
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
    ],
)
def test_addresses_that_are_not_plain_web_links_are_refused(url: str) -> None:
    with pytest.raises(LinkError):
        parse(url)


async def test_the_page_is_fetched_from_the_address_that_was_checked() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            200, headers={"content-type": "text/html; charset=utf-8"}, content=PAGE
        )

    got = await get("https://example.com/recipes?id=7#top", httpx2.MockTransport(handler))
    assert (got.url, got.mime, got.title) == (
        "https://example.com/recipes?id=7#top",
        "text/html",
        "Dal bhat",
    )
    assert got.data == PAGE
    (request,) = seen
    # The connection goes to the checked address; the name travels in Host and in TLS.
    assert str(request.url) == "https://93.184.216.34/recipes?id=7"
    assert request.headers["host"] == "example.com"
    assert request.extensions["sni_hostname"] == "example.com"
    assert "cookie" not in request.headers and "authorization" not in request.headers
    await get("http://news.example/", httpx2.MockTransport(handler))
    assert str(seen[-1].url) == "http://[2606:2800:220:1:248:1893:25c8:1946]/"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost.example.test/" if False else "http://[::1]/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/admin",
        "https://intranet.example/",
        "https://both.example/",  # one private address among its answers is enough
        "https://nowhere.example/",
    ],
)
async def test_a_link_to_a_private_address_is_never_requested(url: str) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError(f"requested {request.url}")

    with pytest.raises(LinkError, match="public internet"):
        await get(url, httpx2.MockTransport(handler))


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
        await get("https://example.com/start", httpx2.MockTransport(handler))
    assert hops == ["example.com/start", "example.com/moved"]

    def to_a_file(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"location": "file:///etc/passwd"})

    with pytest.raises(LinkError, match="http and https"):
        await get("https://example.com/", httpx2.MockTransport(to_a_file))

    def forever(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"location": request.url.path + "x"})

    with pytest.raises(LinkError, match="too many redirects"):
        await get("https://example.com/", httpx2.MockTransport(forever))


async def test_only_pages_are_taken_and_a_long_one_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    def typed(content_type: str, status: int = 200, content: bytes = PAGE) -> httpx2.MockTransport:
        headers = {"content-type": content_type}
        return httpx2.MockTransport(
            lambda _: httpx2.Response(status, headers=headers, content=content)
        )

    with pytest.raises(LinkError, match="only web pages"):
        await get("https://example.com/a.pdf", typed("application/pdf"))
    with pytest.raises(LinkError, match="only web pages"):
        await get("https://example.com/a.png", typed("image/png"))
    with pytest.raises(LinkError, match="answered 404"):
        await get("https://example.com/gone", typed("text/html", 404))
    plain = await get("https://example.com/notes.txt", typed("text/plain", content=b"just words"))
    assert (plain.mime, plain.data, plain.title) == ("text/plain", b"just words", "")
    monkeypatch.setattr(links, "MAX_BYTES", 40)
    cut = await get("https://example.com/long", typed("text/html", content=PAGE))
    assert cut.data == PAGE[:40]


async def test_the_page_is_kept_as_utf8_whatever_it_came_as() -> None:
    def encoded(content_type: str, content: bytes) -> httpx2.MockTransport:
        headers = {"content-type": content_type}
        return httpx2.MockTransport(
            lambda _: httpx2.Response(200, headers=headers, content=content)
        )

    latin = "<title>Café</title><p>déjà vu</p>".encode("latin-1")
    got = await get("https://example.com/", encoded("text/html; charset=iso-8859-1", latin))
    assert got.title == "Café" and "déjà vu".encode() in got.data
    meta = '<meta charset="windows-1252"><title>Café</title>'.encode("cp1252")
    assert (await get("https://example.com/", encoded("text/html", meta))).title == "Café"
    nepali = "<title>दाल भात</title>".encode()
    assert (await get("https://example.com/", encoded("text/html", nepali))).title == "दाल भात"
    odd = await get(
        "https://example.com/", encoded("text/html; charset=no-such", b"<p>ok \xff</p>")
    )
    assert b"ok" in odd.data


async def test_a_server_that_fails_is_a_plain_refusal() -> None:
    def broken(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    with pytest.raises(LinkError, match="could not be fetched"):
        await get("https://example.com/", httpx2.MockTransport(broken))
