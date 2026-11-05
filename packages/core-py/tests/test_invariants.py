"""Rules of the project that were only written down (report 29, section 4). Each test reads
the source, so that code breaking a rule fails here and not in a review.

What these cannot see: a rule broken through a name they do not look for. They hold the door
that is there today, and a new door is added to the list on purpose."""

import ast
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PYTHON = (
    ROOT / "packages/core-py/src/pa_sakha_core",
    ROOT / "services/api/src/pa_sakha_api",
    ROOT / "services/pilot-bot/src/pa_sakha_pilot",
)
CLIENTS = (
    ROOT / "apps/web/src",
    ROOT / "apps/web/index.html",
    ROOT / "apps/mobile/src",
    ROOT / "apps/desktop/src",
    ROOT / "apps/desktop/src-tauri/src",
    ROOT / "packages/ui/src",
)


def _modules() -> Iterator[tuple[str, ast.Module]]:
    for package in PYTHON:
        for path in sorted(package.rglob("*.py")):
            yield str(path.relative_to(ROOT)), ast.parse(path.read_text())


def _calls(tree: ast.Module) -> Iterator[ast.Call]:
    return (node for node in ast.walk(tree) if isinstance(node, ast.Call))


def test_only_the_chat_gives_an_agent_tools_and_only_the_guard_runs_one() -> None:
    """Every tool call goes through `Guard` (policy, approvals, audit). An agent given tools
    anywhere else, or a tool run anywhere else, would act without any of the three."""
    with_tools: set[str] = set()
    runs: set[str] = set()
    for name, tree in _modules():
        for call in _calls(tree):
            keywords = {k.arg for k in call.keywords}
            if isinstance(call.func, ast.Name) and call.func.id == "Agent":
                if keywords & {"tools", "toolsets", "builtin_tools"}:
                    with_tools.add(name)
            target = call.func
            if (
                isinstance(target, ast.Attribute)
                and target.attr == "run"
                and isinstance(target.value, ast.Name)
                and target.value.id == "tool"
            ):
                runs.add(name)
    assert with_tools == {"packages/core-py/src/pa_sakha_core/chat.py"}
    assert runs == {"packages/core-py/src/pa_sakha_core/agent/guard.py"}
    # And the tools the chat hands over are the guarded ones, built in one place.
    chat = (PYTHON[0] / "chat.py").read_text()
    assert "tools=_agent_tools(guard, tools, quarantine, approvals, refs, ran)" in chat


HTTP_CLIENTS = {
    "packages/core-py/src/pa_sakha_core/front.py",  # Gemini Live, Google's fixed address
    "packages/core-py/src/pa_sakha_core/memory/embed.py",  # Gemini's embeddings, a fixed address
    "packages/core-py/src/pa_sakha_core/links.py",  # a link the person gave: checked addresses
    "packages/core-py/src/pa_sakha_core/search.py",  # Google's search, its fixed address
    "packages/core-py/src/pa_sakha_core/llm/router.py",  # model providers
    "services/api/src/pa_sakha_api/app.py",  # Google's API, fixed addresses
    "services/pilot-bot/src/pa_sakha_pilot/__main__.py",  # Pushover's API, for the alerts
    "services/pilot-bot/src/pa_sakha_pilot/telegram.py",  # Telegram's API
}
OTHER_HTTP = {"requests", "aiohttp", "urllib3", "httpx", "pycurl"}


def test_an_http_client_is_built_only_where_the_address_is_ours_or_checked() -> None:
    """A link the person gives is fetched only by `links.fetch` (public addresses, redirects
    checked by hand). A client built anywhere else is a way to an address nobody checked."""
    built: set[str] = set()
    imported: set[str] = set()
    for name, tree in _modules():
        for call in _calls(tree):
            target = call.func
            if isinstance(target, ast.Attribute) and target.attr in ("AsyncClient", "Client"):
                built.add(name)
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(n.split(".")[0] in OTHER_HTTP or n == "urllib.request" for n in names):
                imported.add(name)
    assert built == HTTP_CLIENTS
    assert imported == set()


def test_the_api_process_never_loads_the_picture_library() -> None:
    """A picture is decoded in a limited child process (`picture.clean_safely`, A-48); the
    API must never import Pillow itself, also not through something it imports."""
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, pa_sakha_api.app, pa_sakha_api.workflows;"
            "print(sorted(m for m in sys.modules if m.split('.')[0] == 'PIL'))",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert done.stdout.strip() == "[]"


# A reader of someone else's bytes, and the one door to it: the call that runs it in a child
# process with a CPU and memory limit. The reader itself is called only in its own module.
READERS = {"webpage": "read", "wordtext": "read", "picture": "clean"}


def test_a_page_a_word_file_and_a_picture_are_read_only_through_their_child_process() -> None:
    """Fetched HTML, a Word file and a picture are parsed in a limited child (`read_safely`,
    `clean_safely`): a file made to cost minutes or gigabytes must not do so in the API
    process (report 29, T4 and G8)."""
    direct: list[str] = []
    for name, tree in _modules():
        own = Path(name).stem
        imported = {
            alias.asname or alias.name: node.module.rsplit(".", 1)[-1]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
            for alias in node.names
            if node.module.rsplit(".", 1)[-1] in READERS
        }
        for call in _calls(tree):
            func = call.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                module, called = func.value.id, func.attr
            elif isinstance(func, ast.Name) and func.id in imported:
                module, called = imported[func.id], func.id
            else:
                continue
            if module != own and READERS.get(module) == called:
                direct.append(f"{name}:{call.lineno} {module}.{called}")
    assert direct == []


BANNED = re.compile(
    r"therap|counsel+ing|counsel+or|\btreatment|zero[- ]knowledge|digital clone", re.IGNORECASE
)
# Where the words stand for a reason: the lists that recognise health talk, and the model's
# instructions, which say what Sakha is not. Each is a count, so a new use fails.
ALLOWED = {
    "packages/core-py/src/pa_sakha_core/safety.py": 2,
    "packages/core-py/src/pa_sakha_core/chat.py": 1,
    "packages/core-py/src/pa_sakha_core/front.py": 1,  # "never a therapist", as chat's persona
    "services/pilot-bot/src/pa_sakha_pilot/texts.py": 1,
    "services/pilot-bot/src/pa_sakha_pilot/reply.py": 1,
}


def test_copy_never_uses_the_words_the_product_must_not_claim() -> None:
    """ADR 0009 and 0011: nothing a person reads says therapy, counselling, treatment,
    "zero-knowledge" or "digital clone"."""
    found: dict[str, int] = {}
    files = [path for package in PYTHON for path in package.rglob("*.py")]
    for place in CLIENTS:
        files += [place] if place.is_file() else [p for p in place.rglob("*") if p.is_file()]
    for path in files:
        if path.suffix not in (".py", ".ts", ".tsx", ".rs", ".html", ".css", ".json"):
            continue
        lines = [line for line in path.read_text().splitlines() if BANNED.search(line)]
        if lines:
            found[str(path.relative_to(ROOT))] = len(lines)
    assert found == ALLOWED


def test_workflow_records_can_hold_only_ids_and_counts() -> None:
    """DBOS stores a workflow's inputs, outputs and errors unsealed (report 29, T9). The scan
    of what it stored runs after one workflow; this holds the shape of all of them: a
    workflow or a step takes strings (ids, days, zones) and the scheduler's own two
    arguments, returns only strings, numbers, flags and lists of them, and an error that
    leaves a step carries the error's type and nothing it said."""
    source = (ROOT / "services/api/src/pa_sakha_api/workflows.py").read_text()
    plain = {"str", "int", "bool", "None", "list", "tuple"}
    recorded = 0
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.AsyncFunctionDef) and any(
            ast.unparse(d).startswith("DBOS.") for d in node.decorator_list
        ):
            recorded += 1
            taken = [ast.unparse(a.annotation) for a in node.args.args if a.annotation]
            assert len(taken) == len(node.args.args), node.name
            assert set(taken) <= {"str"} or taken == ["datetime", "object"], node.name
            assert node.returns is not None, node.name
            names = {n.id for n in ast.walk(node.returns) if isinstance(n, ast.Name)}
            names |= {str(n.value) for n in ast.walk(node.returns) if isinstance(n, ast.Constant)}
            assert names <= plain, f"{node.name} returns {ast.unparse(node.returns)}"
        if isinstance(node, ast.Raise) and node.exc is not None:
            raised = ast.unparse(node.exc)
            if raised.startswith("StepError("):
                assert raised == "StepError(type(exc).__name__)", raised
    assert recorded > 40
