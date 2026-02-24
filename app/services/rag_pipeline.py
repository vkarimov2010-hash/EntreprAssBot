"""RAG pipeline: search + LLM generation."""

import logging
from typing import List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, Conversation, Setting
from app.services.qdrant_client import search_similar
from app.services.llm_client import generate_response

logger = logging.getLogger(__name__)

NO_ANSWER_MESSAGE = (
    "К сожалению, я не нашёл информации по вашему запросу. "
    "Попробуйте переформулировать вопрос или обратитесь в отдел экономики: {phone}"
)


async def process_query(
    user_id: int,
    query: str,
    db: Session,
) -> tuple[str, List[dict]]:
    """
    Process user query: search Qdrant, generate response, save to DB.
    Returns (response_text, document_refs).
    document_refs: list of {doc_id, title, number} for source links.
    """
    settings = get_settings()

    # 1. Search similar chunks
    chunks = search_similar(query, limit=5, score_threshold=0.5)

    # Support phone: from DB override or config
    support_phone_row = db.query(Setting).filter(Setting.key == "support_phone").first()
    support_phone = (support_phone_row.value if support_phone_row and support_phone_row.value else None) or settings.SUPPORT_PHONE

    if not chunks:
        response = NO_ANSWER_MESSAGE.format(phone=support_phone)
        # Save to conversations
        conv = Conversation(
            user_id=user_id,
            query=query,
            response=response,
            documents_used=[],
        )
        db.add(conv)
        db.commit()
        return response, []

    # 2. Get document metadata for source links
    doc_ids = list({c["doc_id"] for c in chunks if c.get("doc_id")})
    try:
        doc_uuids = [UUID(d) for d in doc_ids]
    except (ValueError, TypeError):
        doc_uuids = []
    docs = db.query(Document).filter(Document.id.in_(doc_uuids)).all() if doc_uuids else []
    doc_map = {str(d.id): d for d in docs}

    # 3. Generate response via LLM (system prompt from DB)
    system_prompt_row = db.query(Setting).filter(Setting.key == "system_prompt").first()
    system_prompt = system_prompt_row.value if system_prompt_row and system_prompt_row.value else None
    response = await generate_response(query, chunks, system_prompt=system_prompt)

    # 4. Build document refs for response
    doc_refs = []
    for c in chunks:
        doc_id = c.get("doc_id")
        if doc_id and doc_id not in [r.get("doc_id") for r in doc_refs]:
            doc = doc_map.get(str(doc_id))
            if doc:
                ref = {
                    "doc_id": str(doc_id),
                    "title": doc.title,
                    "number": doc.number or "",
                }
                doc_refs.append(ref)

    # 5. Save to conversations
    conv = Conversation(
        user_id=user_id,
        query=query,
        response=response,
        documents_used=[{"doc_id": r["doc_id"], "title": r["title"], "number": r["number"]} for r in doc_refs],
    )
    db.add(conv)
    db.commit()

    return response, doc_refs
