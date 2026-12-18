"""Testes de agrupamento dos 5 ramos de atividade (P-425, P-426)."""
from __future__ import annotations

from src.modules.seller_report.domain import ramos


def test_grupo_ramo_mapeamento_padrao_e_outros():
    assert ramos.grupo_ramo(1) == "FARMÁCIA"
    assert ramos.grupo_ramo(2) == "FARMÁCIA"
    assert ramos.grupo_ramo(3) == "CASA PROD NATURAIS"
    assert ramos.grupo_ramo(5) == "MERCADO"
    assert ramos.grupo_ramo(11) == "MERCADO"
    assert ramos.grupo_ramo(4) == "ACADEMIA/SUPLEMENTOS"
    assert ramos.grupo_ramo(10) == "ACADEMIA/SUPLEMENTOS"
    assert ramos.grupo_ramo(99) == "OUTROS"
    assert ramos.grupo_ramo(None) == "OUTROS"


def test_agrupar_retorna_todos_grupos_na_ordem():
    res = ramos.agrupar({1: 100.0, 2: 50.0, None: 25.0})
    assert list(res.keys()) == list(ramos.GRUPOS)
    assert res["FARMÁCIA"] == 150.0
    assert res["CASA PROD NATURAIS"] == 0.0
    assert res["OUTROS"] == 25.0


def test_mapa_customizado_nao_muta_padrao():
    assert ramos.grupo_ramo(99, {99: "MERCADO"}) == "MERCADO"
    assert ramos.grupo_ramo(99) == "OUTROS"
