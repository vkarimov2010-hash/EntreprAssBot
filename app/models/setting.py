"""Key-value settings for sysadmin config."""

from sqlalchemy import Column, String, Text

from app.core.database import Base


class Setting(Base):
    """Key-value settings (prompts, etc.)."""

    __tablename__ = "settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=True)
