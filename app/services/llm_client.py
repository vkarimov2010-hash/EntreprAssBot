"""LLM client for YandexGPT with mock fallback."""

import logging
from typing import List, Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

YANDEXGPT_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
DEFAULT_SYSTEM_PROMPT = """Ты — официальный помощник предпринимателей города Октябрьский.
Отвечай вежливо, по-деловому, только на русском языке.
Используй ТОЛЬКО информацию из документов ниже.
Если в документах нет точного ответа, скажи, что информации нет."""


def _build_prompt(query: str, chunks: List[dict], system_prompt: str = DEFAULT_SYSTEM_PROMPT) -> str:
    """Build prompt with document context."""
    doc_parts = []
    for i, c in enumerate(chunks, 1):
        doc_id = c.get("doc_id", "?")
        content = c.get("content", "")
        doc_parts.append(f"{i}. [Документ {doc_id}] {content}")

    docs_text = "\n\n".join(doc_parts)
    return f"""{system_prompt}

Документы:
{docs_text}

Вопрос: {query}

Ответ:"""


def _mock_response(query: str, chunks: List[dict]) -> str:
    """Generate mock response when API key is not configured."""
    if not chunks:
        return ""
    # Simple concatenation of relevant chunks as fallback
    parts = [c.get("content", "")[:500] for c in chunks[:3]]
    summary = "\n\n".join(parts)
    return f"На основе предоставленных документов:\n\n{summary}\n\n[Это mock-ответ. Настройте YANDEXGPT_API_KEY для полноценной работы.]"


async def generate_response(
    query: str,
    chunks: List[dict],
    system_prompt: Optional[str] = None,
) -> str:
    """
    Call YandexGPT or return mock response.
    chunks: list of dicts with doc_id, content.
    system_prompt: override from DB, or None for default.
    """
    settings = get_settings()
    prompt_text = system_prompt or DEFAULT_SYSTEM_PROMPT
    if not settings.YANDEXGPT_API_KEY or not settings.YANDEXGPT_FOLDER_ID:
        logger.warning("YandexGPT not configured, using mock response")
        return _mock_response(query, chunks)

    prompt = _build_prompt(query, chunks, prompt_text)

    headers = {
        "Authorization": f"Api-Key {settings.YANDEXGPT_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "modelUri": f"gpt://{settings.YANDEXGPT_FOLDER_ID}/yandexgpt-lite/latest",
        "completionOptions": {
            "stream": False,
            "temperature": 0.3,
            "maxTokens": 1000,
        },
        "messages": [
            {"role": "system", "text": prompt_text},
            {"role": "user", "text": f"Документы:\n\n{chr(10).join(c.get('content', '') for c in chunks)}\n\nВопрос: {query}"},
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(YANDEXGPT_URL, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            result = data.get("result", {}).get("alternatives", [{}])[0].get("message", {}).get("text", "")
            return result.strip() if result else _mock_response(query, chunks)
    except Exception as e:
        logger.exception("YandexGPT API error: %s", e)
        return _mock_response(query, chunks)
