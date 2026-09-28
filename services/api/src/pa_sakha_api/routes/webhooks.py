"""WorkOS webhooks (#65): a user deleted in the WorkOS dashboard loses their pa-sakha data.

The body is trusted only after its signature checks out: `WorkOS-Signature: t=<ms>, v1=<hex>`,
an HMAC-SHA256 of `<t>.<body>` under the endpoint secret, at most three minutes old (WorkOS
webhooks guide). Every verified event gets a 200, so WorkOS stops retrying it.
"""

import hashlib
import hmac
import json
import time
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel

from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.deps import KeyringDep, SessionsDep, SettingsDep
from pa_sakha_core.db.accounts import delete_account, find_identity

router = APIRouter(tags=["webhooks"])
TOLERANCE_SECONDS = 180


class Received(BaseModel):
    received: bool


def verified_event(body: bytes, header: str, secret: str, now: float) -> dict[str, Any] | None:
    """The event, or None if the signature is wrong, stale or malformed."""
    parts = dict(p.strip().split("=", 1) for p in header.split(",") if "=" in p)
    issued, signature = parts.get("t", ""), parts.get("v1", "")
    if not issued.isdigit() or abs(now - int(issued) / 1000) > TOLERANCE_SECONDS:
        return None
    expected = hmac.new(secret.encode(), issued.encode() + b"." + body, hashlib.sha256)
    if not hmac.compare_digest(expected.hexdigest(), signature):
        return None
    try:
        event = json.loads(body)
    except ValueError:
        return None
    return event if isinstance(event, dict) else None  # pyright: ignore[reportUnknownVariableType]


@router.post("/v1/webhooks/workos")
async def workos_webhook(
    request: Request,
    settings: SettingsDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    signature: Annotated[str, Header(alias="WorkOS-Signature")] = "",
) -> Received:
    if settings.workos_webhook_secret is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "webhooks are not configured")
    secret = settings.workos_webhook_secret.get_secret_value()
    event = verified_event(await request.body(), signature, secret, time.time())
    if event is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad signature")
    data = event.get("data")
    subject = data.get("id") if isinstance(data, dict) else None  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
    if event.get("event") == "user.deleted" and isinstance(subject, str):
        user_id = await find_identity(sessions, PROVIDER, subject)
        if user_id is not None:  # None: already deleted, here or through DELETE /v1/me
            await delete_account(sessions, keyring, user_id)
    return Received(received=True)
