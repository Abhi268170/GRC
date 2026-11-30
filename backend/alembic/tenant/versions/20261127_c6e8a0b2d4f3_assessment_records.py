"""Kinds of records an assessment asks for before a run starts (the documents card).

Revision ID: c6e8a0b2d4f3
Revises: d2f7a9c4e1b8
Create Date: 2026-11-27 11:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = 'c6e8a0b2d4f3'
down_revision: str | None = 'd2f7a9c4e1b8'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('assessment_version', sa.Column('records', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('assessment_version', 'records')
