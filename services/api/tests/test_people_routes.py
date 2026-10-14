"""The API serves people: the evals' routing flags never start it (A-26, report 15)."""

import pytest

from pa_sakha_api.app import create_app
from pa_sakha_core.settings import Settings


@pytest.mark.parametrize("flag", ["allow_training_endpoints", "allow_non_zdr_intimate"])
def test_the_api_will_not_start_with_an_eval_routing_flag(flag: str) -> None:
    settings = Settings(_env_file=None, environment="test", **{flag: True})  # pyright: ignore[reportCallIssue, reportArgumentType]
    with pytest.raises(SystemExit, match=flag.upper()):
        create_app(settings, run_workflows=False)
