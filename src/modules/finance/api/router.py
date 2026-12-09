"""Rotas REST do módulo Financeiro (/api/v1/finance/*)."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response

from src.modules.finance.api.schemas import (
    ApproveClassificationsRequest,
    FinanceEnvelope,
    FinanceMeta,
    SuggestClassificationsRequest,
)
from src.modules.finance.service.classification_ai_client import UnclassifiedEntryInput
from src.modules.finance.service.finance_service import FinanceService

finance_router = APIRouter(prefix="/finance", tags=["Financeiro Gerencial"])


@lru_cache(maxsize=1)
def _default_service() -> FinanceService:
    return FinanceService()


def get_finance_service() -> FinanceService:
    return _default_service()


@finance_router.get("/cash-flow", response_model=FinanceEnvelope)
def get_cash_flow(
    from_month: Optional[str] = Query(default=None, alias="from"),
    to_month: Optional[str] = Query(default=None, alias="to"),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    data = service.get_cash_flow(start_month=from_month, end_month=to_month, company=company)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/cash-flow/projection", response_model=FinanceEnvelope)
def get_cash_flow_projection(
    weeks: int = Query(default=13),
    scenario: str = Query(default="nominal"),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    data = service.get_cash_flow_projection(weeks=weeks, scenario=scenario, company=company)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/cash-flow/projection/week-titles", response_model=FinanceEnvelope)
def get_projection_week_titles(
    response: Response,
    start: date = Query(...),
    end: date = Query(...),
    limit: int = Query(default=100, ge=1, le=250),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    response.headers["Cache-Control"] = "no-store"
    data = service.get_projection_week_titles(start_date=start, end_date=end, company=company, limit=limit)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/cash-flow/movements", response_model=FinanceEnvelope)
def get_account_movements(
    response: Response,
    month: str = Query(...),
    account: Optional[int] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    response.headers["Cache-Control"] = "no-store"
    data = service.get_account_movements(month=month, company=company, account_id=account, limit=limit)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/income-statement", response_model=FinanceEnvelope)
def get_income_statement(
    from_month: Optional[str] = Query(default=None, alias="from"),
    to_month: Optional[str] = Query(default=None, alias="to"),
    regime: str = Query(default="presumido"),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    data = service.get_income_statement(start_month=from_month, end_month=to_month, regime=regime, company=company)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/balance-sheet", response_model=FinanceEnvelope)
def get_balance_sheet(
    ref_date: Optional[date] = Query(default=None, alias="date"),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    data = service.get_balance_sheet(ref_date=ref_date, company=company)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/working-capital", response_model=FinanceEnvelope)
def get_working_capital(
    ref_date: Optional[date] = Query(default=None, alias="date"),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    data = service.get_working_capital(ref_date=ref_date, company=company)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.get("/reconciliation", response_model=FinanceEnvelope)
def get_reconciliation(
    from_month: Optional[str] = Query(default=None, alias="from"),
    to_month: Optional[str] = Query(default=None, alias="to"),
    company: int = Query(default=1, ge=1, le=99),
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    data = service.get_reconciliation(start_month=from_month, end_month=to_month, company=company)
    return FinanceEnvelope(data=data, meta=FinanceMeta(company=company))


@finance_router.post("/classifications/suggest", response_model=FinanceEnvelope)
async def suggest_classifications(
    body: SuggestClassificationsRequest,
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    entries = [
        UnclassifiedEntryInput(
            fonte=c.fonte,
            codigo=c.codigo,
            descricao=c.descricao,
            tipo_movimento=c.tipo_movimento,
        )
        for c in body.chaves
    ]
    data = await service.suggest_classifications(entries)
    return FinanceEnvelope(data=data, meta=FinanceMeta())


@finance_router.post("/classifications/approve", response_model=FinanceEnvelope)
def approve_classifications(
    body: ApproveClassificationsRequest,
    service: FinanceService = Depends(get_finance_service),
) -> FinanceEnvelope:
    approvals = [a.model_dump(by_alias=True) for a in body.aprovacoes]
    data = service.approve_classifications(approvals)
    return FinanceEnvelope(data=data, meta=FinanceMeta())
