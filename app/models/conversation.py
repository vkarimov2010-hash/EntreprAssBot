import uuid
from datetime import datetime
from sqlalchemy import Column, BigInteger, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.core.database import Base


class Conversation(Base):
    """Session and query history."""

    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(BigInteger, ForeignKey("users.telegram_id"), nullable=False)
    query = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    documents_used = Column(JSONB, nullable=True, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)
