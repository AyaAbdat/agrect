"""Farm and block plan-vs-actual scores over the last 8 complete weeks (D-116)."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import visible_blocks_clause
from app.modules.farms.models import Farm
from app.modules.plans.models import CropPlan, CropPlanWeek
from app.modules.plans.service import _actuals
from app.modules.registry.models import Block, BlockStatus
from app.modules.scores import calc
from app.modules.scores.schemas import BlockScoreOut, ScoreParts, ScoresOut, WeekScoreOut
from app.modules.soilwater.models import WaterBalanceDaily


def _parts(water: Decimal | None, soil: Decimal | None, crop: Decimal | None) -> dict:
    score = calc.mean([water, soil, crop])
    return {
        "score": calc.quantize(score),
        "water": calc.quantize(water),
        "soil": calc.quantize(soil),
        "crop": calc.quantize(crop),
        "band": calc.band(None if score is None else calc.quantize(score)),
    }


def farm_scores(db: Session, farm: Farm) -> ScoresOut:
    today = datetime.now(UTC).astimezone(ZoneInfo(farm.timezone)).date()
    weeks = calc.weeks_before(today)
    first, last_day = weeks[0], weeks[-1] + timedelta(days=6)
    blocks = list(
        db.scalars(
            select(Block)
            .where(
                Block.farm_id == farm.id,
                Block.status != BlockStatus.archived,
                visible_blocks_clause(Block.id),
            )
            .order_by(Block.name)
        ).all()
    )
    # per block, per week: (water, soil, crop)
    per_week: dict[date, list[tuple[tuple, Decimal | None]]] = defaultdict(list)
    block_rows: list[BlockScoreOut] = []
    for block in blocks:
        area = block.net_area_ha or block.gross_area_ha
        plans: dict[date, calc.WeekPlan] = {
            row.week_start: calc.WeekPlan(
                week=row.week_start,
                irrigation_mm=row.irrigation_mm,
                n=row.n_kg_ha,
                p=row.p_kg_ha,
                k=row.k_kg_ha,
            )
            for row in db.scalars(
                select(CropPlanWeek)
                .join(CropPlan, CropPlan.id == CropPlanWeek.plan_id)
                .where(
                    CropPlan.block_id == block.id,
                    CropPlanWeek.week_start >= first,
                    CropPlanWeek.week_start <= weeks[-1],
                )
            ).all()
        }
        actual_rows = _actuals(db, block, weeks, today.year) if plans else {}
        statuses: dict[date, list[str]] = defaultdict(list)
        for day, status in db.execute(
            select(WaterBalanceDaily.date, WaterBalanceDaily.status).where(
                WaterBalanceDaily.block_id == block.id,
                WaterBalanceDaily.is_forecast.is_(False),
                WaterBalanceDaily.date >= first,
                WaterBalanceDaily.date <= last_day,
            )
        ).all():
            statuses[day - timedelta(days=(day.weekday() + 1) % 7)].append(str(status.value))
        water_weeks, crop_weeks, all_status = [], [], []
        for week in weeks:
            plan = plans.get(week)
            water = crop = None
            if plan is not None:
                got = actual_rows[week]
                actual = calc.WeekActual(
                    irrigation_mm=got.irrigation_mm, n=got.n_kg_ha, p=got.p_kg_ha, k=got.k_kg_ha
                )
                water = calc.water_week(plan, actual)
                crop = calc.crop_week(plan, actual)
            soil = calc.soil_share(statuses.get(week, []))
            water_weeks.append(water)
            crop_weeks.append(crop)
            all_status.extend(statuses.get(week, []))
            per_week[week].append(((water, soil, crop), area))
        block_rows.append(
            BlockScoreOut(
                block_id=block.id,
                name=block.name,
                area_ha=area,
                has_plan=bool(plans),
                **_parts(
                    calc.mean(water_weeks), calc.soil_share(all_status), calc.mean(crop_weeks)
                ),
            )
        )

    def farm_part(items: list[tuple[Decimal | None, Decimal | None]]) -> Decimal | None:
        return calc.weighted(items)

    farm = ScoreParts(
        **_parts(
            farm_part([(b.water, b.area_ha) for b in block_rows]),
            farm_part([(b.soil, b.area_ha) for b in block_rows]),
            farm_part([(b.crop, b.area_ha) for b in block_rows]),
        )
    )
    week_rows = [
        WeekScoreOut(
            week_start=week,
            **_parts(
                farm_part([(parts[0], area) for parts, area in per_week[week]]),
                farm_part([(parts[1], area) for parts, area in per_week[week]]),
                farm_part([(parts[2], area) for parts, area in per_week[week]]),
            ),
        )
        for week in weeks
    ]
    return ScoresOut(
        today=today,
        from_week=first,
        to_week=weeks[-1],
        farm=farm,
        blocks=block_rows,
        weeks=week_rows,
    )
