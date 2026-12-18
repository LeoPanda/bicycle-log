"""v23_features_and_hardening

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17 18:20:00.000000

"""
import math
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel.sql.sqltypes

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_BASE_EXCLUSION_PLACE_NAMES = ("自宅", "瑞江ルミエール")
_EXCLUSION_RADIUS_METERS = 600.0

_NEW_INDEXES: tuple[tuple[str, str, list[str]], ...] = (
    ("ix_places_lat_lon", "places", ["latitude", "longitude"]),
    ("ix_stay_logs_activity_id", "stay_logs", ["activity_id"]),
    ("ix_stay_logs_place_id", "stay_logs", ["place_id"]),
    ("ix_activities_start_date", "activities", ["start_date"]),
    ("idx_activities_route_id", "activities", ["route_id"]),
    ("idx_sync_jobs_status_created_at", "sync_jobs", ["status", "created_at"]),
    ("idx_api_cache_expires_at", "api_cache", ["expires_at"]),
)


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return earth_radius_m * c


def _ensure_index(
    inspector: sa.Inspector,
    table_name: str,
    index_name: str,
    columns: list[str],
) -> None:
    if table_name not in inspector.get_table_names():
        return
    existing = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name not in existing:
        op.create_index(index_name, table_name, columns, unique=False)


def _drop_index_if_exists(
    inspector: sa.Inspector,
    table_name: str,
    index_name: str,
) -> None:
    if table_name not in inspector.get_table_names():
        return
    existing = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name in existing:
        op.drop_index(index_name, table_name=table_name)


def _backfill_stay_types(bind: sa.Connection) -> None:
    bind.execute(
        sa.text(
            """
            UPDATE stay_logs
            SET stay_type = CASE
                WHEN notes IS NOT NULL AND (
                    notes LIKE '%(スタート地点)%'
                    OR notes LIKE '%[スタート]%'
                    OR notes LIKE '%スタート%'
                ) THEN 'start'
                WHEN notes IS NOT NULL AND (
                    notes LIKE '%(ゴール地点)%'
                    OR notes LIKE '%[ゴール]%'
                    OR notes LIKE '%ゴール%'
                ) THEN 'end'
                ELSE 'stop'
            END
            """
        )
    )


def _backfill_exclusion_radius(bind: sa.Connection) -> None:
    """Fail-soft 600m exclusion backfill around base places ('自宅', '瑞江ルミエール').

    When 0 or 1 base place exists in the database, processes only found bases
    without raising an error.
    """
    base_stmt = sa.text(
        "SELECT id, latitude, longitude FROM places WHERE name IN :names"
    ).bindparams(sa.bindparam("names", expanding=True))
    base_places = bind.execute(base_stmt, {"names": list(_BASE_EXCLUSION_PLACE_NAMES)}).fetchall()
    if not base_places:
        return

    all_places = bind.execute(sa.text("SELECT id, latitude, longitude FROM places")).fetchall()
    excluded_ids: list[str] = []
    base_ids = {row[0] for row in base_places}

    for place_id, lat, lon in all_places:
        if place_id in base_ids:
            excluded_ids.append(place_id)
            continue
        if lat is None or lon is None:
            continue
        for _, base_lat, base_lon in base_places:
            if base_lat is None or base_lon is None:
                continue
            if _haversine_meters(float(lat), float(lon), float(base_lat), float(base_lon)) <= _EXCLUSION_RADIUS_METERS:
                excluded_ids.append(place_id)
                break

    if not excluded_ids:
        return

    update_stmt = sa.text(
        "UPDATE places SET exclude_from_analytics = 1 WHERE id IN :ids"
    ).bindparams(sa.bindparam("ids", expanding=True))
    chunk_size = 500
    for idx in range(0, len(excluded_ids), chunk_size):
        bind.execute(update_stmt, {"ids": excluded_ids[idx : idx + chunk_size]})


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "activity_elevation_profiles" not in existing_tables:
        op.create_table(
            "activity_elevation_profiles",
            sa.Column("activity_id", sa.Integer(), nullable=False),
            sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=sa.text("'ok'")),
            sa.Column("profile_json", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("min_elevation_m", sa.Float(), nullable=True),
            sa.Column("max_elevation_m", sa.Float(), nullable=True),
            sa.Column("max_grade_pct", sa.Float(), nullable=True),
            sa.Column("point_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("fetched_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(["activity_id"], ["activities.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("activity_id"),
        )

    if "activity_weather" not in existing_tables:
        op.create_table(
            "activity_weather",
            sa.Column("activity_id", sa.Integer(), nullable=False),
            sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=sa.text("'ok'")),
            sa.Column("latitude", sa.Float(), nullable=True),
            sa.Column("longitude", sa.Float(), nullable=True),
            sa.Column("weather_code", sa.Integer(), nullable=True),
            sa.Column("weather_label", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("temp_max_c", sa.Float(), nullable=True),
            sa.Column("temp_min_c", sa.Float(), nullable=True),
            sa.Column("humidity_max_pct", sa.Integer(), nullable=True),
            sa.Column("humidity_min_pct", sa.Integer(), nullable=True),
            sa.Column("wind_speed_max_ms", sa.Float(), nullable=True),
            sa.Column("wind_direction_max_deg", sa.Integer(), nullable=True),
            sa.Column("wind_speed_min_ms", sa.Float(), nullable=True),
            sa.Column("wind_direction_min_deg", sa.Integer(), nullable=True),
            sa.Column("provider", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=sa.text("'open-meteo'")),
            sa.Column("fetched_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(["activity_id"], ["activities.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("activity_id"),
        )

    if "sync_jobs" not in existing_tables:
        op.create_table(
            "sync_jobs",
            sa.Column("id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
            sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default=sa.text("'queued'")),
            sa.Column("after_ts", sa.Integer(), nullable=True),
            sa.Column("before_ts", sa.Integer(), nullable=True),
            sa.Column("total_items", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("processed_items", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("new_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("detected_stops", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("created_places", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("current_activity_name", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("error_message", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("started_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("finished_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.PrimaryKeyConstraint("id"),
        )

    if "oauth_tokens" not in existing_tables:
        op.create_table(
            "oauth_tokens",
            sa.Column("provider", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
            sa.Column("encrypted_refresh_token", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
            sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.PrimaryKeyConstraint("provider"),
        )

    place_columns = {col["name"] for col in inspector.get_columns("places")}
    if "exclude_from_analytics" not in place_columns:
        op.add_column(
            "places",
            sa.Column(
                "exclude_from_analytics",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            ),
        )
    if "exclusion_locked" not in place_columns:
        op.add_column(
            "places",
            sa.Column(
                "exclusion_locked",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            ),
        )

    stay_log_columns = {col["name"] for col in inspector.get_columns("stay_logs")}
    if "stay_type" not in stay_log_columns:
        op.add_column(
            "stay_logs",
            sa.Column(
                "stay_type",
                sqlmodel.sql.sqltypes.AutoString(),
                nullable=False,
                server_default=sa.text("'stop'"),
            ),
        )

    refreshed_inspector = sa.inspect(bind)
    for index_name, table_name, columns in _NEW_INDEXES:
        _ensure_index(refreshed_inspector, table_name, index_name, columns)

    _backfill_stay_types(bind)
    _backfill_exclusion_radius(bind)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for index_name, table_name, _ in reversed(_NEW_INDEXES):
        _drop_index_if_exists(inspector, table_name, index_name)

    stay_log_columns = {col["name"] for col in inspector.get_columns("stay_logs")}
    if "stay_type" in stay_log_columns:
        op.drop_column("stay_logs", "stay_type")

    place_columns = {col["name"] for col in inspector.get_columns("places")}
    if "exclusion_locked" in place_columns:
        op.drop_column("places", "exclusion_locked")
    if "exclude_from_analytics" in place_columns:
        op.drop_column("places", "exclude_from_analytics")

    existing_tables = set(inspector.get_table_names())
    for table_name in (
        "oauth_tokens",
        "sync_jobs",
        "activity_weather",
        "activity_elevation_profiles",
    ):
        if table_name in existing_tables:
            op.drop_table(table_name)
