"""Metadata-only tracing (ADR 0020): plain OpenTelemetry, allowlisted attributes, no content.

Content in traces would be a plaintext copy outside the user's key, escaping crypto-shred
(ADR 0017) and ZDR routing (ADR 0009). Instrumentation runs with content capture off, and the
exporter keeps only approved attribute keys, so a new or changed instrumentation fails closed.
"""

from collections.abc import Sequence

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Link, Status
from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings

from pa_sakha_core.settings import Settings

ALLOWED_KEYS = frozenset(
    {
        "gen_ai.operation.name",
        "gen_ai.provider.name",
        "gen_ai.system",
        "gen_ai.request.model",
        "gen_ai.response.model",
        "gen_ai.response.finish_reasons",
        "gen_ai.agent.name",
        "gen_ai.tool.name",
        "operation.cost",
        "error.type",
        "http.request.method",
        "http.method",  # older HTTP semconv names, still emitted by the FastAPI instrumentation
        "http.route",
        "http.response.status_code",
        "http.status_code",
        "pa_sakha.subject",  # Random telemetry subject, never the user row id.
        "pa_sakha.requested_tier",  # Tier requested before budget adjustment.
        "pa_sakha.budget_state",  # Budget band at the start of the run.
        "pa_sakha.intimate",  # Whether the run needs an intimate route.
        "pa_sakha.registry_version",  # Model registry version used for the run.
        "pa_sakha.tier",  # Effective tier after budget adjustment.
        "pa_sakha.debug_capture_id",  # Id of a consented debug capture.
        "pa_sakha.calls",  # Number of billed model calls in the run.
        "pa_sakha.cost_usd",  # Total billed model cost in USD.
        "pa_sakha.fallback",  # Whether any call used a fallback route.
        "pa_sakha.zdr",  # Whether every call used a ZDR route.
        # Signals for the improvement loops (replan step 3.1), each a category, flag or number:
        "pa_sakha.report_reason",  # A reported reply's reason, one of `REPORT_REASONS`.
        "pa_sakha.approval_refused",  # Whether the person refused the action on a card.
        "pa_sakha.heard_share",  # Share of a spoken reply heard before it was cut, 0 to 1.
        "pa_sakha.barge_in",  # Times in a Talk session the person spoke over Sakha.
    }
)
# Numeric token counts.
ALLOWED_PREFIXES = ("gen_ai.usage.", "gen_ai.aggregated_usage.")


def is_allowed(key: str) -> bool:
    return key in ALLOWED_KEYS or key.startswith(ALLOWED_PREFIXES)


def redact(span: ReadableSpan) -> ReadableSpan:
    """A copy with approved attributes only; exceptions keep their type, never the message."""
    attributes = {k: v for k, v in (span.attributes or {}).items() if is_allowed(k)}
    events = [
        Event(
            "exception",
            {"exception.type": str(e.attributes.get("exception.type", ""))},
            e.timestamp,
        )
        for e in span.events
        if e.name == "exception" and e.attributes
    ]
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=attributes,
        events=events,
        links=[Link(link.context) for link in span.links],
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class AllowlistSpanExporter(SpanExporter):
    def __init__(self, inner: SpanExporter) -> None:
        self._inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._inner.export([redact(span) for span in spans])

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._inner.force_flush(timeout_millis)


def _headers(settings: Settings) -> dict[str, str]:
    raw = settings.otlp_headers.get_secret_value() if settings.otlp_headers else ""
    pairs = (item.split("=", 1) for item in raw.split(",") if "=" in item)
    return {key.strip(): value.strip() for key, value in pairs}


def configure_tracing(
    settings: Settings, exporter: SpanExporter | None = None
) -> TracerProvider | None:
    """Tracer provider exporting allowlisted spans, or None when no endpoint is configured.

    Tests pass an in-memory exporter; spans then export synchronously.
    """
    if exporter is None and not settings.otlp_endpoint:
        return None
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.service_name,
                "deployment.environment.name": settings.environment,
            }
        )
    )
    if exporter is None:
        endpoint = f"{settings.otlp_endpoint.rstrip('/')}/v1/traces"  # pyright: ignore[reportOptionalMemberAccess]
        otlp = OTLPSpanExporter(endpoint=endpoint, headers=_headers(settings))
        provider.add_span_processor(BatchSpanProcessor(AllowlistSpanExporter(otlp)))
    else:
        provider.add_span_processor(SimpleSpanProcessor(AllowlistSpanExporter(exporter)))
    instrument_agents(provider)
    return provider


def instrument_agents(provider: TracerProvider) -> None:
    """Pydantic AI spans with content capture off: the first of two layers, before the allowlist."""
    Agent.instrument_all(
        InstrumentationSettings(
            tracer_provider=provider,
            include_content=False,
            include_binary_content=False,
            include_model_request_parameters=False,
            version=5,
        )
    )
