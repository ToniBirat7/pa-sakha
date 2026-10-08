"""How a stand-in model (tests, the e2e server, eval oracles) answers an agent: through the
agent's output tool, or as JSON text when the agent asks for a structured answer
(`NativeOutput`, the dump sorting since X11). Never used by the app's own routes."""

import json
from typing import Any

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo


def asked(info: AgentInfo) -> dict[str, Any]:
    """The JSON schema of the answer the agent wants."""
    if info.output_tools:
        return info.output_tools[0].parameters_json_schema
    wanted = info.model_request_parameters.output_object
    assert wanted is not None, "the agent asks for neither a tool call nor a structured answer"
    return wanted.json_schema


def answer(info: AgentInfo, output: dict[str, Any], model_name: str | None = None) -> ModelResponse:
    if info.output_tools:
        return ModelResponse(
            [ToolCallPart(info.output_tools[0].name, output)], model_name=model_name
        )
    return ModelResponse([TextPart(json.dumps(output, ensure_ascii=False))], model_name=model_name)
