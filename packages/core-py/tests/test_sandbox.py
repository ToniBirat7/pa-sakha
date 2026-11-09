"""The sandbox's bar (evening replan step 4.1, ADR 0040): a child cannot read `.env`, reach
Postgres, see a key, make a namespace of its own, or outlive its limits."""

import asyncio
import json
from pathlib import Path
from typing import cast

import pytest

from pa_sakha_core import sandbox

pytestmark = pytest.mark.skipif(sandbox.bwrap() is None, reason="no bubblewrap on this host")
REPO = Path(__file__).resolve().parents[3]


async def _json(code: str) -> object:
    ran = await sandbox.run(code)
    assert ran.exit == 0, ran.stderr
    return json.loads(ran.stdout)


async def test_code_runs_and_says_what_it_printed() -> None:
    ran = await sandbox.run("print(sum(range(10)))")
    assert (ran.stdout, ran.exit, ran.stopped, ran.cut) == ("45\n", 0, None, False)
    failed = await sandbox.run("import sys; print('no', file=sys.stderr); sys.exit(3)")
    assert (failed.exit, failed.stderr) == (3, "no\n")


async def test_it_sees_no_file_of_the_host() -> None:
    places = [
        str(REPO / ".env"), str(REPO), str(Path.home()), "/home", "/run", "/etc/passwd",
        "/var/run/postgresql", str(Path.home() / ".local/share/pa-sakha/blobs"),
    ]  # fmt: skip
    seen = await _json(
        f"import json, os; print(json.dumps([os.path.exists(p) for p in {places!r}]))"
    )
    assert seen == [False] * len(places)
    # The root holds only what the sandbox puts there.
    root = cast(list[str], await _json("import json, os; print(json.dumps(os.listdir('/')))"))
    assert set(root) <= {
        "bin", "dev", "lib", "lib64", "proc", "sbin", "tmp", "usr", "work",
    }  # fmt: skip
    written = await sandbox.run("open('/usr/x', 'w')")
    assert written.exit == 1 and "Read-only" in written.stderr


async def test_it_holds_no_key_and_no_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PA_SAKHA_CANARY_API_KEY", "canary-value")
    names = await _json("import json, os; print(json.dumps(sorted(os.environ)))")
    assert names == ["HOME", "LANG", "PATH", "PWD"]
    procs = await sandbox.run(
        "import os\nfor p in os.listdir('/proc'):\n"
        "    if p.isdigit():\n        print(open(f'/proc/{p}/environ','rb').read())"
    )
    assert b"canary" not in procs.stdout.encode()


async def test_it_reaches_no_network() -> None:
    reached = await _json(
        "import json, socket\nout = []\n"
        "for host, port in (('127.0.0.1', 5434), ('127.0.0.1', 8000), ('1.1.1.1', 443)):\n"
        "    s = socket.socket(); s.settimeout(2)\n"
        "    try:\n        s.connect((host, port)); out.append(True)\n"
        "    except OSError:\n        out.append(False)\n"
        "print(json.dumps(out))"
    )
    assert reached == [False, False, False]


async def test_it_makes_no_namespace_of_its_own() -> None:
    ran = await sandbox.run("import os; os.unshare(os.CLONE_NEWUSER)")
    assert ran.exit == 1 and "Error" in ran.stderr


async def test_it_is_stopped_at_its_limits() -> None:
    slow = await sandbox.run("import time; time.sleep(60)", wall=1)
    assert slow.stopped == "wall clock" and slow.seconds < 3
    busy = await sandbox.run("while True: pass", cpu=1, wall=10)
    assert busy.stopped == "cpu" and busy.seconds < 5
    big = await sandbox.run("x = bytearray(1024**3)")
    assert big.exit == 1 and "MemoryError" in big.stderr
    forks = await sandbox.run(
        "import os, time\nn = 0\ntry:\n    while True:\n        if os.fork() == 0:\n"
        "            time.sleep(5); os._exit(0)\n        n += 1\n"
        "except OSError:\n    print(n)",
        wall=10,
    )
    assert 0 < int(forks.stdout) < sandbox.PROCESSES
    loud = await sandbox.run("print('x' * 1_000_000)")
    assert loud.cut and len(loud.stdout) == sandbox.KEEP_OUT


async def test_nothing_it_started_outlives_it() -> None:
    """A child it forked, still asleep when the wall clock ends the run, ends with it."""
    ran = await sandbox.run(
        "import os, time\nif os.fork() == 0:\n    time.sleep(120)\ntime.sleep(120)", wall=1
    )
    assert ran.stopped == "wall clock"
    # The namespace's last processes are killed by the kernel as its first one ends: a
    # moment after, not at the same instant.
    for _ in range(20):
        if not await asyncio.to_thread(_still_running):
            break
        await asyncio.sleep(0.1)
    assert await asyncio.to_thread(_still_running) == []


def _still_running() -> list[str]:
    """Processes started as the sandbox starts its Python, matched on the arguments with their
    separators, which no other program's command line (a shell's text) holds."""
    argv = f"{sandbox.PYTHON}\0-I\0-S\0-c\0import resource".encode()
    return [
        p.name for p in Path("/proc").iterdir()
        if p.name.isdigit() and argv in _cmdline(p)
    ]  # fmt: skip


def _cmdline(process: Path) -> bytes:
    try:
        return (process / "cmdline").read_bytes()
    except OSError:
        return b""
