"""The part of a chat request that is the same every turn, held under ceilings (report 45, order
step 3): the instructions, the tool definitions and the reply's schema are about 70 percent of a
turn's tokens, and Groq's free minute holds one such request (report 45 section 2). A new tool,
a longer description or another rule shows its cost here, in review, before it costs every turn.

Counted in characters, not tokens: tiktoken fetches its encoding over the network on first use,
and the providers' tokenizers differ anyway (about 3.5 characters a token on this text, report
45 section 2). Raise a ceiling only in a reviewed change that says what the characters buy."""

import json
from datetime import UTC, datetime

from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 3, 6, 0, tzinfo=UTC)

# Measured 2026-11-03 at b6d90b7, with about 5 percent above each for small edits. The tools are
# counted as compact JSON without a provider's wrapping, so below report 45's 12,964 "as sent";
# add_item, remember_fact and add_goal are 1,631, 1,622 and 1,529 of them (I3).
INSTRUCTIONS = 3_800  # 3,627
TOOLS = 11_550  # 11,002 for 17 tools
TOOL_COUNT = 17
REPLY_SCHEMA = 575  # 545


def _sent(tool: ToolDefinition) -> int:
    """A tool as a provider is sent it: its name, description and parameters' schema."""
    schema = json.dumps(tool.parameters_json_schema, separators=(",", ":"))
    return len(tool.name) + len(tool.description or "") + len(schema)


async def test_the_fixed_part_of_a_chat_request_stays_under_its_ceilings(
    sessions: Sessions, keyring: Keyring
) -> None:
    seen: dict[str, object] = {}

    def model(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            if info.function_tools:  # the chat request, not the quarantined reader's
                seen["instructions"] = next(
                    m.instructions for m in messages if isinstance(m, ModelRequest)
                )
                seen["tools"] = list(info.function_tools)
                seen["reply"] = info.output_tools[0]
            parts = [ToolCallPart(info.output_tools[0].name, {"reply": "Rent first."})]
            return ModelResponse(parts=parts, model_name=endpoint.model)

        return FunctionModel(respond, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, model), sessions)
    user = await create_account(sessions, keyring)
    await take_turn(
        runtime, sessions, keyring, user, "What first today?", "Asia/Kathmandu", now=NOW
    )

    instructions = str(seen["instructions"] or "")
    tools: list[ToolDefinition] = seen["tools"]  # pyright: ignore[reportAssignmentType]
    reply: ToolDefinition = seen["reply"]  # pyright: ignore[reportAssignmentType]
    sizes = {t.name: _sent(t) for t in tools}
    costly = ", ".join(f"{n} {c}" for n, c in sorted(sizes.items(), key=lambda s: -s[1])[:5])
    assert len(instructions) <= INSTRUCTIONS, f"instructions are {len(instructions)} characters"
    assert len(tools) <= TOOL_COUNT, f"{len(tools)} tools: {sorted(sizes)}"
    assert sum(sizes.values()) <= TOOLS, f"tools are {sum(sizes.values())}; largest: {costly}"
    assert _sent(reply) <= REPLY_SCHEMA, f"the reply's schema is {_sent(reply)} characters"
