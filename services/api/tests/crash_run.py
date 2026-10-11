"""The API killed in the middle of its work, and what a second start makes of it (ADR 0030).

Starts the e2e server with a model that takes a few seconds, has N people each send one
capture that finishes, then one thing that is under way when the server is killed with
SIGKILL: a chat turn, a streamed turn or a capture. A second server is started on the same
database, keys and files, and the run then waits for what the product promises: every
capture stored is sorted once, and every message stored is answered once. It prints how long
each took from the kill and fails when something was lost or done twice.

  .venv/bin/python services/api/tests/crash_run.py --people 30
  .venv/bin/python services/api/tests/crash_run.py --kinds capture --kill-after 5 --spread 5

With `--beside` the server killed is one of two on the database and none is started after it:
the one that stays takes up what the dead one left.
With `--spread` each person sends at a moment of their own before the kill, so one kill
finds work at every point: not yet at the model, waiting for it, writing what it said.

The late answer to a turn comes from a sweep that runs every five minutes for messages five
minutes old, so a run takes up to a quarter of an hour. No model is called. Test code only.
"""

import argparse
import asyncio
import random
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
from load_run import DATABASE, SEED, ZONE, Person, Seen, wait_until_up

THINKS = 3.0  # seconds the fake model takes: long enough to be killed in the middle of
LOOK_EVERY = 10.0
SIGN_IN_EVERY = 200.0  # a token lasts 300 s
KINDS = ("chat", "stream", "capture")


@dataclass
class Trial:
    """One person and what they had under way at the kill."""

    person: Person
    kind: str  # "chat", "stream" or "capture"
    wait: float = 0.0  # seconds before sending what is under way at the kill
    resends: bool = True  # sends the message again to ask after it, or only reads
    token: str = field(default_factory=lambda: uuid4().hex[:10])
    message: str = field(default_factory=lambda: str(uuid4()))
    before: str | None = None  # the capture that was sorted before the kill
    during: str | None = None  # the capture under way at the kill
    settled: float | None = None  # seconds from the kill
    wrong: list[str] = field(default_factory=list[str])

    @property
    def said(self) -> str:
        return f"What first {self.token}?"

    async def earlier(self) -> None:
        self.before = await self._capture(f"Buy rope {self.token}.")

    @property
    def films(self) -> str:
        return f"films {self.token}"

    async def at_the_kill(self) -> None:
        await asyncio.sleep(self.wait)
        body = {"text": self.said, "timezone": ZONE, "id": self.message}
        if self.kind == "capture":
            self.during = await self._capture(
                f"Mend the gate {self.token}. Fact: Ama, likes: {self.films}."
            )
        elif self.kind == "stream":
            await self.person.ask("POST", "/v1/chat/stream", json=body)
        else:
            await self.person.ask("POST", "/v1/chat", json=body)

    async def _capture(self, text: str) -> str | None:
        body = {"text": text, "timezone": ZONE, "id": str(uuid4())}
        stored = await self.person.ask("POST", "/v1/dumps", json=body)
        return stored.json()["id"] if stored is not None and stored.status_code == 202 else None

    async def sorted(self, capture: str) -> bool:
        now = await self.person.ask("GET", "/v1/dumps/{id}", f"/v1/dumps/{capture}")
        return now is not None and now.status_code == 200 and now.json()["status"] == "done"

    async def known(self) -> int:
        """How many times the fact in the capture is in what Sakha knows."""
        memory = await self.person.ask("GET", "/v1/memory")
        if memory is None or memory.status_code != 200:
            return 0
        facts = [f for g in memory.json()["groups"] for f in g["facts"]]
        return sum(f["value"] == self.films for f in facts + memory.json()["to_confirm"])

    async def look(self, since: float) -> None:
        """Whether what was under way has come to its end; asked the way a client asks."""
        if self.settled is not None:
            return
        if self.kind == "capture":
            done = self.during is None or (
                await self.sorted(self.during) and await self.known() > 0
            )
        elif self.resends:
            body = {"text": self.said, "timezone": ZONE, "id": self.message}
            again = await self.person.ask("POST", "/v1/chat", json=body)
            done = again is not None and again.status_code == 200 and not again.json()["held"]
        else:  # as the web app does: it reads the conversation until the reply is there
            done = (await self.replies())[1] > 0
        if done:
            self.settled = time.monotonic() - since

    async def check(self) -> None:
        """Nothing lost and nothing twice, read the way the person would see it."""
        items = await self.person.ask("GET", "/v1/items")
        listed: list[dict[str, Any]] = items.json() if items is not None else []
        titles = [i["title"] for i in listed]
        for capture, title in ((self.before, "Buy rope"), (self.during, "Mend the gate")):
            if capture is None:
                continue
            found = titles.count(f"{title} {self.token}")
            if found != 1:
                self.wrong.append(f"{found} tasks from one capture ({title})")
        if self.kind == "capture":
            if self.during is not None and (known := await self.known()) != 1:
                self.wrong.append(f"the fact is known {known} times")
            return
        said, replies = await self.replies()
        if said != 1:
            self.wrong.append(f"the message is in the conversation {said} times")
        elif replies != 1:
            self.wrong.append(f"{replies} replies to one message")

    async def replies(self) -> tuple[int, int]:
        """How often the message is in the conversation, and how many replies follow it."""
        talk = await self.person.ask("GET", "/v1/chat")
        messages: list[dict[str, Any]] = (
            talk.json() if talk is not None and talk.status_code == 200 else []
        )
        mine = [n for n, m in enumerate(messages) if m["role"] == "user" and m["text"] == self.said]
        if len(mine) != 1:
            return len(mine), 0
        after = messages[mine[0] + 1 :]
        return 1, sum(m["kind"] in ("chat", "chat:late") for m in after)


def _start(port: int, state: Path, log: Path, *, join: bool) -> subprocess.Popen[bytes]:
    server = Path(__file__).with_name("e2e_server.py")
    command = [sys.executable, str(server), "--port", str(port), "--database", DATABASE,
               "--thinks", str(THINKS), "--state", str(state)]  # fmt: skip
    with log.open("ab") as out:
        return subprocess.Popen(
            [*command, "--join"] if join else command, stdout=out, stderr=subprocess.STDOUT
        )


async def run(args: argparse.Namespace, state: Path) -> bool:
    port, people, settle, log = args.port, args.people, args.settle, args.log
    rng = random.Random(SEED)
    base, seen = f"http://127.0.0.1:{port}", Seen()
    stayed = base
    server = _start(port, state, log, join=False)
    stays: subprocess.Popen[bytes] | None = None
    try:
        await wait_until_up(base)
        if args.beside:  # the one that is killed runs beside one that stays
            stays = server
            base = f"http://127.0.0.1:{port + 1}"
            server = _start(port + 1, state, log, join=True)
            await wait_until_up(base)
        limits = httpx2.Limits(max_connections=people + 10)
        async with httpx2.AsyncClient(timeout=30.0, limits=limits) as http:
            kinds: list[str] = args.kinds
            trials = [
                Trial(
                    Person(http, seen, n, (base,)),
                    kinds[n % len(kinds)],
                    rng.uniform(0, args.spread),
                    not args.reads,
                )
                for n in range(people)
            ]
            arrived = await asyncio.gather(*(t.person.arrive() for t in trials))
            assert all(arrived), "not everyone could sign in"
            await asyncio.gather(*(t.earlier() for t in trials))
            for _ in range(60):  # the first captures are sorted before anything is killed
                await asyncio.sleep(1.0)
                if all(await asyncio.gather(*(t.sorted(t.before or "") for t in trials))):
                    break
            else:
                raise SystemExit("the first captures were not sorted in a minute")

            under_way = [asyncio.create_task(t.at_the_kill()) for t in trials]
            await asyncio.sleep(args.kill_after)
            if args.gently:  # as a deploy stops a task: it finishes its requests first
                server.terminate()
            else:
                server.kill()
            killed = time.monotonic()
            await asyncio.to_thread(server.wait)
            await asyncio.gather(*under_way)
            if stays is None:
                server = _start(port, state, log, join=True)
                await wait_until_up(base)
                print(f"killed with {people} people's work under way; up again after "
                      f"{time.monotonic() - killed:.1f} s")  # fmt: skip
            else:  # nothing is started: the one that stayed takes up what the dead one left
                for t in trials:
                    t.person.home, t.person.servers = stayed, (stayed,)
                print(f"killed with {people} people's work under way; another process stays")

            signed_in = time.monotonic()
            await asyncio.gather(*(t.person.sign_in() for t in trials))
            while time.monotonic() - killed < settle:
                await asyncio.gather(*(t.look(killed) for t in trials))
                if all(t.settled is not None for t in trials):
                    break
                await asyncio.sleep(LOOK_EVERY)
                if time.monotonic() - signed_in > SIGN_IN_EVERY:
                    signed_in = time.monotonic()
                    await asyncio.gather(*(t.person.sign_in() for t in trials))
            await asyncio.gather(*(t.person.sign_in() for t in trials))
            await asyncio.gather(*(t.check() for t in trials))
    finally:
        for process in (server, stays):
            if process is not None:
                process.terminate()
                process.wait(30)
    return report(trials, settle)


def report(trials: list[Trial], settle: float) -> bool:
    fine = True
    for kind in KINDS:
        if not (of := [t for t in trials if t.kind == kind]):
            continue
        took = sorted(t.settled for t in of if t.settled is not None)
        left = len(of) - len(took)
        wrong = [w for t in of for w in t.wrong]
        when = (
            f"after {took[0]:.0f} to {took[-1]:.0f} s (median {statistics.median(took):.0f} s)"
            if took
            else "never"
        )
        print(f"{kind:<8}{len(of):>4} under way at the kill: {len(took)} came to their end {when}; "
              f"{left} had not after {settle:.0f} s; wrong: {wrong or 'nothing'}")  # fmt: skip
        fine = fine and not left and not wrong
    return fine


def main() -> None:
    parser = argparse.ArgumentParser(prog="crash_run")
    parser.add_argument("--people", type=int, default=30)
    parser.add_argument("--settle", type=float, default=900.0, help="seconds to wait at most")
    parser.add_argument("--port", type=int, default=8013)
    parser.add_argument("--log", type=Path, default=Path("crash-server.log"))
    parser.add_argument("--kinds", nargs="+", default=list(KINDS), choices=KINDS)
    parser.add_argument("--kill-after", type=float, default=1.5, help="seconds from the first send")
    parser.add_argument("--reads", action="store_true", help="nobody sends a message again")
    parser.add_argument("--gently", action="store_true", help="SIGTERM, as a deploy stops it")
    parser.add_argument("--beside", action="store_true", help="kill one of two, start none")
    parser.add_argument("--spread", type=float, default=0.0, help="people send over this long")
    args = parser.parse_args()
    args.log.write_bytes(b"")
    with tempfile.TemporaryDirectory(prefix="pasakha-crash-") as state:
        fine = asyncio.run(run(args, Path(state)))
    print("nothing lost, nothing twice" if fine else "FAILED")
    sys.exit(0 if fine else 1)


if __name__ == "__main__":
    main()
