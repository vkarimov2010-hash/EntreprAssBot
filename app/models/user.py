from datetime import datetime
from sqlalchemy import Boolean, Column, String, BigInteger, DateTime

from app.core.database import Base


class User(Base):
    """Telegram users."""

    __tablename__ = "users"

    telegram_id = Column(BigInteger, primary_key=True)
    full_name = Column(String(255), nullable=True)
    username = Column(String(100), nullable=True)
    consent_given = Column(Boolean, default=False, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
