"""add_exclusion_zones

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17 21:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel.sql.sqltypes

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "exclusion_zones" not in existing_tables:
        op.create_table(
            "exclusion_zones",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("name", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
            sa.Column("latitude", sa.Float(), nullable=False),
            sa.Column("longitude", sa.Float(), nullable=False),
            sa.Column(
                "radius_meters",
                sa.Float(),
                nullable=False,
                server_default=sa.text("600.0"),
            ),
            sa.Column(
                "anchor_place_id",
                sqlmodel.sql.sqltypes.AutoString(),
                nullable=False,
            ),
            sa.Column(
                "created_at",
                sqlmodel.sql.sqltypes.UTCDateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column(
                "updated_at",
                sqlmodel.sql.sqltypes.UTCDateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.ForeignKeyConstraint(["anchor_place_id"], ["places.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("name", name="uq_exclusion_zones_name"),
            sa.UniqueConstraint(
                "anchor_place_id", name="uq_exclusion_zones_anchor_place_id"
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "exclusion_zones" in existing_tables:
        op.drop_table("exclusion_zones")
