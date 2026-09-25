from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from pa_sakha_core.settings import Settings


class Health(BaseModel):
    status: Literal["ok"]
    environment: str


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="pa-sakha API", version="0.0.0")

    @app.get("/health")
    def health() -> Health:  # pyright: ignore[reportUnusedFunction]
        return Health(status="ok", environment=settings.environment)

    return app
