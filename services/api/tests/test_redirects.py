import pytest

from pa_sakha_api.auth import RedirectError, check_pkce_request, check_redirect_uri
from pa_sakha_core.settings import Settings

SETTINGS = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]


@pytest.mark.parametrize(
    ("platform", "uri"),
    [
        ("android", "app.pasakha:/oauth/callback"),
        ("ios", "app.pasakha:/oauth/callback"),
        ("windows", "http://127.0.0.1:49152/callback"),
        ("macos", "http://127.0.0.1:1024/callback"),
    ],
)
def test_registered_redirects_are_allowed(platform: str, uri: str) -> None:
    check_redirect_uri(platform, uri, SETTINGS)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    ("platform", "uri"),
    [
        ("android", "app.pasakha:/oauth/callback?x=1"),
        ("android", "http://127.0.0.1:5000/callback"),
        ("windows", "http://localhost:5000/callback"),
        ("windows", "http://0.0.0.0:5000/callback"),
        ("windows", "https://127.0.0.1:5000/callback"),
        ("windows", "http://127.0.0.1.evil.com:5000/callback"),
        ("windows", "http://127.0.0.1@evil.com:5000/callback"),
        ("windows", "http://evil.com@127.0.0.1:5000/callback"),
        ("windows", "http://127.0.0.1/callback"),
        ("windows", "http://127.0.0.1:80/callback"),
        ("windows", "http://127.0.0.1:99999/callback"),
        ("windows", "http://127.0.0.1:5000/callback/../x"),
        ("windows", "http://127.0.0.1:5000/callback?next=https://evil.com"),
        ("windows", "http://127.0.0.1:5000/callback#frag"),
        ("windows", "app.pasakha:/oauth/callback"),
    ],
)
def test_unregistered_or_look_alike_redirects_are_refused(platform: str, uri: str) -> None:
    with pytest.raises(RedirectError):
        check_redirect_uri(platform, uri, SETTINGS)  # pyright: ignore[reportArgumentType]


def test_pkce_request_needs_s256_challenge_and_random_state() -> None:
    check_pkce_request("a" * 43, "s" * 16)
    for challenge, state in [("a" * 42, "s" * 16), ("a" * 43, "short"), ("a" * 42 + "=", "s" * 16)]:
        with pytest.raises(ValueError):
            check_pkce_request(challenge, state)
