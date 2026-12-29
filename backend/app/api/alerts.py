"""Alert rules, alert history and Telegram linking. Routes only orchestrate."""

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import UserDep
from app.schemas import account as acs
from app.services.alerts import AlertError, AlertNotFound, AlertService

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


def _svc(request: Request) -> AlertService:
    svc = getattr(request.app.state, "alerts", None)
    if svc is None:
        raise HTTPException(503, "alerts are not available")
    return svc


def _err(exc: AlertError) -> HTTPException:
    detail = str(exc)
    return HTTPException(402 if detail.startswith("upgrade_required") else 400, detail)


@router.get("", response_model=acs.AlertsOut)
async def overview(request: Request, v: UserDep) -> acs.AlertsOut:
    return await _svc(request).overview(v.user, v.plan)  # type: ignore[arg-type]


@router.post("/rules", response_model=acs.AlertRuleOut, status_code=201)
async def create_rule(req: acs.AlertRuleIn, request: Request, v: UserDep) -> acs.AlertRuleOut:
    try:
        return await _svc(request).create_rule(v.user, v.plan, req)  # type: ignore[arg-type]
    except AlertError as exc:
        raise _err(exc) from exc


@router.put("/rules/{rule_id}", response_model=acs.AlertRuleOut)
async def update_rule(rule_id: int, req: acs.AlertRuleIn, request: Request, v: UserDep) -> acs.AlertRuleOut:
    try:
        return await _svc(request).update_rule(v.user, v.plan, rule_id, req)  # type: ignore[arg-type]
    except AlertError as exc:
        raise _err(exc) from exc
    except AlertNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_rule(rule_id: int, request: Request, v: UserDep) -> None:
    try:
        await _svc(request).delete_rule(v.user, rule_id)  # type: ignore[arg-type]
    except AlertNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/telegram/unlink", status_code=204)
async def unlink(request: Request, v: UserDep) -> None:
    await _svc(request).unlink(v.user)  # type: ignore[arg-type]


@router.post("/telegram/test", status_code=204)
async def test_message(request: Request, v: UserDep) -> None:
    try:
        await _svc(request).send_test(v.user)  # type: ignore[arg-type]
    except AlertError as exc:
        raise _err(exc) from exc
