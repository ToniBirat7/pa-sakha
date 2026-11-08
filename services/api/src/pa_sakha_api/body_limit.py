"""Limits request body size before it is read into memory (A10, report 29).

An oversized request is turned away at the door with 413 Content Too Large before the server
reads its stream, protecting against unbounded buffering and memory exhaustion.
"""

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pa_sakha_core.documents import MAX_BYTES as MAX_DOCUMENT_FILE_BYTES

# 10 MB file plus multipart form envelope overhead (timezone, boundary, headers).
MAX_DOCUMENT_BYTES = MAX_DOCUMENT_FILE_BYTES + 1024 * 1024  # 11 MB
# Longest JSON payload is chat with 50,000 characters of forwarded text (~150-200 KB in UTF-8).
MAX_JSON_BYTES = 1024 * 1024  # 1 MB


# The routes whose body is a file (a document or a recording).
UPLOADS = frozenset({"/v1/documents", "/v1/voice", "/v1/voice/words"})


class BodyTooLargeError(HTTPException):
    """Raised when streaming chunks exceed the allowed limit."""

    def __init__(self) -> None:
        super().__init__(status_code=413, detail="request body too large")


class LimitRequestBodySize:
    """Answers 413 at the door when a request body exceeds its size limit.

    Checks Content-Length first so oversized requests are refused before `receive` is called.
    Also bounds streaming chunks when Content-Length is missing or dishonest.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_bytes: int = MAX_JSON_BYTES,
        documents_max_bytes: int = MAX_DOCUMENT_BYTES,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.documents_max_bytes = documents_max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        # A recording is checked again by its route (2 MB). Only the routes that take a file
        # get the larger limit: the voice routes that take JSON parse it in memory.
        limit = self.documents_max_bytes if path in UPLOADS else self.max_bytes

        headers = Headers(raw=scope.get("headers", []))
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > limit:
                    response = JSONResponse(
                        {"detail": "request body too large"},
                        status_code=413,
                    )
                    await response(scope, receive, send)
                    return
            except ValueError:
                pass

        received_bytes = 0

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message.get("type") == "http.request":
                chunk = message.get("body", b"")
                received_bytes += len(chunk)
                if received_bytes > limit:
                    raise BodyTooLargeError
            return message

        try:
            await self.app(scope, limited_receive, send)
        except BodyTooLargeError:
            response = JSONResponse(
                {"detail": "request body too large"},
                status_code=413,
            )
            await response(scope, receive, send)
