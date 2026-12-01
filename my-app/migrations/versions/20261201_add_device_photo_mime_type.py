"""Store uploaded device photo MIME types.

Revision ID: 20261201_photo_mime_type
Revises: 20261111_merge_heads, 686ff098b3e2
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa


revision = "20261201_photo_mime_type"
down_revision = ("20261111_merge_heads", "686ff098b3e2")
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "device_photos",
        sa.Column(
            "mime_type",
            sa.String(length=100),
            server_default="application/octet-stream",
            nullable=False,
        ),
    )


def downgrade():
    op.drop_column("device_photos", "mime_type")
