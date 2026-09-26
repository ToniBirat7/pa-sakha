from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import AuthProvider, create_provider
from pa_sakha_api.routes import auth, events, me
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
from pa_sakha_core.keys import create_key_wrapper
from pa_sakha_core.settings import Settings


class Health(BaseModel):
    status: Literal["ok"]
    environment: str


def create_app(
    settings: Settings | None = None,
    *,
    sessions: async_sessionmaker[AsyncSession] | None = None,
    keyring: Keyring | None = None,
    provider: AuthProvider | None = None,
) -> FastAPI:
    """The API. Tests inject sessions, keyring and provider; otherwise they come from settings."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app.state.settings = settings
        app.state.provider = provider or create_provider(settings)
        app.state.keyring = keyring or Keyring(create_key_wrapper(settings))
        if sessions is not None:
            app.state.sessions = sessions
            yield
            return
        engine = create_app_engine(settings)
        app.state.sessions = create_sessionmaker(engine)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="pa-sakha API", version="0.0.0", lifespan=lifespan)

    @app.get("/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]
        return Health(status="ok", environment=settings.environment)

    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(events.router)
    return app
