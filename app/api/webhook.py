"""Telegram webhook handler."""

import logging
from fastapi import APIRouter, Request, Response
from aiogram import Bot, Dispatcher, types
from aiogram.types import Update

from app.core.config import get_settings
from app.bot.handlers import router as bot_router

logger = logging.getLogger(__name__)

router = APIRouter(tags=["webhook"])

# Bot and dispatcher are initialized in main.py
_bot: Bot | None = None
_dp: Dispatcher | None = None


def init_bot():
    """Initialize bot and dispatcher. Called from main.py."""
    global _bot, _dp
    settings = get_settings()
    if not settings.BOT_TOKEN:
        logger.warning("BOT_TOKEN not set, webhook disabled")
        return
    _bot = Bot(token=settings.BOT_TOKEN)
    _dp = Dispatcher()
    _dp.include_router(bot_router)


def get_bot_and_dp():
    """Return (bot, dp) for polling mode. None if not initialized."""
    return _bot, _dp


@router.post("/webhook")
async def webhook(request: Request) -> Response:
    """Handle incoming Telegram updates."""
    if _dp is None or _bot is None:
        return Response(status_code=503, content="Bot not initialized")

    try:
        body = await request.json()
        update = Update.model_validate(body)
        await _dp.feed_update(bot=_bot, update=update)
        return Response(status_code=200)
    except Exception as e:
        logger.exception("Webhook error: %s", e)
        return Response(status_code=500, content=str(e))
