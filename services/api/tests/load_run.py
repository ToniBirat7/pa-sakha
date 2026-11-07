"""The API under many people at once (report 29 section 6: nothing had been run under load).

Starts the e2e server (real Postgres, DBOS and routes, a fake sign-in and a model that
answers at once) on a database of its own, then has N people use it at the same time for a
while: reading Today, capturing and waiting for the sorting, chatting plain and streamed,
ticking a task off. It prints, per route, how many requests were made, how they were
answered and how long they took, with the server's memory and its database connections.

  .venv/bin/python services/api/tests/load_run.py --people 5 20 50 --seconds 30

No model is called and nothing leaves the machine. Test code only.
"""

import argparse
import asyncio
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx2
from e2e_server import ADMIN_URL
from sqlalchemy import create_engine, text

from pa_sakha_core.db.accounts import NOTICE_VERSION

DATABASE = "pasakha_load"
ZONE = "Asia/Kathmandu"
RENEW_AFTER = 240.0  # seconds; the fake sign-in provider's access tokens last 300
SEED = 20261011
DUMPS = (
    "Call Sita didi tomorrow at 9. Idea: a tea stall app.",
    "Pay the electricity bill. Fact: Ama, likes: old films.",
    "Send the grant report to Prakash. Book the bus to Pokhara.",
    "बिहान दूध किन्ने। Idea: छतमा तरकारी।",
)
SAYS = ("What should I do first?", "Who is Sita?", "आज के गर्ने?", "Plan my morning")


@dataclass
class Seen:
    took: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    answers: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    unsorted: int = 0  # captures still not sorted when their person stopped waiting
    cut: tuple[float, int] | None = None  # when the database's connections were ended
    bad: list[float] = field(default_factory=list[float])  # when each 5xx or error came

    def add(self, route: str, started: float, answer: str) -> None:
        self.took[route].append((time.perf_counter() - started) * 1000)
        self.answers[route][answer] += 1
        if route[0].isupper() and (not answer.isdigit() or answer.startswith("5")):
            self.bad.append(time.perf_counter())


class Person:
    def __init__(
        self, http: httpx2.AsyncClient, seen: Seen, number: int, servers: Sequence[str] = ("",)
    ) -> None:
        self.http, self.seen, self.servers = http, seen, servers
        self.home = servers[number % len(servers)]  # a sign-in's two steps meet in one process
        self.email = f"load-{number}-{uuid4().hex[:8]}@example.com"
        self.rng = random.Random(SEED + number)
        self.headers: dict[str, str] = {}
        self.refresh_token, self.signed_at = "", 0.0
        self.renewing = asyncio.Lock()

    async def renew(self) -> None:
        """What an app does a minute before its access token ends (they last five): trade the
        refresh token for a new pair. Without it a run of more than five minutes measures 401s."""
        async with self.renewing:
            if time.monotonic() - self.signed_at < RENEW_AFTER:
                return
            body = {"refresh_token": self.refresh_token}
            renewed = await self.ask("POST", "/v1/auth/native/refresh", json=body)
            if renewed is not None and renewed.status_code == 200:
                self.take(renewed.json())

    def take(self, session: dict[str, str]) -> None:
        self.headers = {"Authorization": f"Bearer {session['access_token']}"}
        self.refresh_token, self.signed_at = session["refresh_token"], time.monotonic()

    async def ask(
        self, method: str, route: str, path: str | None = None, **more: object
    ) -> httpx2.Response | None:
        signing_in = route.startswith(("/e2e", "/v1/auth"))
        if (
            not signing_in
            and self.refresh_token
            and time.monotonic() - self.signed_at > RENEW_AFTER
        ):
            await self.renew()
        server = self.home if signing_in else self.rng.choice(self.servers)
        started = time.perf_counter()
        try:
            response = await self.http.request(
                method,
                server + (path or route),
                headers=self.headers,
                **more,  # pyright: ignore[reportArgumentType]
            )
        except httpx2.HTTPError as error:
            self.seen.add(f"{method} {route}", started, type(error).__name__)
            return None
        self.seen.add(f"{method} {route}", started, str(response.status_code))
        return response

    async def arrive(self) -> bool:
        if not await self.sign_in():
            return False
        await self.ask("POST", "/v1/me/adult-confirmation", json={"notice_version": NOTICE_VERSION})
        answers = {"name": "Asha", "goals": ["Finish the grant report"], "people": ["Sita, sister"]}
        welcome = await self.ask(
            "POST", "/v1/onboarding", json={"answers": answers, "timezone": ZONE}
        )
        return welcome is not None and welcome.status_code == 200

    async def sign_in(self) -> bool:
        query = {"email": self.email, "redirect_uri": "http://load.example/back", "state": "s"}
        approved = await self.ask("GET", "/e2e/approve", params=query)
        if approved is None or approved.status_code != 307:
            return False
        code = parse_qs(urlsplit(approved.headers["location"]).query)["code"][0]
        grant = {"platform": "android", "code": code, "code_verifier": "v" * 43}
        tokens = await self.ask("POST", "/v1/auth/native/token", json=grant)
        if tokens is None or tokens.status_code != 200:
            return False
        self.take(tokens.json())
        return True

    async def use(self, until: float) -> None:
        acts = (self.today, self.capture, self.chat, self.stream, self.tick, self.memory)
        weights = (5, 2, 2, 2, 1, 1)
        while time.monotonic() < until:
            await self.rng.choices(acts, weights)[0]()
            await asyncio.sleep(self.rng.uniform(0.2, 1.0))

    async def today(self) -> None:
        for route in ("/v1/rituals/today", "/v1/items", "/v1/inbox", "/v1/approvals"):
            await self.ask("GET", route)

    async def memory(self) -> None:
        await self.ask("GET", "/v1/memory")
        await self.ask("GET", "/v1/memory/pages")

    async def capture(self) -> None:
        body = {"text": self.rng.choice(DUMPS), "timezone": ZONE, "id": str(uuid4())}
        stored = await self.ask("POST", "/v1/dumps", json=body)
        if stored is None or stored.status_code != 202:
            return
        started = time.perf_counter()
        for _ in range(40):
            await asyncio.sleep(0.5)
            now = await self.ask("GET", "/v1/dumps/{id}", f"/v1/dumps/{stored.json()['id']}")
            if now is not None and now.status_code == 200 and now.json()["status"] != "queued":
                self.seen.add("a capture, until sorted", started, now.json()["status"])
                return
        self.seen.unsorted += 1

    async def chat(self) -> None:
        body = {"text": self.rng.choice(SAYS), "timezone": ZONE, "id": str(uuid4())}
        await self.ask("POST", "/v1/chat", json=body)

    async def stream(self) -> None:
        body = {"text": self.rng.choice(SAYS), "timezone": ZONE, "id": str(uuid4())}
        await self.ask("POST", "/v1/chat/stream", json=body)

    async def tick(self) -> None:
        items = await self.ask("GET", "/v1/items")
        if items is None or items.status_code != 200 or not items.json():
            return
        one = self.rng.choice(items.json())["id"]
        await self.ask("POST", "/v1/items/{id}/done", f"/v1/items/{one}/done")


def _cpu_s(pids: Sequence[int]) -> float:
    ticks = 0
    for pid in pids:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        ticks += int(fields[11]) + int(fields[12])
    return ticks / os.sysconf("SC_CLK_TCK")


def _rss_mb(pids: Sequence[int]) -> float:
    kb = 0
    for pid in pids:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                kb += int(line.split()[1])
    return kb / 1024


def _connections() -> int:
    admin = create_engine(ADMIN_URL)
    with admin.connect() as connection:
        count = connection.scalar(
            text("SELECT count(*) FROM pg_stat_activity WHERE datname = :name"), {"name": DATABASE}
        )
    admin.dispose()
    return int(count or 0)


def _cut() -> int:
    """End every connection to the database, as a failover does; how many there were."""
    admin = create_engine(ADMIN_URL)
    with admin.connect() as connection:
        ended = connection.execute(
            text("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                 "WHERE datname = :name AND pid <> pg_backend_pid()"),
            {"name": DATABASE},
        ).all()  # fmt: skip
    admin.dispose()
    return len(ended)


async def _cut_at(seconds: float, seen: Seen) -> None:
    await asyncio.sleep(seconds)
    seen.cut = (time.perf_counter(), await asyncio.to_thread(_cut))


async def _watch(pids: Sequence[int], peak: dict[str, float]) -> None:
    while True:
        peak["rss"] = max(peak["rss"], _rss_mb(pids))
        peak["connections"] = max(peak["connections"], await asyncio.to_thread(_connections))
        await asyncio.sleep(1.0)


def _p95(runs: list[float]) -> float:
    return statistics.quantiles(runs, n=20, method="inclusive")[-1] if len(runs) > 1 else runs[0]


def report(
    people: int, seconds: float, arrived: int, seen: Seen, peak: dict[str, float], processes: int
) -> None:
    total = sum(len(runs) for route, runs in seen.took.items() if route[0].isupper())
    print(f"\n{people} people for {seconds:.0f} s: {arrived} arrived, {total} requests, "
          f"{total / seconds:.0f} a second; {processes} server process(es), "
          f"{peak.get('cpu', 0):.0%} of a core, at most "
          f"{peak['rss']:.0f} MB ({peak['before']:.0f} before, {peak['after']:.0f} after) and "
          f"{peak['connections']:.0f} database connections; "
          f"{seen.unsorted} captures not sorted "
          "after 40 looks")  # fmt: skip
    if seen.cut is not None:
        at, ended = seen.cut
        after = sorted(when - at for when in seen.bad if when >= at)
        print(f"{ended} database connections ended part way: {len(after)} requests failed after "
              f"it, the last {after[-1] if after else 0:.1f} s later; "
              f"{len(seen.bad) - len(after)} had failed before it")  # fmt: skip
    print(f"{'route':<34}{'count':>7}{'p50 ms':>9}{'p95 ms':>9}{'max ms':>9}  answers")
    for route in sorted(seen.took):
        runs = seen.took[route]
        answers = ", ".join(f"{k}: {v}" for k, v in sorted(seen.answers[route].items()))
        print(f"{route:<34}{len(runs):>7}{statistics.median(runs):>9.0f}{_p95(runs):>9.0f}"
              f"{max(runs):>9.0f}  {answers}")  # fmt: skip


async def run(
    servers: Sequence[str],
    pids: Sequence[int],
    people: int,
    seconds: float,
    cut_at: float | None = None,
) -> None:
    seen, peak = Seen(), {"rss": 0.0, "connections": 0.0, "before": _rss_mb(pids)}
    limits = httpx2.Limits(max_connections=people + 10)
    async with httpx2.AsyncClient(timeout=60.0, limits=limits) as http:
        watch = asyncio.create_task(_watch(pids, peak))
        crowd = [Person(http, seen, n, servers) for n in range(people)]
        arrived = await asyncio.gather(*(p.arrive() for p in crowd))
        here = [p for p, ok in zip(crowd, arrived, strict=True) if ok]
        until, cpu = time.monotonic() + seconds, _cpu_s(pids)
        cut = asyncio.create_task(_cut_at(cut_at, seen)) if cut_at is not None else None
        await asyncio.gather(*(p.use(until) for p in here))
        peak["cpu"] = (_cpu_s(pids) - cpu) / (time.monotonic() - until + seconds)
        peak["after"] = _rss_mb(pids)
        watch.cancel()
        if cut is not None:
            await cut
    report(people, seconds, len(here), seen, peak, len(pids))


async def wait_until_up(base: str) -> None:
    async with httpx2.AsyncClient(base_url=base) as http:
        for _ in range(240):
            try:
                if (await http.get("/health")).status_code == 200:
                    return
            except httpx2.HTTPError:
                pass
            await asyncio.sleep(0.5)
    raise SystemExit("the server did not start")


def main() -> None:
    parser = argparse.ArgumentParser(prog="load_run")
    parser.add_argument("--people", type=int, nargs="+", default=[5, 20, 50])
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--port", type=int, default=8013)
    parser.add_argument("--log", type=Path, default=Path("load-server.log"))
    parser.add_argument("--thinks", type=float, default=0.0, help="seconds a model answer takes")
    parser.add_argument("--sample", type=Path, help="the server's main thread stacks, here")
    parser.add_argument("--cut-at", type=float, help="end the database's connections then")
    parser.add_argument("--processes", type=int, default=1, help="servers on the one database")
    args = parser.parse_args()
    servers = [f"http://127.0.0.1:{args.port + n}" for n in range(args.processes)]
    server = Path(__file__).with_name("e2e_server.py")
    sampled = ["--sample", str(args.sample)] if args.sample else []
    started: list[subprocess.Popen[bytes]] = []
    with args.log.open("wb") as log, tempfile.TemporaryDirectory(prefix="pasakha-load-") as state:
        try:
            for n, base in enumerate(servers):  # the first makes the database, the rest join it
                started.append(subprocess.Popen(
                    [sys.executable, str(server), "--port", str(args.port + n),
                     "--database", DATABASE, "--thinks", str(args.thinks), "--state", state,
                     *(["--join"] if n else sampled)],
                    stdout=log, stderr=subprocess.STDOUT,
                ))  # fmt: skip
                asyncio.run(wait_until_up(base))
            for people in args.people:
                pids = [p.pid for p in started]
                asyncio.run(run(servers, pids, people, args.seconds, args.cut_at))
        finally:
            for process in started:
                process.terminate()
            for process in started:
                process.wait(30)
    said = args.log.read_text(errors="replace")
    print(f"\nserver log: {args.log} ({len(said.splitlines())} lines, "
          f"{said.count('Traceback')} tracebacks)")  # fmt: skip


if __name__ == "__main__":
    main()
