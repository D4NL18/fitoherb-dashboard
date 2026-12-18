"""Testes HTTP/FastAPI do router seller_report_router."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from src.core.auth import PRINCIPAL_STATE_KEY
from src.core.hub_session import ADMIN_ROLE, AuthPrincipal, MANAGER_ROLE, SELLER_ROLE
from src.modules.seller_report.api.router import seller_report_router
from src.modules.seller_report.domain.exceptions import BancoIndisponivel


def _create_app(role: str | None) -> FastAPI:
    app = FastAPI()

    @app.middleware("http")
    async def inject_principal(request: Request, call_next):
        if role is not None:
            setattr(
                request.state,
                PRINCIPAL_STATE_KEY,
                AuthPrincipal(user_id="test@fitoherb.com.br", role=role, method="hub"),
            )
        return await call_next(request)

    app.include_router(seller_report_router, prefix="/api/v1")
    return app


def test_seller_role_recebe_403():
    client = TestClient(_create_app(SELLER_ROLE))
    resp = client.get("/api/v1/seller/monthly-dashboard/calendar", params={"month": "2026-03"})
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "AUT-002"


from src.modules.seller_report.service.simulated_data import (
    build_simulated_erp_data,
    build_simulated_suppliers,
)


def test_admin_e_gerente_acessam_endpoints(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")

    class _DummyConn:
        def close(self):
            pass

    monkeypatch.setattr(
        "src.modules.seller_report.repository.report_repository.conectar",
        lambda: _DummyConn(),
    )
    monkeypatch.setattr(
        "src.modules.seller_report.repository.report_repository.fornecedores_12_meses",
        lambda *_args, **_kwargs: build_simulated_suppliers(),
    )
    monkeypatch.setattr(
        "src.modules.seller_report.service.report_service._consultar_erp",
        lambda _janelas, _ym: build_simulated_erp_data(2026, 3, _janelas.fim),
    )

    for role in (ADMIN_ROLE, MANAGER_ROLE):
        client = TestClient(_create_app(role))

        cal = client.get("/api/v1/seller/monthly-dashboard/calendar", params={"month": "2026-01"})
        assert cal.status_code == 200
        assert cal.json()["data"]["month"] == "2026-01"

        sup = client.get("/api/v1/seller/monthly-dashboard/suppliers", params={"month": "2026-03"})
        assert sup.status_code == 200
        assert sup.json()["meta"]["data_source"] == "ERP"

        gen = client.post(
            "/api/v1/seller/monthly-dashboard/generate",
            json={"month": "2026-03", "focus_suppliers": ["VITAFOR"]},
        )
        assert gen.status_code == 200
        body = gen.json()
        assert body["data"]["team_summary"]["nome"] == "FITOHERB"
        assert len(body["data"]["sellers"]) >= 1


def test_erro_dominio_retorna_status_e_codigo(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    client = TestClient(_create_app(ADMIN_ROLE))
    resp = client.get("/api/v1/seller/monthly-dashboard/calendar", params={"month": "invalido"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "DSV-001"
