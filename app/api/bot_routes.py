"""Bot API routes - internal endpoints for chat."""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.services.rag_pipeline import process_query

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatQueryRequest(BaseModel):
    user_id: int
    full_name: Optional[str] = None
    username: Optional[str] = None
    query: str


class ChatQueryResponse(BaseModel):
    response: str
    documents: List[dict]


@router.post("/query", response_model=ChatQueryResponse)
async def chat_query(
    body: ChatQueryRequest,
    db: Session = Depends(get_db),
):
    """
    Process user query and return RAG response.
    Creates/updates user if needed.
    """
    # Ensure user exists
    user = db.query(User).filter(User.telegram_id == body.user_id).first()
    if not user:
        user = User(
            telegram_id=body.user_id,
            full_name=body.full_name or "",
            username=body.username or "",
        )
        db.add(user)
        db.commit()
    elif body.full_name or body.username:
        user.full_name = body.full_name or user.full_name
        user.username = body.username or user.username
        db.commit()

    response, doc_refs = await process_query(body.user_id, body.query, db)

    return ChatQueryResponse(
        response=response,
        documents=doc_refs,
    )
