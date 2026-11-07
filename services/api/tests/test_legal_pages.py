"""The beta's terms and policies served as pages (ADR 0039, replan lane 2.2)."""

import httpx2
from api_harness import Api


async def test_the_policy_is_served_without_its_drafting_notes(api: Api) -> None:
    page = await api.client.get("/v1/legal/privacy")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "script-src" not in page.headers["content-security-policy"]
    assert "default-src 'none'" in page.headers["content-security-policy"]
    html = page.text
    assert "<h1>Privacy Policy" in html
    assert "Drafting notes" not in html and "remove before publishing" not in html
    assert "pending review" not in html and "#21" not in html  # the note to reviewers
    assert "closed beta" in html
    assert '<div class="table"><table>' in html
    assert 'href="/v1/legal/terms"' in html  # the pages link to each other
    assert "../research/" not in html and "../adr/" not in html  # reports keep words only
    assert 'rel="noreferrer"' in html  # outside links carry no referrer


async def test_every_page_renders_and_others_are_not_found(api: Api) -> None:
    for name in ("privacy", "terms", "ai", "crisis"):
        page = await api.client.get(f"/v1/legal/{name}")
        assert page.status_code == 200, name
        assert "<h1>" in page.text
    terms = (await api.client.get("/v1/legal/terms")).text
    assert 'href="/v1/legal/privacy"' in terms and 'href="/v1/legal/crisis"' in terms
    missing: httpx2.Response = await api.client.get("/v1/legal/secrets")
    assert missing.status_code == 404
    traversal = await api.client.get("/v1/legal/..%2F..%2F.env")
    assert traversal.status_code == 404


def test_raw_html_in_a_document_is_shown_as_text() -> None:
    from markdown_it import MarkdownIt

    from pa_sakha_api.legal_page import rewrite_links

    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse("<script>x()</script> [a report](../research/1.md) [Groq](https://groq.com)")
    rewrite_links(tokens)
    out = md.renderer.render(tokens, md.options, {})
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "a report" in out and "research" not in out
    assert '<a href="https://groq.com" rel="noreferrer">Groq</a>' in out
