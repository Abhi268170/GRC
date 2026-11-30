"""Question cards answered in writing only: the per-requirement statements are gone.

Revision ID: 5d1f8b3c7e92
Revises: 3b8d6f1e9a47
Create Date: 2026-11-26 16:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '5d1f8b3c7e92'
down_revision: str | None = '3b8d6f1e9a47'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column('question_requirement', 'statement')


def downgrade() -> None:
    op.add_column('question_requirement', sa.Column('statement', sa.Text(), nullable=True))
