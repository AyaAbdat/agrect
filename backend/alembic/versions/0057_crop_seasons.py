"""seasons by harvest year: per-crop season starts, crop plans moved by date (D-142)

- farm_crop_season: the day each crop's season starts, set by the farmer.
- Crop-plan weeks start on Sunday (D-140): every week row and its change log move back
  one day; every plan then covers its whole season (missing weeks added empty).
- Stored seasons move to the season their dates fall in (the user's choice "move by date").
  No farm has a start set yet, so every crop uses the default, 1 September: a crop-plan week
  goes to the season of its middle day (Wednesday), merging into an existing plan of that
  season when there is one; a block season goes to the season of its start date.

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-31 00:30:00.000000

"""

import uuid
from datetime import date, timedelta

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | None = None
depends_on: str | None = None

_FIELDS = ("stage_code", "irrigation_mm", "n_kg_ha", "p_kg_ha", "k_kg_ha", "treatments", "notes")


def _label(day: date) -> int:
    """Season (the year it ends) of ``day`` with the default 1 September start."""
    return day.year + 1 if day >= date(day.year, 9, 1) else day.year


def _filled(row: sa.Row) -> int:
    return sum(1 for field in _FIELDS if getattr(row, field) is not None)


def upgrade() -> None:
    op.create_table(
        "farm_crop_season",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "farm_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("farm.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "crop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crop.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_month", sa.SmallInteger(), nullable=False),
        sa.Column("start_day", sa.SmallInteger(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("farm_id", "crop_id"),
        sa.CheckConstraint("start_month BETWEEN 1 AND 12", name="month_valid"),
        sa.CheckConstraint("start_day BETWEEN 1 AND 31", name="day_valid"),
    )
    op.create_index("ix_farm_crop_season_farm_id", "farm_crop_season", ["farm_id"])

    bind = op.get_bind()
    # Sunday weeks: Monday keys move back one day.
    bind.execute(sa.text("UPDATE crop_plan_week SET week_start = week_start - 1"))
    bind.execute(
        sa.text(
            "UPDATE plan_change SET week_start = week_start - 1 "
            "WHERE plan_kind = 'crop' AND week_start IS NOT NULL"
        )
    )

    plans = bind.execute(
        sa.text("SELECT id, farm_id, block_id, season_year FROM crop_plan ORDER BY season_year")
    ).all()
    by_key = {(row.block_id, row.season_year): row.id for row in plans}
    for plan in plans:
        weeks = bind.execute(
            sa.text(
                "SELECT id, week_start, stage_code, irrigation_mm, n_kg_ha, p_kg_ha, k_kg_ha, "
                "treatments, notes FROM crop_plan_week WHERE plan_id = :p"
            ),
            {"p": plan.id},
        ).all()
        for week in weeks:
            label = _label(week.week_start + timedelta(days=3))
            if label == plan.season_year:
                continue
            target = by_key.get((plan.block_id, label))
            if target is None:
                target = uuid.uuid4()
                bind.execute(
                    sa.text(
                        "INSERT INTO crop_plan (id, farm_id, block_id, season_year, version) "
                        "VALUES (:id, :f, :b, :y, 1)"
                    ),
                    {"id": target, "f": plan.farm_id, "b": plan.block_id, "y": label},
                )
                by_key[(plan.block_id, label)] = target
            clash = bind.execute(
                sa.text(
                    "SELECT id, stage_code, irrigation_mm, n_kg_ha, p_kg_ha, k_kg_ha, treatments, "
                    "notes FROM crop_plan_week WHERE plan_id = :t AND week_start = :w"
                ),
                {"t": target, "w": week.week_start},
            ).first()
            if clash is not None:
                # The same week in both plans: keep the row with more planned values.
                if _filled(week) <= _filled(clash):
                    bind.execute(
                        sa.text("DELETE FROM crop_plan_week WHERE id = :id"), {"id": week.id}
                    )
                    continue
                bind.execute(sa.text("DELETE FROM crop_plan_week WHERE id = :id"), {"id": clash.id})
            bind.execute(
                sa.text("UPDATE crop_plan_week SET plan_id = :t WHERE id = :id"),
                {"t": target, "id": week.id},
            )
            bind.execute(
                sa.text(
                    "UPDATE plan_change SET plan_id = :t WHERE plan_kind = 'crop' "
                    "AND plan_id = :p AND week_start = :w"
                ),
                {"t": target, "p": plan.id, "w": week.week_start},
            )
    # Each moved plan covers its whole season, as a new plan does: missing weeks are added empty.
    for (_block, label), plan_id in by_key.items():
        first = date(label - 1, 9, 1)
        last = date(label, 8, 31)
        week = first - timedelta(days=(first.weekday() + 1) % 7)
        if week + timedelta(days=3) < first:
            week += timedelta(days=7)  # a week goes to the season of its Wednesday
        have = {
            row.week_start
            for row in bind.execute(
                sa.text("SELECT week_start FROM crop_plan_week WHERE plan_id = :p"), {"p": plan_id}
            ).all()
        }
        if not have:
            continue  # an empty plan is removed below
        while week + timedelta(days=3) <= last:
            if week not in have:
                bind.execute(
                    sa.text(
                        "INSERT INTO crop_plan_week (id, plan_id, week_start) VALUES (:id, :p, :w)"
                    ),
                    {"id": uuid.uuid4(), "p": plan_id, "w": week},
                )
            week += timedelta(days=7)
    # A plan left with no week, no target yield and no change of its own goes.
    bind.execute(
        sa.text(
            "DELETE FROM crop_plan p WHERE NOT EXISTS "
            "(SELECT 1 FROM crop_plan_week w WHERE w.plan_id = p.id) "
            "AND p.target_yield_kg_ha IS NULL AND NOT EXISTS "
            "(SELECT 1 FROM plan_change c WHERE c.plan_kind = 'crop' AND c.plan_id = p.id)"
        )
    )

    seasons = bind.execute(
        sa.text(
            "SELECT id, block_id, year, start_date FROM block_season "
            "WHERE start_date IS NOT NULL ORDER BY start_date"
        )
    ).all()
    taken = {
        (row.block_id, row.year)
        for row in bind.execute(sa.text("SELECT block_id, year FROM block_season")).all()
    }
    for season in seasons:
        label = _label(season.start_date)
        if label == season.year or (season.block_id, label) in taken:
            continue  # already right, or another season holds that label: keep as it was
        taken.discard((season.block_id, season.year))
        taken.add((season.block_id, label))
        bind.execute(
            sa.text("UPDATE block_season SET year = :y WHERE id = :id"),
            {"y": label, "id": season.id},
        )


def downgrade() -> None:
    # Seasons stay where they moved; weeks go back to Monday keys.
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE crop_plan_week SET week_start = week_start + 1"))
    bind.execute(
        sa.text(
            "UPDATE plan_change SET week_start = week_start + 1 "
            "WHERE plan_kind = 'crop' AND week_start IS NOT NULL"
        )
    )
    op.drop_index("ix_farm_crop_season_farm_id", table_name="farm_crop_season")
    op.drop_table("farm_crop_season")
