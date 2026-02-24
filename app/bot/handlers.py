"""Telegram bot message handlers."""

import logging
from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.chat_action import ChatActionSender
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import User
from app.services.rag_pipeline import process_query

logger = logging.getLogger(__name__)

router = Router()

# Кнопки
BTN_START = "Старт"
BTN_CONSENT_YES = "Согласен"
BTN_CONSENT_NO = "Не согласен"

CONSENT_MESSAGE = """Для работы бота необходимо ваше согласие на обработку персональных данных.

Мы обрабатываем ваш Telegram ID, имя пользователя и текст сообщений исключительно для предоставления консультаций по вопросам предпринимательской деятельности.

Нажимая «Согласен», вы подтверждаете согласие на обработку персональных данных."""

CONSENT_DECLINED = """Без согласия на обработку персональных данных бот не может обрабатывать ваши запросы.

Если передумаете — нажмите кнопку «Старт» и дайте согласие."""


def _get_help_message() -> str:
    phone = get_settings().SUPPORT_PHONE
    return f"""Контакты поддержки:
Отдел экономики: {phone}

Если бот не нашёл ответ на ваш вопрос, обратитесь напрямую."""


START_MESSAGE = """Здравствуйте! Я — помощник предпринимателей города Октябрьский.

Задайте мне вопрос о грантах, постановлениях, регламентах и других документах. Я постараюсь найти ответ в базе документов и дать ссылку на источник.

Просто напишите ваш вопрос."""


def _keyboard_consent() -> ReplyKeyboardMarkup:
    """Клавиатура для согласия."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_CONSENT_YES), KeyboardButton(text=BTN_CONSENT_NO)],
        ],
        resize_keyboard=True,
    )


def _keyboard_start() -> ReplyKeyboardMarkup:
    """Клавиатура с кнопкой Старт."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_START)]],
        resize_keyboard=True,
    )


def _get_or_create_user(db: Session, telegram_id: int, full_name: str, username: str) -> User:
    """Получить или создать пользователя."""
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        user = User(
            telegram_id=telegram_id,
            full_name=full_name or "",
            username=username or "",
            consent_given=False,
        )
        db.add(user)
        db.commit()
    return user


@router.message(F.text.in_(["/start", BTN_START]))
async def cmd_start(message: Message):
    """Обработка /start и кнопки Старт."""
    db = SessionLocal()
    try:
        user = _get_or_create_user(
            db, message.from_user.id, message.from_user.full_name or "", message.from_user.username or ""
        )
        if user.consent_given:
            await message.answer(START_MESSAGE, reply_markup=_keyboard_start())
        else:
            await message.answer(CONSENT_MESSAGE, reply_markup=_keyboard_consent())
    finally:
        db.close()


@router.message(F.text == BTN_CONSENT_YES)
async def cmd_consent_yes(message: Message):
    """Пользователь дал согласие."""
    db = SessionLocal()
    try:
        user = _get_or_create_user(
            db, message.from_user.id, message.from_user.full_name or "", message.from_user.username or ""
        )
        user.consent_given = True
        db.commit()
        await message.answer(START_MESSAGE, reply_markup=_keyboard_start())
    finally:
        db.close()


@router.message(F.text == BTN_CONSENT_NO)
async def cmd_consent_no(message: Message):
    """Пользователь отказался от согласия."""
    await message.answer(CONSENT_DECLINED, reply_markup=_keyboard_start())


@router.message(F.text == "/help")
async def cmd_help(message: Message):
    await message.answer(_get_help_message())


@router.message(F.text)
async def handle_text(message: Message):
    """Handle any text message - send to RAG pipeline."""
    query = message.text.strip()
    if not query:
        return

    db: Session = SessionLocal()
    status_msg = None
    try:
        user = _get_or_create_user(
            db, message.from_user.id, message.from_user.full_name or "", message.from_user.username or ""
        )
        if not user.consent_given:
            await message.answer(CONSENT_MESSAGE, reply_markup=_keyboard_consent())
            return

        # Мгновенная обратная связь: пользователь видит, что бот не завис
        status_msg = await message.answer("⏳ Обрабатываю ваш запрос...")

        async with ChatActionSender.typing(
            bot=message.bot,
            chat_id=message.chat.id,
            interval=4,
            initial_sleep=0,
        ):
            response, doc_refs = await process_query(
                user_id=message.from_user.id,
                query=query,
                db=db,
            )

        # Add document sources to response
        if doc_refs:
            source_lines = ["\n\nИсточники:"]
            for ref in doc_refs:
                title = ref.get("title", "Документ")
                number = ref.get("number", "")
                if number:
                    source_lines.append(f"• {title} (№{number})")
                else:
                    source_lines.append(f"• {title}")
            response += "\n".join(source_lines)

        # Удаляем статус и отправляем ответ
        try:
            await status_msg.delete()
        except Exception:
            pass
        await message.answer(response)
    except Exception as e:
        logger.exception("Error processing query: %s", e)
        if status_msg:
            try:
                await status_msg.delete()
            except Exception:
                pass
        phone = get_settings().SUPPORT_PHONE
        await message.answer(
            f"Произошла ошибка при обработке запроса. Попробуйте позже или обратитесь в отдел экономики: {phone}"
        )
    finally:
        db.close()
