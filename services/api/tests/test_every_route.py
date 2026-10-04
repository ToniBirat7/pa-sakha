"""Every route, read from the app itself, so one added without its sign-in check fails here
(report 29, T7 and T8)."""

import re
from uuid import uuid4

from api_harness import Api

# Reached before anyone has signed in, each for its own reason.
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/ready"),
    ("GET", "/v1/auth/web/login"),
    ("GET", "/v1/auth/web/callback"),
    ("POST", "/v1/auth/native/authorize"),
    ("POST", "/v1/auth/native/token"),
    ("POST", "/v1/auth/native/refresh"),
    ("POST", "/v1/auth/logout"),  # signing out with no session is not an error
    ("POST", "/v1/webhooks/workos"),  # signed by WorkOS, checked in the route
    ("POST", "/v1/webhooks/google-calendar"),  # carries a channel token, checked in the route
    ("GET", "/v1/connectors/google/callback"),  # Google sends the browser back here
}
STRANGER = {"authorization": "Bearer not-a-token"}


def _routes(api: Api) -> list[tuple[str, str]]:
    assert api.app is not None
    paths = api.app.openapi()["paths"]
    return sorted(
        (method.upper(), path)
        for path, methods in paths.items()
        for method in methods
        if method in ("get", "post", "put", "patch", "delete")
    )


def _address(path: str) -> str:
    return re.sub(r"\{[^}]+\}", str(uuid4()), path)


async def test_the_public_routes_are_the_ones_listed(api: Api) -> None:
    routes = set(_routes(api))
    assert len(routes) > 50
    assert routes >= PUBLIC, PUBLIC - routes  # a route that is gone leaves the list


async def test_every_other_route_refuses_someone_who_is_not_signed_in(api: Api) -> None:
    opened: list[str] = []
    for method, path in _routes(api):
        if (method, path) in PUBLIC:
            continue
        for headers in ({}, STRANGER):
            response = await api.client.request(method, _address(path), headers=headers)
            if response.status_code != 401:
                opened.append(f"{method} {path}: {response.status_code}")
    assert not opened, "\n".join(opened)


# Routes that name one row by its id. Asked for with an id that is nobody's, each must say
# so: row-level security is what keeps another person's row out, and to the route that row
# does not exist.
BY_ID = re.compile(r"\{[a-z_]+_id\}")


async def test_a_row_that_is_not_the_callers_does_not_exist(api: Api) -> None:
    headers = await api.adult("user_asking_for_what_is_not_theirs")
    other = await api.adult("user_whose_row_is_asked_for")
    kept = await api.client.post(
        "/v1/dumps", headers=other, json={"text": "Call the bank.", "timezone": "Asia/Kathmandu"}
    )
    theirs = kept.json()["id"]  # a real row of someone else's, where the route takes a dump
    found: list[str] = []
    for method, path in _routes(api):
        if not BY_ID.search(path):
            continue
        for row in (theirs, str(uuid4())):
            address = BY_ID.sub(row, path)
            response = await api.client.request(method, address, headers=headers, json={})
            # 404: no such row. 422: the body is checked before the row is looked for, and
            # says nothing about the row. Anything else has looked at it.
            if response.status_code not in (404, 422):
                found.append(f"{method} {path}: {response.status_code}")
    assert not found, "\n".join(found)
    assert (await api.client.get(f"/v1/dumps/{theirs}", headers=other)).status_code == 200
