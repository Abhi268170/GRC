"""Question cards without follow-ups: the help and statements come with the assessment's question,
and the columns of the two-card version are dropped.

Revision ID: 9c2e5a7d4f18
Revises: 7e1b4c9a2d63
Create Date: 2026-11-26 14:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = '9c2e5a7d4f18'
down_revision: str | None = '7e1b4c9a2d63'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('question', sa.Column('help', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('question_requirement', sa.Column('statement', sa.Text(), nullable=True))
    op.drop_column('run_question', 'options')
    op.drop_column('run_question', 'help')
    # `response.selected` held a list of ticked statements; it now holds {requirement id: level}.
    op.execute("UPDATE response SET selected = NULL WHERE jsonb_typeof(selected) = 'array'")


def downgrade() -> None:
    op.add_column('run_question', sa.Column('help', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('run_question', sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.drop_column('question_requirement', 'statement')
    op.drop_column('question', 'help')
