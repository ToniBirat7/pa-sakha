import asyncio
import logging
from collections import Counter
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import partial
from typing import Literal
from uuid import UUID

import httpx2
import opentelemetry.instrumentation.fastapi as otel_fastapi  # pyright: ignore[reportMissingTypeStubs]
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.sdk.trace.export import SpanExporter
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_api.auth import AuthProvider, KeysUnreachableError, create_provider
from pa_sakha_api.body_limit import LimitRequestBodySize
from pa_sakha_api.busy import TurnAwayWhenBusy, answer_what_passes
from pa_sakha_api.routes import (
    approvals,
    auth,
    chat,
    connectors,
    documents,
    dumps,
    events,
    inbox,
    legal,
    live,
    me,
    memory,
    onboarding,
    questions,
    rituals,
    talk,
    tasks,
    voice,
    webhooks,
)
from pa_sakha_api.tries import LinkTries
from pa_sakha_api.turns import Turns
from pa_sakha_api.web_session import CSRF_HEADER, CookieSealer
from pa_sakha_core import front, links, search
from pa_sakha_core.alerting import Alerts, ErrorsToAlerts, create_alerts
from pa_sakha_core.blobs import create_blob_store
from pa_sakha_core.chat import TurnResult
from pa_sakha_core.connectors.google import GoogleCalendar, HttpGoogleCalendar
from pa_sakha_core.db import undone
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import connections_taken, create_app_engine, create_sessionmaker
from pa_sakha_core.documents import BlobStore
from pa_sakha_core.front import Opener
from pa_sakha_core.keys import create_key_wrapper
from pa_sakha_core.links import LinkFetcher
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.search import LookUp
from pa_sakha_core.settings import Settings, caps_on, refuse_eval_routes
from pa_sakha_core.speaking import Speak, Stream, create_speaker, create_streamer
from pa_sakha_core.speech import Transcribe, create_transcriber
from pa_sakha_core.telemetry import configure_tracing


class Health(BaseModel):
    status: Literal["ok"]
    environment: str


def _google(settings: Settings, http: httpx2.AsyncClient) -> GoogleCalendar | None:
    """Our own OAuth client (ADR 0012), when configured; otherwise the calendar is off."""
    if settings.google_client_id is None or settings.google_client_secret is None:
        return None
    secret = settings.google_client_secret.get_secret_value()
    return HttpGoogleCalendar(settings.google_client_id, secret, http)


# Whose error-level records alert. The server's own logger is the only one that records an
# unhandled error in a route; its line for that is fixed, and the lines it builds from values
# are about starting and stopping the process, before any person's request.
ALERTING_LOGGERS = ("pa_sakha_api", "pa_sakha_core", "uvicorn.error")
LINK_TRIES, LINK_WINDOW_S = 20, 600.0  # links one person may try in ten minutes
READY_S = 2.0  # how long `/ready` waits on the database, inside the balancer's 5 s


def create_app(
    settings: Settings | None = None,
    *,
    sessions: async_sessionmaker[AsyncSession] | None = None,
    keyring: Keyring | None = None,
    provider: AuthProvider | None = None,
    span_exporter: SpanExporter | None = None,
    runtime: LlmRuntime | None = None,
    run_workflows: bool = True,
    google: GoogleCalendar | None = None,
    alerts: Alerts | None = None,
    blobs: BlobStore | None = None,
    fetch_link: LinkFetcher | None = None,
    transcribe: Transcribe | None = None,
    speak: Speak | None = None,
    stream_speech: Stream | None = None,
    open_front: Opener | None = None,
    look_up: LookUp | None = None,
) -> FastAPI:
    """The API. Tests inject sessions, keyring, provider, runtime and a span exporter;
    otherwise they come from settings. `run_workflows=False` skips DBOS (brain dumps need it)."""
    settings = settings or Settings()
    refuse_eval_routes(settings)
    tracer_provider = configure_tracing(settings, span_exporter)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app.state.settings = settings
        app.state.keyring = keyring or Keyring(create_key_wrapper(settings))
        app.state.cookies = CookieSealer(settings)
        app.state.blobs = blobs or create_blob_store(settings)
        # What a person deletes is noted outside the database.
        kept_before = undone.keep_in(app.state.blobs)
        app.state.fetch_link = fetch_link or links.fetch
        # Tries, kept or not, per user in this process; the daily cap on what is kept is in
        # the route.
        app.state.link_tries = LinkTries(LINK_TRIES, LINK_WINDOW_S)
        http = httpx2.AsyncClient(timeout=10)
        app.state.google = google or _google(settings, http)
        app.state.alerts = alerts or create_alerts(settings, http)
        to_a_person = ErrorsToAlerts(app.state.alerts)
        for name in ALERTING_LOGGERS:
            logging.getLogger(name).addHandler(to_a_person)
        if sessions is None:
            engine = create_app_engine(settings)
            app.state.sessions = create_sessionmaker(engine)
        else:
            engine = None
            app.state.sessions = sessions
        app.state.provider = provider or create_provider(settings, app.state.sessions)
        llm = runtime
        if llm is None:
            registry = load_registry(settings.model_registry)
            if not caps_on(settings):
                registry = registry.uncapped()
            router = Router(registry, settings, provider_builder(settings))
            llm = LlmRuntime(router, app.state.sessions, tracer_provider, app.state.keyring)
        app.state.runtime = llm
        app.state.transcribe = transcribe or create_transcriber(llm.registry, settings, http)
        app.state.speak = speak or create_speaker(llm.registry, settings, http)
        app.state.stream_speech = stream_speech or create_streamer(llm.registry, settings, http)
        app.state.turns = Turns()
        app.state.live_sockets = Counter[UUID]()  # open per person (routes/live.py)
        # Talk through the Live front (routes/talk.py): its fronts, each turn's voice waiting
        # for its player, and the sessions open per person.
        app.state.fronts = front.fronts(llm.registry, settings)
        app.state.searchers = search.searchers(llm.registry, settings)
        app.state.look_up = look_up or search.search
        llm.research = search.Researcher(
            app.state.searchers, app.state.look_up, fetch=app.state.fetch_link
        )
        app.state.open_front = open_front or partial(
            front.open_session, api_version=settings.gemini_live_api_version
        )
        app.state.talk_audio = {}
        app.state.talks = Counter[UUID]()
        app.state.talking = {}  # each person's open Talk sessions (`talk.tell_talks`)
        app.state.front_rests = {}  # key: when it may be tried again (routes/talk.py)
        if run_workflows:

            async def land(user_id: UUID, result: TurnResult, said: str) -> None:
                # A queued task's result reaches the person's open Talk sessions here.
                out = await chat.turn_out(app.state.sessions, app.state.keyring, user_id, result)
                await talk.land_in_talks(app.state, user_id, out, said)

            deps = workflows.Deps(
                llm,
                app.state.sessions,
                app.state.keyring,
                app.state.provider,
                app.state.google,
                settings.google_calendar_webhook,
                app.state.blobs,
                app.state.alerts,
                land,
            )
            await workflows.start(settings, deps)
        try:
            yield
        finally:
            await app.state.turns.finish()  # a turn whose client left still stores its reply
            if run_workflows:
                await workflows.stop()
            await http.aclose()
            undone.keep_in(kept_before)  # an app started inside another leaves it its store
            for name in ALERTING_LOGGERS:
                logging.getLogger(name).removeHandler(to_a_person)
            if engine is not None:
                await engine.dispose()
            if tracer_provider is not None:
                tracer_provider.shutdown()  # flush the last spans

    # Reachable from the internet (ADR 0039): no interactive docs or schema for strangers;
    # `pnpm generate:api` reads the schema from the app object, not over HTTP.
    shown = not settings.public
    app = FastAPI(
        title="pa-sakha API",
        version="0.0.0",
        lifespan=lifespan,
        docs_url="/docs" if shown else None,
        redoc_url="/redoc" if shown else None,
        openapi_url="/openapi.json" if shown else None,
    )
    app.add_middleware(
        TurnAwayWhenBusy,
        most=settings.database_pool_size + settings.database_pool_overflow,
        wait_s=settings.database_busy_wait_s,
    )
    answer_what_passes(app, KeysUnreachableError)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["authorization", "content-type", CSRF_HEADER],
    )
    app.add_middleware(LimitRequestBodySize)

    @app.get("/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]
        """Liveness: the process answers. Cheap, and never touches the database."""
        return Health(status="ok", environment=settings.environment)

    @app.get("/ready", responses={503: {"description": "Not ready to take traffic"}})
    async def ready() -> Health:  # pyright: ignore[reportUnusedFunction]
        """Readiness: the database answers and, where workflows run, they run and this process
        still holds its lock. Every connection taken is busy, not broken: it answers ready then
        without waiting for one, or a burst would take a healthy task out of the balancer."""
        most = settings.database_pool_size + settings.database_pool_overflow
        if connections_taken(app.state.sessions) < most:
            try:
                async with asyncio.timeout(READY_S), app.state.sessions() as db:
                    await db.execute(text("SELECT 1"))
            except Exception as exc:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database") from exc
        if run_workflows and not workflows.running():
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "workflows")
        return Health(status="ok", environment=settings.environment)

    if tracer_provider is not None:
        otel_fastapi.FastAPIInstrumentor.instrument_app(
            app, tracer_provider=tracer_provider, excluded_urls="health"
        )
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(legal.router)
    app.include_router(events.router)
    app.include_router(dumps.router)
    app.include_router(memory.router)
    app.include_router(approvals.router)
    app.include_router(chat.router)
    app.include_router(questions.router)
    app.include_router(inbox.router)
    app.include_router(rituals.router)
    app.include_router(onboarding.router)
    app.include_router(webhooks.router)
    app.include_router(connectors.router)
    app.include_router(documents.router)
    app.include_router(voice.router)
    app.include_router(live.router)
    app.include_router(talk.router)
    app.include_router(tasks.router)
    return app
