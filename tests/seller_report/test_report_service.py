"""Testes do SellerReportService (simulado, validações e regras de negócio)."""
from __future__ import annotations

from datetime import date

import pytest

from src.modules.seller_report.domain.exceptions import (
    BancoIndisponivel,
    FocoInvalido,
    FornecedorInexistente,
    MesInvalido,
)
from src.modules.seller_report.service.report_service import SellerReportService


from src.modules.seller_report.service.simulated_data import (
    build_simulated_erp_data,
    build_simulated_suppliers,
)

def test_list_suppliers_retorna_ordem_alfabetica_sem_131(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(
        "src.modules.seller_report.repository.report_repository.conectar",
        lambda: object(),
    )
    monkeypatch.setattr(
        "src.modules.seller_report.repository.report_repository.fornecedores_12_meses",
        lambda *_args, **_kwargs: build_simulated_suppliers(),
    )
    # evita close() em object() usando contexto simples
    class _DummyConn:
        def close(self):
            pass
    monkeypatch.setattr(
        "src.modules.seller_report.repository.report_repository.conectar",
        lambda: _DummyConn(),
    )
    service = SellerReportService()
    res = service.list_suppliers("2026-03", hoje=date(2026, 3, 20))
    nomes = [s["nome"] for s in res["suppliers"]]
    assert res["data_source"] == "ERP"
    assert nomes == sorted(nomes, key=str.casefold)
    assert all(s["codigo"] != 131 for s in res["suppliers"])


def test_get_calendar_retorna_dias_e_feriados():
    service = SellerReportService()
    res = service.get_calendar("2026-01", hoje=date(2026, 3, 20))
    assert "2026-01-01" not in res["dias_uteis"]
    assert "2026-01-15" not in res["dias_uteis"]
    assert len(res["feriados"]) == 2


def test_generate_report_simulado_inclui_direto_na_equipe_e_oculta_dash_ivete(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(
        "src.modules.seller_report.service.report_service._consultar_erp",
        lambda _janelas, _ym: build_simulated_erp_data(2026, 3, date(2026, 3, 20)),
    )
    service = SellerReportService()
    res = service.generate_report(
        month="2026-03",
        focus_suppliers=["VITAFOR", "HERBARIUM"],
        new_clients_goal={"mes_inicial": 2, "quantidade": 2},
        aliases={"101": "Carlinhos"},
        hoje=date(2026, 3, 20),
    )
    assert res["data_source"] == "ERP"
    assert res["is_closed_month"] is False
    sellers_by_cod = {s["cod"]: s for s in res["sellers"]}
    assert 14 not in sellers_by_cod
    assert sellers_by_cod[101]["nome"] == "Carlinhos"
    assert sellers_by_cod[101]["has_individual_dashboard"] is True
    assert sellers_by_cod[103]["has_individual_dashboard"] is False  # IVETE SANTOS
    assert sellers_by_cod[101]["meta_novos_acumulada"] == 4

    team = res["team_summary"]
    assert team["nome"] == "FITOHERB"
    assert team["venda_direta"] == 15000.0
    soma_vendedores = sum(s["faturamento"] for s in res["sellers"])
    assert team["faturamento"] == pytest.approx(soma_vendedores + 15000.0)


def test_generate_report_erros_de_dominio(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(
        "src.modules.seller_report.service.report_service._consultar_erp",
        lambda _janelas, _ym: build_simulated_erp_data(2026, 3, date(2026, 3, 20)),
    )
    service = SellerReportService()

    with pytest.raises(MesInvalido):
        service.generate_report("2099-01", ["VITAFOR"], hoje=date(2026, 3, 20))

    empty_focus = service.generate_report("2026-03", [], hoje=date(2026, 3, 20))
    assert empty_focus["sellers"]

    with pytest.raises(FocoInvalido):
        service.generate_report("2026-03", ["VITAFOR"] * 501, hoje=date(2026, 3, 20))

    with pytest.raises(FornecedorInexistente):
        service.generate_report("2026-03", ["FORNECEDOR_FAKE"], hoje=date(2026, 3, 20))


def test_producao_nao_faz_fallback_simulado(monkeypatch):
    for env in ("development", "production"):
        monkeypatch.setenv("ENVIRONMENT", env)
        monkeypatch.setattr(
            "src.modules.seller_report.repository.report_repository.conectar",
            lambda: (_ for _ in ()).throw(BancoIndisponivel("offline")),
        )
        service = SellerReportService()
        with pytest.raises(BancoIndisponivel):
            service.list_suppliers("2026-03", hoje=date(2026, 3, 20))
