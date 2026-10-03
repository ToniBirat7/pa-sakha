import pytest
from check_licenses import allowed, package_license


@pytest.mark.parametrize(
    "expression",
    [
        "MIT",
        "MIT License",
        "Apache-2.0",
        "BSD-3-Clause",
        "MIT OR Apache-2.0",
        "(MIT AND Zlib)",
        "PSF-2.0",
        "Apache License, Version 2.0",
        "Apache 2.0",
        "Apache-2.0 AND CNRI-Python",
        "3-Clause BSD License",
        "MIT-CMU",
    ],
)
def test_permissive_licenses_pass(expression: str) -> None:
    assert allowed(expression)


@pytest.mark.parametrize(
    "expression",
    [
        "GPL-3.0-only",
        "AGPL-3.0",
        "LGPL-2.1",
        "SSPL-1.0",
        "BUSL-1.1",
        "CC-BY-NC-SA-4.0",
        "UNKNOWN",
        "MIT AND GPL-3.0",
    ],
)
def test_copyleft_restricted_and_unknown_fail(expression: str) -> None:
    assert not allowed(expression)


def test_or_passes_when_one_alternative_is_allowed() -> None:
    assert allowed("GPL-3.0 OR MIT")


@pytest.mark.parametrize(
    ("manifest", "expected"),
    [
        ({"license": "MIT"}, "MIT"),
        ({"license": {"type": "ISC"}}, "ISC"),
        ({"licenses": [{"type": "MIT"}, {"type": "Apache-2.0"}]}, "MIT OR Apache-2.0"),
        ({}, "Unknown"),
    ],
)
def test_package_json_license_forms(manifest: dict[str, object], expected: str) -> None:
    assert package_license(manifest) == expected
