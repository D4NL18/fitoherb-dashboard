"""Handlers globais de exceções semânticas do módulo Financeiro (FIN-001..FIN-006)."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.modules.finance.domain.exceptions import FinanceError


def register_finance_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(FinanceError)
    async def _handle_finance_error(_request: Request, exc: FinanceError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        )
