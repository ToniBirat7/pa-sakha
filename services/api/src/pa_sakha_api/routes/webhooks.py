"""Webhooks. WorkOS (#65): a user deleted in the WorkOS dashboard loses their pa-sakha data.
Google Calendar (#33): a push notification queues a sync; nothing in it is content.

The body is trusted only after its signature checks out: `WorkOS-Signature: t=<ms>, v1=<hex>`,
an HMAC-SHA256 of `<t>.<body>` under the endpoint secret, at most three minutes old (WorkOS
webhooks guide). Every verified event gets a 200, so WorkOS stops retrying it.
"""

import asyncio
import hashlib
import hmac
import json
import time
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel

from pa_sakha_api import workflows
from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.deps import BlobsDep, KeyringDep, MaybeGoogleDep, SessionsDep, SettingsDep
from pa_sakha_core.connectors import calendar
from pa_sakha_core.connectors.calendar import channel_owner
from pa_sakha_core.db import erasures
from pa_sakha_core.db.accounts import find_identity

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
    blobs: BlobsDep,
    google: MaybeGoogleDep,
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
            await calendar.let_go(sessions, keyring, google, user_id)
            await erasures.erase(sessions, keyring, blobs, user_id)
            await workflows.forget_owner(user_id)
            await asyncio.to_thread(blobs.delete_user, user_id)
    return Received(received=True)


@router.post("/v1/webhooks/google-calendar")
async def google_calendar_webhook(
    sessions: SessionsDep,
    keyring: KeyringDep,
    channel_id: Annotated[str, Header(alias="X-Goog-Channel-ID")] = "",
    channel_token: Annotated[str, Header(alias="X-Goog-Channel-Token")] = "",
    resource_state: Annotated[str, Header(alias="X-Goog-Resource-State")] = "",
) -> Received:
    """Google says something changed; the channel's token (sealed with the user's key) proves
    the message is for a channel we opened. Unknown or forged channels get the same 200, so
    the endpoint says nothing about who is connected."""
    if resource_state == "sync" or not channel_id:
        return Received(received=True)  # the channel just opened
    user_id = await channel_owner(sessions, keyring, channel_id, channel_token)
    if user_id is not None:
        minute = int(time.time() // 60)  # a burst of notifications becomes one sync
        await workflows.enqueue_calendar_sync(user_id, f"push-{minute}")
    return Received(received=True)
