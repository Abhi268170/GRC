"""Question cards: the help shown with a question, and each requirement as the card states it.

Revision ID: 3b8d6f1e9a47
Revises: 1d0630937e43
Create Date: 2026-11-26 14:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = '3b8d6f1e9a47'
down_revision: str | None = '1d0630937e43'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('question', sa.Column('help', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('question_requirement', sa.Column('statement', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('question_requirement', 'statement')
    op.drop_column('question', 'help')
