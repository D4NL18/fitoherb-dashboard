"""Tratamento de erros do módulo Dashboard (DSH-001..006) via classe de rota — sem handlers globais, para não
interferir nos demais módulos. Formato: {"error": mensagem, "code": "DSH-00X", "fields": [...]}.
Nunca devolve `str(e)`, stacktrace nem os valores recebidos (apenas nomes dos campos inválidos).
Também aplica `Cache-Control: no-store` (C-3) nas rotas sensíveis, em respostas de sucesso e de erro."""
from __future__ import annotations

import logging
from typing import Callable, Coroutine, List

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from src.modules.dashboard.domain.exceptions import DashboardDomainError, InvalidParametersError

logger = logging.getLogger(__name__)

NO_STORE = "no-store"
CACHE_CONTROL = "Cache-Control"
SENSITIVE_PATH_SUFFIXES = ("/today", "/abc/customers/search")
ABC_PATH_SUFFIX = "/abc/{kind}"
CUSTOMERS_KIND = "customers"


def error_response(error: DashboardDomainError) -> JSONResponse:
    """Resposta de erro padronizada do contrato a partir da exceção de domínio (mensagem fixa)."""
    content = {"error": error.message, "code": error.code, "fields": list(error.fields)}
    return JSONResponse(status_code=error.status_code, content=content)


def _invalid_field_names(exc: RequestValidationError) -> List[str]:
    names: List[str] = []
    for err in exc.errors():
        loc = err.get("loc", ())
        name = str(loc[-1]) if loc else ""
        if name and name not in names:
            names.append(name)
    return names


class DashboardAPIRoute(APIRoute):
    """Converte erros de validação e exceções de domínio em envelopes DSH-00X e aplica `no-store` às rotas sensíveis."""

    def _is_no_store(self, request: Request) -> bool:
        """`/today`, `/abc/customers` (GET) e `/abc/customers/search` (POST): nunca ficam em cache de navegador/proxy."""
        if self.path.endswith(SENSITIVE_PATH_SUFFIXES):
            return True
        return self.path.endswith(ABC_PATH_SUFFIX) and request.path_params.get("kind") == CUSTOMERS_KIND

    @staticmethod
    async def _respond(original_handler: Callable[[Request], Coroutine[None, None, Response]], request: Request) -> Response:
        try:
            return await original_handler(request)
        except RequestValidationError as exc:
            return error_response(InvalidParametersError(fields=_invalid_field_names(exc)))
        except DashboardDomainError as exc:
            logger.warning("[DASHBOARD] %s em %s", exc.code, request.url.path)
            return error_response(exc)

    def get_route_handler(self) -> Callable[[Request], Coroutine[None, None, Response]]:
        original_handler = super().get_route_handler()

        async def handler(request: Request) -> Response:
            response = await self._respond(original_handler, request)
            if self._is_no_store(request):
                response.headers[CACHE_CONTROL] = NO_STORE
            return response

        return handler
