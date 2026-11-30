"""Question cards: the options a question offers, its help text, and the options a person picked.

Revision ID: 7e1b4c9a2d63
Revises: c3724ab3f860
Create Date: 2026-11-26 12:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = '7e1b4c9a2d63'
down_revision: str | None = 'c3724ab3f860'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('run_question', sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('run_question', sa.Column('help', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('response', sa.Column('selected', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('response', 'selected')
    op.drop_column('run_question', 'help')
    op.drop_column('run_question', 'options')
