"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api.admin_routes import router as admin_router
from app.api.bot_routes import router as bot_router
from app.api.webhook import router as webhook_router, init_bot, get_bot_and_dp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

_polling_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init bot, set webhook or start polling. Shutdown: cleanup."""
    global _polling_task
    settings = get_settings()
    init_bot()
    bot, dp = get_bot_and_dp()

    if settings.BOT_TOKEN and settings.WEBHOOK_URL:
        # Webhook mode
        from aiogram import Bot
        bot_instance = Bot(token=settings.BOT_TOKEN)
        try:
            url = settings.WEBHOOK_URL.rstrip("/")
            if not url.endswith("webhook"):
                url = f"{url}/webhook"
            await bot_instance.set_webhook(url)
            logger.info("Webhook set: %s", url)
        except Exception as e:
            logger.warning("Could not set webhook: %s", e)
        await bot_instance.session.close()
    elif bot and dp:
        # Polling mode (no ngrok/tunnel needed)
        try:
            await bot.delete_webhook()
        except Exception:
            pass
        _polling_task = asyncio.create_task(
            dp.start_polling(
                bot,
                handle_signals=False,
                close_bot_session=False,
            )
        )
        logger.info("Bot started in polling mode (no webhook URL needed)")

    yield

    # Shutdown
    if _polling_task is not None:
        if dp:
            await dp.stop_polling()
        try:
            await asyncio.wait_for(_polling_task, timeout=5.0)
        except asyncio.TimeoutError:
            _polling_task.cancel()
        _polling_task = None
        logger.info("Polling stopped")

    if settings.BOT_TOKEN and bot:
        try:
            await bot.delete_webhook()
        except Exception:
            pass
        try:
            await bot.session.close()
        except Exception:
            pass


app = FastAPI(
    title="Entrepreneur Bot API",
    description="API for the Entrepreneur Assistant Telegram bot",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_router)
app.include_router(bot_router)
app.include_router(webhook_router)


@app.get("/health")
def health():
    return {"status": "ok"}
