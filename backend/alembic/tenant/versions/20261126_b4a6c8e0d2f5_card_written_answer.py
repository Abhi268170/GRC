"""Question cards answered in writing only: the per-requirement statements and the picked options are gone.

Revision ID: b4a6c8e0d2f5
Revises: 9c2e5a7d4f18
Create Date: 2026-11-26 16:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = 'b4a6c8e0d2f5'
down_revision: str | None = '9c2e5a7d4f18'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column('question_requirement', 'statement')
    op.drop_column('response', 'selected')


def downgrade() -> None:
    op.add_column('response', sa.Column('selected', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('question_requirement', sa.Column('statement', sa.Text(), nullable=True))
