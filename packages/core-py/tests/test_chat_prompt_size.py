"""The part of every chat request that does not change from turn to turn, held under a set size
(report 45, section 2). Groq's free tier takes 8,000 tokens a minute, and on 2026-11-03 this
part was 72 percent of a 6,300 token request: a tool or an instruction added carelessly pushes
every turn of every person toward a 413, so it grows only in a change that raises the limit."""

import json
from uuid import UUID

from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.quarantine import Quarantine
from pa_sakha_core.agent.refs import Refs
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.chat import (
    ASKED_FOR,
    INSTRUCTIONS,
    LIGHT_TOOLS,
    ChatReply,
    _agent_tools,  # pyright: ignore[reportPrivateUsage]
    more_tools,
)
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.questions import ask_tool

Sessions = async_sessionmaker[AsyncSession]

# Characters of instructions, tool names, descriptions and schemas (compact JSON) and the reply's
# schema: 15,791 for 17 tools on 2026-11-03 (report 45 counted 17,236 as serialised on the wire).
# Raise it only with the reason, in the change that needs it. 2026-11-07: the `read_page` tool
# (step 2.4 of the evening replan), its schema naming the seven areas: 16,550 for 18 tools.
# The same day, `research` (step 4.0) and its instruction paragraph: 17,340 for 19 tools;
# then `read_link` (step 4.0c) and its sentence: 17,792 for 20 tools. 2026-11-08: the rule that
# a correction the person states is stored and not asked about, with its phrasings in three
# scripts (`correct` 8 of 12 to 12 of 12 on the chat model, progress log item 64): 18,173.
# The same day, that asked what it is Sakha says its name, with its spelling in Devanagari
# (`identity` 19 of 23 to 23 of 23, progress log item 69): 18,242. Then that asked to be
# interviewed, Sakha puts the first question as a card (`interview-me` from prose to a card in
# both scripts, item 70): 18,377. Then the four optional ids shown nullable, as their types are,
# since Groq refused gpt-oss's null for a bare string and a hard turn that fell back to it
# failed whole (progress log item 78): 18,501.
FIXED_CHARS = 18_600


async def test_the_fixed_part_of_a_chat_request_stays_under_its_limit(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = UUID(int=1)
    tools = [
        *user_tools(sessions, keyring, user, "Asia/Kathmandu"),
        ask_tool(sessions, keyring, user),
    ]
    guard = Guard(tools, sessions, keyring, user, Session(tools=frozenset(t.name for t in tools)))
    sent: dict[str, int] = {}

    def capture(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        defined = [*info.function_tools, *info.output_tools]
        sent["tools"] = len(info.function_tools)
        sent["chars"] = sum(
            len(t.name) + len(t.description or "") + len(json.dumps(t.parameters_json_schema))
            for t in defined
        )
        reply = info.output_tools[0]
        return ModelResponse(
            parts=[
                TextPart(""),
                ToolCallPart(reply.name, {"reply": "ok", "risk": "none", "cited": []}),
            ]
        )

    agent = Agent(
        FunctionModel(capture),
        deps_type=type(None),
        output_type=ChatReply,
        instructions=INSTRUCTIONS,
        tools=_agent_tools(guard, tools, Quarantine(), [], Refs()),
    )
    await agent.run("hi")
    total = len(INSTRUCTIONS) + sent["chars"]
    assert sent["tools"] == len(tools)
    assert total <= FIXED_CHARS, (
        f"instructions, {sent['tools']} tools and the reply schema are {total} characters"
    )


# A hard turn's tools (`chat.LIGHT_TOOLS` and `more_tools`), held under their own size: 12,253
# characters with the instructions on 2026-11-08 against 18,377 with every tool, about 1,500
# tokens less a request, so two of its requests come near the minute of a Groq model that keeps
# nothing (hardening backlog M1).
LIGHT_CHARS = 12_400


async def test_a_hard_turn_is_shown_the_light_tools_and_asks_for_the_rest(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)  # the guard audits the call it lets run
    tools = [
        *user_tools(sessions, keyring, user, "Asia/Kathmandu"),
        ask_tool(sessions, keyring, user),
    ]
    hidden = frozenset(t.name for t in tools if t.name not in LIGHT_TOOLS)
    wanted: set[str] = set()
    tools.append(more_tools(hidden, wanted))
    guard = Guard(tools, sessions, keyring, user, Session(tools=frozenset(t.name for t in tools)))
    seen: list[list[str]] = []
    sizes: list[int] = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        seen.append(sorted(t.name for t in info.function_tools))
        defined = [*info.function_tools, *info.output_tools]
        sizes.append(
            sum(
                len(t.name) + len(t.description or "") + len(json.dumps(t.parameters_json_schema))
                for t in defined
            )
        )
        if len(seen) == 1:
            return ModelResponse(parts=[ToolCallPart("more_tools", {"names": ["add_goal"]})])
        reply = info.output_tools[0]
        return ModelResponse(
            parts=[ToolCallPart(reply.name, {"reply": "ok", "risk": "none", "cited": []})]
        )

    agent = Agent(
        FunctionModel(respond),
        deps_type=type(None),
        output_type=ChatReply,
        instructions=INSTRUCTIONS,
        tools=_agent_tools(guard, tools, Quarantine(), [], Refs(), hidden=hidden, wanted=wanted),
    )
    await agent.run("Since my divorce I keep forgetting things. Add a goal: sleep by ten.")
    assert seen[0] == sorted({*LIGHT_TOOLS, "more_tools"})
    assert seen[1] == sorted({*LIGHT_TOOLS, "more_tools", "add_goal"})
    total = len(INSTRUCTIONS) + sizes[0]
    assert total <= LIGHT_CHARS, f"a hard turn's fixed part is {total} characters"
    # Every tool it may ask for is named by what it is for.
    assert hidden <= set(ASKED_FOR)
    # The new tool reads and changes nothing; its schema is a reviewed change.
    more = next(t for t in tools if t.name == "more_tools")
    assert (more.tier, more.sinks) == ("read", frozenset({"none"}))
    assert more.schema_hash == "969bd4c28335afea"
