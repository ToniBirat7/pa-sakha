"""Everyone's morning plan due at the same minute (report 28 section 12.4 reckoned it).

Starts the e2e server, has N people sign in and capture two tasks, then gives the stand-in
model a few seconds an answer and queues every person's morning plan at once, the way the
sweep queues it at seven for everyone in one time zone. It prints how long the plans took
to arrive, and fails when someone has none or two.

  .venv/bin/python services/api/tests/morning_run.py --people 300 [--processes 2]

No model is called. Test code only.
"""

import argparse
import asyncio
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
from load_run import DATABASE, ZONE, Person, Seen, wait_until_up

LOOK_EVERY = 2.0


async def ready(person: Person) -> bool:
    """Signed in, with two tasks sorted: something for a plan to choose from."""
    if not await person.arrive():
        return False
    body = {"text": "Buy rope. Mend the gate.", "timezone": ZONE, "id": str(uuid4())}
    stored = await person.ask("POST", "/v1/dumps", json=body)
    if stored is None or stored.status_code != 202:
        return False
    for _ in range(120):
        await asyncio.sleep(0.5)
        now = await person.ask("GET", "/v1/dumps/{id}", f"/v1/dumps/{stored.json()['id']}")
        if now is not None and now.status_code == 200 and now.json()["status"] == "done":
            return True
    return False


async def mornings(person: Person) -> int:
    """How many morning plans are in the conversation: onboarding's, and the one queued."""
    talk = await person.ask("GET", "/v1/chat")
    messages: list[dict[str, Any]] = (
        talk.json() if talk is not None and talk.status_code == 200 else []
    )
    return sum(m["kind"] == "ritual:morning" for m in messages)


async def run(servers: list[str], people: int, thinks: float, settle: float) -> bool:
    seen = Seen()
    limits = httpx2.Limits(max_connections=people + 10)
    async with httpx2.AsyncClient(timeout=60.0, limits=limits) as http:
        crowd = [Person(http, seen, n, servers) for n in range(people)]
        for start in range(0, people, 50):  # arriving is not what is measured
            arrived = await asyncio.gather(*(ready(p) for p in crowd[start : start + 50]))
            if not all(arrived):
                answers = {r: dict(a) for r, a in seen.answers.items() if len(a) > 1}
                raise SystemExit(f"not everyone could sign in and capture: {answers}")
        for server in servers:
            (
                await http.post(f"{server}/e2e/rituals/thinks", params={"seconds": thinks})
            ).raise_for_status()
        before = await asyncio.gather(*(mornings(p) for p in crowd))
        queued = time.monotonic()
        for person in crowd:
            asked = await http.post(
                f"{person.home}/e2e/rituals/morning", params={"email": person.email}
            )
            asked.raise_for_status()
        print(f"{people} morning plans queued in {time.monotonic() - queued:.1f} s")
        took: dict[int, float] = {}
        while len(took) < people and time.monotonic() - queued < settle:
            await asyncio.sleep(LOOK_EVERY)
            waiting = [n for n in range(people) if n not in took]
            have = await asyncio.gather(*(mornings(crowd[n]) for n in waiting))
            for n, count in zip(waiting, have, strict=True):
                if count > before[n]:
                    took[n] = time.monotonic() - queued
        await asyncio.sleep(thinks * 2 + 2)  # room for a second plan, if one were coming
        after = await asyncio.gather(*(mornings(p) for p in crowd))
        counts = [now - was for now, was in zip(after, before, strict=True)]
    times = sorted(took.values())
    twice, none = sum(c > 1 for c in counts), sum(c == 0 for c in counts)
    if times:
        print(f"{len(times)} of {people} people had their plan: the first after "
              f"{times[0]:.0f} s, half after {statistics.median(times):.0f} s, the last after "
              f"{times[-1]:.0f} s ({len(times) / times[-1]:.1f} plans a second)")  # fmt: skip
    print(f"{none} people with no plan after {settle:.0f} s, {twice} with two")
    return not none and not twice


def main() -> None:
    parser = argparse.ArgumentParser(prog="morning_run")
    parser.add_argument("--people", type=int, default=100)
    parser.add_argument("--thinks", type=float, default=3.0, help="seconds a model answer takes")
    parser.add_argument("--processes", type=int, default=1)
    parser.add_argument("--settle", type=float, default=900.0, help="seconds to wait at most")
    parser.add_argument("--port", type=int, default=8013)
    parser.add_argument("--log", type=Path, default=Path("morning-server.log"))
    args = parser.parse_args()
    servers = [f"http://127.0.0.1:{args.port + n}" for n in range(args.processes)]
    server = Path(__file__).with_name("e2e_server.py")
    started: list[subprocess.Popen[bytes]] = []
    with args.log.open("wb") as log, tempfile.TemporaryDirectory(prefix="pasakha-morn-") as state:
        try:
            for n, base in enumerate(servers):
                command = [sys.executable, str(server), "--port", str(args.port + n),
                           "--database", DATABASE, "--state", state]  # fmt: skip
                started.append(
                    subprocess.Popen(
                        [*command, "--join"] if n else command, stdout=log, stderr=subprocess.STDOUT
                    )
                )
                asyncio.run(wait_until_up(base))
            fine = asyncio.run(run(servers, args.people, args.thinks, args.settle))
        finally:
            for process in started:
                process.terminate()
            for process in started:
                process.wait(30)
    said = args.log.read_text(errors="replace")
    print(f"server log: {args.log} ({said.count('Traceback')} tracebacks)")
    sys.exit(0 if fine else 1)


if __name__ == "__main__":
    main()
