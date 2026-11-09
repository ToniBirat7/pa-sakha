"""Code a model wrote, run where it reaches nothing (evening replan step 4.1, report 54, ADR 0040).

The child is bubblewrap with every namespace unshared: a root of its own holding only the
host's `/usr` (read-only, for the interpreter), a fresh `/proc` and `/dev`, and a small tmpfs at
`/work`. It has no environment, no network (Postgres on 127.0.0.1 is another namespace's), no
home, no repository, no blob directory and no keys, and it cannot make a user namespace of its
own. A fixed starter sets the limits on itself before the code runs, as hard limits the code
cannot raise: CPU seconds, address space, processes, and the size of a file it writes. The
parent holds the wall clock and kills the whole sandbox at it, and keeps only so much of what
the code prints.

What stays possible (report 54 section 3.1): the host kernel's whole syscall surface is
reachable, so a kernel bug is an escape; production puts the API under gVisor for that (step
4.7). Whatever the code prints is as trustworthy as what went into it.
"""

import asyncio
import shutil
import signal
import time
from dataclasses import dataclass
from pathlib import Path

PYTHON = "/usr/bin/python3"  # the host's own, outside the project's virtual environment
CPU_SECONDS = 10
WALL_SECONDS = 20.0
MEMORY_BYTES = 512 * 1024**2  # of address space; Python starts in under 40 MB
PROCESSES = 64  # counted inside the sandbox's own user namespace
FILE_BYTES = 16 * 1024**2  # the largest file the code may write
WORK_BYTES = 32 * 1024**2  # the tmpfs at /work
KEEP_OUT = 64_000  # bytes of stdout kept; the rest is read and dropped
KEEP_ERR = 8_000
AT_ONCE = 4  # sandboxes a process runs at once; more wait their turn
_TURN = asyncio.Semaphore(AT_ONCE)

# Run by the sandbox's Python with `-I`: the limits first, then the code from stdin, so the
# code never sees an open descriptor to anything but its own output.
_STARTER = """\
import resource, sys
def cap(kind, value):
    resource.setrlimit(kind, (value, value))
cap(resource.RLIMIT_CPU, {cpu})
cap(resource.RLIMIT_AS, {memory})
cap(resource.RLIMIT_NPROC, {processes})
cap(resource.RLIMIT_FSIZE, {file_bytes})
cap(resource.RLIMIT_CORE, 0)
code = sys.stdin.read()
sys.stdin.close()
exec(compile(code, "<code>", "exec"), {{"__name__": "__main__"}})
"""


class Unavailable(RuntimeError):
    """No bubblewrap on this host, or the kernel refuses it a user namespace: no code runs."""


@dataclass(frozen=True)
class Ran:
    stdout: str
    stderr: str
    exit: int | None  # the code's exit status; None when it was stopped
    stopped: str | None  # "wall clock" or "cpu" when it was stopped
    cut: bool  # it printed more than is kept
    seconds: float


def bwrap() -> str | None:
    return shutil.which("bwrap")


def _argv(binary: str, cpu: int) -> list[str]:
    starter = _STARTER.format(
        cpu=cpu, memory=MEMORY_BYTES, processes=PROCESSES, file_bytes=FILE_BYTES
    )
    usr = Path("/usr")
    links: list[str] = []
    for name in ("lib", "lib64", "bin", "sbin"):
        if (usr / name).exists():
            links += ["--symlink", f"usr/{name}", f"/{name}"]
    return [
        binary,
        "--unshare-all",  # ipc, pid, net, uts, cgroup, and a user namespace if it can
        "--unshare-user",  # which must be had: without it the sandbox is not made
        "--disable-userns",  # and no namespace of its own inside
        "--die-with-parent",
        "--new-session",  # no terminal to type into outside (TIOCSTI)
        "--cap-drop", "ALL",
        "--clearenv",
        "--setenv", "HOME", "/work",
        "--setenv", "PATH", "/usr/bin",
        "--setenv", "LANG", "C.UTF-8",
        "--hostname", "sandbox",
        "--ro-bind", "/usr", "/usr",
        *links,
        "--proc", "/proc",
        "--dev", "/dev",
        "--size", str(WORK_BYTES), "--tmpfs", "/work",
        "--tmpfs", "/tmp",
        "--chdir", "/work",
        PYTHON, "-I", "-S", "-c", starter,
    ]  # fmt: skip


async def _read(stream: asyncio.StreamReader, keep: int) -> tuple[bytes, bool]:
    """Everything the stream gives until it ends, of which the first `keep` bytes are kept:
    a child that prints without end must not fill the API's memory, nor block on a full pipe."""
    kept, cut = bytearray(), False
    while chunk := await stream.read(65536):
        room = keep - len(kept)
        if room > 0:
            kept += chunk[:room]
        cut = cut or len(chunk) > room
    return bytes(kept), cut


async def run(code: str, *, cpu: int = CPU_SECONDS, wall: float = WALL_SECONDS) -> Ran:
    """Runs `code` as a Python program in the sandbox and returns what it printed. Raises
    Unavailable when no sandbox can be made here."""
    binary = bwrap()
    if binary is None:
        raise Unavailable("bubblewrap is not installed")
    async with _TURN:
        started = time.monotonic()
        child = await asyncio.create_subprocess_exec(
            *_argv(binary, cpu),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={},
            start_new_session=True,
        )
        assert child.stdin and child.stdout and child.stderr
        reading = asyncio.gather(_read(child.stdout, KEEP_OUT), _read(child.stderr, KEEP_ERR))
        stopped: str | None = None
        try:
            async with asyncio.timeout(wall):
                try:
                    child.stdin.write(code.encode())
                    await child.stdin.drain()
                    child.stdin.close()
                except BrokenPipeError, ConnectionResetError:
                    pass  # it ended before it read the code
                (out, out_cut), (err, err_cut) = await reading
                status = await child.wait()
        except TimeoutError:
            stopped = "wall clock"
            child.kill()  # bubblewrap, and with it the sandbox's whole pid namespace
            await child.wait()
            reading.cancel()
            out, out_cut, err, err_cut, status = b"", False, b"", False, None
        except BaseException:
            child.kill()
            await child.wait()
            raise
    # bubblewrap passes on a child killed by a signal as 128 and the signal: the CPU limit
    # sends SIGXCPU and then SIGKILL.
    if status is not None and status - 128 in (signal.SIGXCPU, signal.SIGKILL):
        stopped, status = "cpu", None
    return Ran(
        out.decode("utf-8", "replace"),
        err.decode("utf-8", "replace"),
        status,
        stopped,
        out_cut or err_cut,
        time.monotonic() - started,
    )
