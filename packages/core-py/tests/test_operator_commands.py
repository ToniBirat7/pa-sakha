"""The operator's commands, run as the operator runs them: a new process, settings from the
environment, each under its own database role. Their functions have tests of their own; what
those cannot show is a command that fails at its first line in production (report 29)."""

import base64
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid7

import pytest

COMMANDS = {
    "ops": (["pa_sakha_core.ops", "health", "--check"], "Key slots"),
    "ops prompts": (["pa_sakha_core.ops", "prompts"], "Prompts that model calls ran under"),
    "ops levels": (["pa_sakha_core.ops", "levels"], "Service levels, last 24 hours"),
    # Counting only: without --apply nothing changes and no key is needed.
    "revert": (["pa_sakha_core.memory.revert", "--prompt", "0" * 16], "would send back 0 facts"),
    "kpi": (["pa_sakha_core.kpi", "--weeks", "1"], ""),
    "erasures": (["pa_sakha_core.db.erasures", "replay"], "deletions on record: 0"),
    "debug": (
        ["pa_sakha_core.debug", "read", str(uuid7()), "--operator", "test", "--reason", "test"],
        "no such capture",
    ),
    # The database is shared with the other tests and this process has a root key of its
    # own, so a rotation another test started cannot be finished here: the sweep says so and
    # still ends cleanly. `rewrap` is left out for the same reason: it writes.
    "reseal": (["pa_sakha_core.db.reseal", "sweep"], "{"),
}


@pytest.mark.parametrize("name", sorted(COMMANDS))
def test_an_operator_command_starts_and_ends_cleanly(
    name: str, database_url: str, tmp_path: Path
) -> None:
    module, says = COMMANDS[name]
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "PA_SAKHA_ENVIRONMENT": "test",
        "PA_SAKHA_DATABASE_URL": database_url,
        "PA_SAKHA_LOCAL_ROOT_KEY": base64.b64encode(os.urandom(32)).decode(),
        "PA_SAKHA_BLOB_DIR": str(tmp_path / "blobs"),
    }
    # Run from an empty directory, so no `.env` of a developer is read.
    done = subprocess.run(
        [sys.executable, "-m", *module],
        env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    assert says in done.stdout
