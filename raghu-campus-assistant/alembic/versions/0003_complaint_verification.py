"""Add verification fields to complaints table.

Revision ID: 0003_complaint_verification
Revises: 0002_complaints_and_notices
Create Date: 2026-12-22
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_complaint_verification"
down_revision: Union[str, None] = "0002_complaints_and_notices"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("complaints") as batch_op:
        batch_op.add_column(
            sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="anonymous_genuine")
        )
        batch_op.add_column(sa.Column("verified_email_masked", sa.String(length=120), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("complaints") as batch_op:
        batch_op.drop_column("verified_email_masked")
        batch_op.drop_column("verification_status")
