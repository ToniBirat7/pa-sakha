"""Run the pilot bot: `python -m pa_sakha_pilot` (long polling plus the ritual scheduler)."""

import asyncio
import logging

import httpx2

from pa_sakha_core.alerting import ErrorsToAlerts, create_alerts
from pa_sakha_core.blobs import create_blob_store
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
from pa_sakha_core.keys import create_key_wrapper
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings, refuse_eval_routes
from pa_sakha_core.telemetry import configure_tracing
from pa_sakha_pilot.bot import PilotBot
from pa_sakha_pilot.settings import PilotSettings
from pa_sakha_pilot.telegram import BotApiClient, TelegramError

log = logging.getLogger("pa_sakha_pilot")
POLL_SECONDS = 50
TICK_SECONDS = 60


async def poll(bot: PilotBot, client: BotApiClient) -> None:
    offset: int | None = None
    while True:
        try:
            updates = await client.get_updates(offset, POLL_SECONDS)
        except TelegramError as exc:
            log.warning("polling failed: %s", exc)
            await asyncio.sleep(5)
            continue
        for update in updates:
            offset = update.update_id + 1
            try:
                await bot.handle(update)
            except Exception as exc:  # one bad update must not stop the bot
                # Type only: messages and SQL parameters stay out of the logs.
                log.error("update %s failed: %s", update.update_id, type(exc).__name__)


async def schedule(bot: PilotBot) -> None:
    while True:
        try:
            if sent := await bot.send_due_prompts():
                log.info("sent %d ritual prompts", sent)
        except Exception as exc:
            log.error("ritual tick failed: %s", type(exc).__name__)
        await asyncio.sleep(TICK_SECONDS)


async def main() -> None:
    settings = Settings()
    refuse_eval_routes(settings)
    if settings.service_name == "pa-sakha-api":
        settings = settings.model_copy(update={"service_name": "pa-sakha-pilot"})
    pilot = PilotSettings()
    if pilot.telegram_bot_token is None:
        raise SystemExit(
            "PA_SAKHA_PILOT_TELEGRAM_BOT_TOKEN is not set (create a bot with @BotFather)"
        )
    http = httpx2.AsyncClient(timeout=10)
    logging.getLogger("pa_sakha_pilot").addHandler(ErrorsToAlerts(create_alerts(settings, http)))
    engine = create_app_engine(settings)
    sessions = create_sessionmaker(engine)
    tracer_provider = configure_tracing(settings)
    router = Router(load_registry(settings.model_registry), settings, provider_builder(settings))
    client = BotApiClient(pilot.telegram_bot_token.get_secret_value(), api_base=pilot.api_base)
    bot = PilotBot(
        sessions=sessions,
        keyring=Keyring(create_key_wrapper(settings)),
        runtime=LlmRuntime(router, sessions, tracer_provider),
        telegram=client,
        settings=pilot,
        blobs=create_blob_store(settings),
    )
    try:
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(poll(bot, client))
            tasks.create_task(schedule(bot))
    finally:
        await client.close()
        await http.aclose()
        await engine.dispose()
        if tracer_provider is not None:
            tracer_provider.shutdown()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx2 logs full request URLs at INFO, and Telegram URLs contain the bot token.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    asyncio.run(main())
