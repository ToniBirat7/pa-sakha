import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from pydantic import SecretStr
from pydantic_ai import Agent

from pa_sakha_core.settings import Settings
from pa_sakha_core.telemetry import configure_tracing

CANARY = "CANARY-otlp-wire"


class _Collector(BaseHTTPRequestHandler):
    received: ClassVar[list[tuple[str, dict[str, str], bytes]]] = []

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.received.append((self.path, dict(self.headers), body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        del format, args


@pytest.fixture
def collector() -> Iterator[str]:
    _Collector.received.clear()
    server = HTTPServer(("127.0.0.1", 0), _Collector)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_spans_reach_an_otlp_endpoint_with_auth_and_without_content(collector: str) -> None:
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        otlp_endpoint=collector,
        otlp_headers=SecretStr("Authorization=write-token-123"),
    )
    provider = configure_tracing(settings)
    assert provider is not None
    try:
        with provider.get_tracer("test").start_as_current_span("pa_sakha.turn") as span:
            span.set_attributes({"pa_sakha.tier": "fast", "gen_ai.input.messages": CANARY})
        assert provider.force_flush()
    finally:
        Agent.instrument_all(False)
        provider.shutdown()

    [(path, headers, body)] = _Collector.received
    assert path == "/v1/traces"
    assert headers["Authorization"] == "write-token-123"
    assert CANARY.encode() not in body
    request = ExportTraceServiceRequest.FromString(body)
    [span] = request.resource_spans[0].scope_spans[0].spans
    assert span.name == "pa_sakha.turn"
    assert {a.key for a in span.attributes} == {"pa_sakha.tier"}
    resource = {a.key: a.value.string_value for a in request.resource_spans[0].resource.attributes}
    assert resource["service.name"] == "pa-sakha-api"
