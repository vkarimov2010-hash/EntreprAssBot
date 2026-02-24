"""Add settings table for sysadmin config

Revision ID: 004
Revises: 003
Create Date: 2026-02-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "settings",
        sa.Column("key", sa.String(100), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("key"),
    )
    # Default system prompt
    conn = op.get_bind()
    default_prompt = (
        "Ты — официальный помощник предпринимателей города Октябрьский. "
        "Отвечай вежливо, по-деловому, только на русском языке. "
        "Используй ТОЛЬКО информацию из документов ниже. "
        "Если в документах нет точного ответа, скажи, что информации нет."
    )
    conn.execute(sa.text("INSERT INTO settings (key, value) VALUES ('system_prompt', :val)"), {"val": default_prompt})
    conn.execute(
        sa.text("INSERT INTO settings (key, value) VALUES ('support_phone', :val)"),
        {"val": "+7 (34767) 5-00-00"},
    )


def downgrade() -> None:
    op.drop_table("settings")
