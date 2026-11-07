"""The beta's terms and policies as pages anyone may read (ADR 0039, replan lane 2.2)."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import HTMLResponse

from pa_sakha_api import legal_page

router = APIRouter(prefix=legal_page.PREFIX, tags=["legal"])


@router.get("/{name}", response_class=HTMLResponse)
def legal(name: str) -> HTMLResponse:
    page = legal_page.render(name)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such page")
    headers = {
        "Content-Security-Policy": legal_page.CSP,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }
    return HTMLResponse(page, headers=headers)
