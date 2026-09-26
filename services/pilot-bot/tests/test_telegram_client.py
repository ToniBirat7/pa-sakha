import json

import httpx2
import pytest

from pa_sakha_pilot.telegram import BotApiClient, TelegramError

TOKEN = "123:secret-token"


def _client(handler: httpx2.MockTransport) -> BotApiClient:
    return BotApiClient(TOKEN, httpx2.AsyncClient(transport=handler))


async def test_send_message_posts_json_with_an_inline_keyboard() -> None:
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"ok": True, "result": {}})

    await _client(httpx2.MockTransport(handle)).send_message(5, "hi", [("Yes", "consent:1:yes")])
    [request] = seen
    assert request.url.path == f"/bot{TOKEN}/sendMessage"
    body = json.loads(request.content)
    assert body["reply_markup"] == {
        "inline_keyboard": [[{"text": "Yes", "callback_data": "consent:1:yes"}]]
    }


async def test_updates_parse_messages_and_callbacks() -> None:
    result = [
        {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": 5, "type": "private"},
                "from": {"id": 5},
                "text": "hi",
            },
        },
        {"update_id": 2, "callback_query": {"id": "c", "from": {"id": 5}, "data": "consent:1:yes"}},
    ]
    transport = httpx2.MockTransport(
        lambda r: httpx2.Response(200, json={"ok": True, "result": result})
    )
    updates = await _client(transport).get_updates(None, 0)
    assert updates[0].message is not None and updates[0].message.text == "hi"
    assert (
        updates[1].callback_query is not None and updates[1].callback_query.data == "consent:1:yes"
    )


async def test_errors_never_carry_the_bot_token() -> None:
    def fail(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("boom", request=request)

    with pytest.raises(TelegramError) as caught:
        await _client(httpx2.MockTransport(fail)).send_message(5, "hi")
    assert TOKEN not in str(caught.value) and caught.value.__cause__ is None

    refused = httpx2.MockTransport(
        lambda r: httpx2.Response(401, json={"ok": False, "description": "Unauthorized"})
    )
    with pytest.raises(TelegramError, match="Unauthorized"):
        await _client(refused).send_message(5, "hi")
