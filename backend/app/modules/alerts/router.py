import uuid
from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response

from app.core.deps import CurrentFarm, CurrentUser, Db
from app.modules.alerts.models import AlertState
from app.modules.alerts.rules import (
    create_rule,
    delete_rule,
    list_parameters,
    list_rules,
    list_templates,
    update_rule,
)
from app.modules.alerts.schemas import (
    AlertCountOut,
    AlertListOut,
    AlertOut,
    AlertRuleIn,
    AlertRuleListOut,
    AlertRuleOut,
    AlertRulePatch,
    AlertSettingsIn,
    AlertSettingsOut,
    RuleParameterOut,
    RuleTemplateOut,
)
from app.modules.alerts.service import (
    acknowledge,
    count_alerts,
    get_settings,
    list_alerts,
    list_fired,
    put_settings,
)

farm_router = APIRouter(prefix="/farms/{farm_id}", tags=["alerts"])

IfMatch = Annotated[str | None, Header(alias="If-Match")]


@farm_router.get("/alerts", response_model=AlertListOut)
def get_alerts(
    farm: CurrentFarm,
    db: Db,
    state: Annotated[AlertState | None, Query()] = None,
    block_id: Annotated[uuid.UUID | None, Query()] = None,
) -> AlertListOut:
    return list_alerts(db, farm, state, block_id)


@farm_router.get("/alerts/count", response_model=AlertCountOut)
def get_alert_count(farm: CurrentFarm, db: Db) -> AlertCountOut:
    return count_alerts(db, farm)


@farm_router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def post_acknowledge(
    alert_id: uuid.UUID,
    farm: CurrentFarm,
    user: CurrentUser,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> AlertOut:
    saved = acknowledge(db, farm, user, alert_id, if_match)
    response.headers["ETag"] = str(saved.version)
    return saved


@farm_router.get("/alert-settings", response_model=AlertSettingsOut)
def get_alert_settings(farm: CurrentFarm, db: Db, response: Response) -> AlertSettingsOut:
    settings = get_settings(db, farm)
    response.headers["ETag"] = str(settings.version)
    return settings


@farm_router.put("/alert-settings", response_model=AlertSettingsOut)
def put_alert_settings(
    body: AlertSettingsIn,
    farm: CurrentFarm,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> AlertSettingsOut:
    saved = put_settings(db, farm, body, if_match)
    response.headers["ETag"] = str(saved.version)
    return saved


@farm_router.get("/alert-rules/parameters", response_model=list[RuleParameterOut])
def get_rule_parameters(_farm: CurrentFarm) -> list[RuleParameterOut]:
    return list_parameters()


@farm_router.get("/alert-rules/templates", response_model=list[RuleTemplateOut])
def get_rule_templates(_farm: CurrentFarm) -> list[RuleTemplateOut]:
    return list_templates()


@farm_router.get("/alert-rules/fired", response_model=AlertListOut)
def get_fired(
    farm: CurrentFarm,
    db: Db,
    date_from: Annotated[Date | None, Query(alias="from")] = None,
    date_to: Annotated[Date | None, Query(alias="to")] = None,
) -> AlertListOut:
    return list_fired(db, farm, date_from, date_to)


@farm_router.get("/alert-rules", response_model=AlertRuleListOut)
def get_rules(farm: CurrentFarm, db: Db) -> AlertRuleListOut:
    return list_rules(db, farm)


@farm_router.post("/alert-rules", response_model=AlertRuleOut, status_code=201)
def post_rule(
    body: AlertRuleIn, farm: CurrentFarm, user: CurrentUser, db: Db, response: Response
) -> AlertRuleOut:
    saved = create_rule(db, farm, user, body)
    response.headers["ETag"] = str(saved.version)
    return saved


@farm_router.patch("/alert-rules/{rule_id}", response_model=AlertRuleOut)
def patch_rule(
    rule_id: uuid.UUID,
    body: AlertRulePatch,
    farm: CurrentFarm,
    db: Db,
    response: Response,
    if_match: IfMatch = None,
) -> AlertRuleOut:
    saved = update_rule(db, farm, rule_id, body, if_match)
    response.headers["ETag"] = str(saved.version)
    return saved


@farm_router.delete("/alert-rules/{rule_id}", status_code=204)
def remove_rule(
    rule_id: uuid.UUID, farm: CurrentFarm, db: Db, if_match: IfMatch = None
) -> Response:
    delete_rule(db, farm, rule_id, if_match)
    return Response(status_code=204)
