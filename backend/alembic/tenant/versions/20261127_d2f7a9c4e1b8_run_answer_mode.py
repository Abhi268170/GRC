"""A run is answered either with question cards or in the chat with the AI guide.

Revision ID: d2f7a9c4e1b8
Revises: b4a6c8e0d2f5
Create Date: 2026-11-27 10:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = 'd2f7a9c4e1b8'
down_revision: str | None = 'b4a6c8e0d2f5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('assessment_run', sa.Column('answer_mode', sa.String(length=16), server_default='cards', nullable=False))
    op.create_check_constraint(op.f('ck_assessment_run_answer_mode'), 'assessment_run', "answer_mode IN ('cards', 'chat')")


def downgrade() -> None:
    op.drop_constraint(op.f('ck_assessment_run_answer_mode'), 'assessment_run', type_='check')
    op.drop_column('assessment_run', 'answer_mode')
