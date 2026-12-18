"""Testes unitários das fórmulas determinísticas de indicadores (portadas da api-folha)."""
from __future__ import annotations

from datetime import date

import pytest

from src.modules.seller_report.domain import indicadores


def test_vendedores_do_mes_exclui_direto_14_e_desambigua_homonimos():
    r1 = [
        {"cod": 14, "ym": 202603, "liquida": 10000.0},
        {"cod": 101, "ym": 202603, "liquida": 5000.0},
        {"cod": 102, "ym": 202603, "liquida": 3000.0},
    ]
    r8 = [
        {"cod": 103, "ym": 202603, "meta": 8000.0},
        {"cod": 104, "ym": 202603, "meta": 0.0},  # meta <= 0 não entra sem venda
    ]
    r9 = [
        {"cod": 14, "nome": "VENDA DIRETA"},
        {"cod": 101, "nome": "ANA"},
        {"cod": 102, "nome": "ANA"},
        {"cod": 103, "nome": "FITOHERB"},
    ]
    equipe = indicadores.vendedores_do_mes(r1, r8, r9, 202603)
    assert equipe == [
        {"cod": 101, "nome": "ANA (101)"},
        {"cod": 102, "nome": "ANA (102)"},
        {"cod": 103, "nome": "FITOHERB (103)"},
    ]


def test_cods_sem_dashboard_e_venda_direta():
    r9 = [
        {"cod": 14, "nome": "DIRETO"},
        {"cod": 201, "nome": "Ivete Maria"},
        {"cod": 202, "nome": "Venda Direta Filial"},
        {"cod": 203, "nome": "VENDA DIRETA"},
        {"cod": 204, "nome": "Carlos"},
    ]
    sem_dash = indicadores.cods_sem_dashboard(r9)
    assert sem_dash == {14, 201, 203}

    diretos = indicadores.cods_venda_direta(r9, {201, 204})
    assert diretos == {14, 203}


def test_positivados_ticket_medio_carteira_e_p80():
    r2 = [
        {"cod": 1, "ym": 202603, "cliente": 10, "liquida": 1000.0},
        {"cod": 1, "ym": 202603, "cliente": 10, "liquida": -200.0},  # líquido 800 > 0
        {"cod": 1, "ym": 202603, "cliente": 20, "liquida": 500.0},
        {"cod": 1, "ym": 202603, "cliente": 20, "liquida": -500.0},  # líquido 0 -> não positivado
    ]
    pos = indicadores.positivados(r2, 1, 202603)
    assert pos == {10}
    assert indicadores.ticket_medio(800.0, len(pos)) == 800.0
    assert indicadores.ticket_medio(None, 2) is None
    assert indicadores.ticket_medio(800.0, 0) is None

    r3 = [
        {"cod": 1, "cliente": 10, "dia": date(2026, 3, 10)},
        {"cod": 1, "cliente": 30, "dia": date(2025, 11, 15)},  # 2026-03-15 - 120d = 2025-11-15 (exclusivo!)
        {"cod": 1, "cliente": 31, "dia": date(2025, 11, 16)},  # dentro da janela
    ]
    carteira = indicadores.carteira_ativa(r3, 1, date(2026, 3, 15), 120)
    assert carteira == {10, 31}
    assert indicadores.pct_positivacao(1, len(carteira)) == 0.5
    assert indicadores.pct_positivacao(1, 0) is None
    assert indicadores.meta_positivacao_alta(0.70) == 0.80
    assert indicadores.meta_positivacao_alta(0.85) == 0.85


def test_clientes_novos_e_reativados_e_meta_acumulada():
    r2 = [
        {"cod": 1, "ym": 202603, "cliente": 100, "liquida": 500.0},  # novo global
        {"cod": 1, "ym": 202603, "cliente": 200, "liquida": 500.0},  # já comprou antes em outro vendedor
        {"cod": 1, "ym": 202603, "cliente": 300, "liquida": 500.0},  # reativado (>120d)
        {"cod": 1, "ym": 202603, "cliente": 400, "liquida": 500.0},  # comprou há 120d exatos (não reativado)
    ]
    r4 = [
        {"cliente": 100, "cod": 1, "primeira": date(2026, 3, 5)},
        {"cliente": 200, "cod": 2, "primeira": date(2026, 1, 10)},
        {"cliente": 200, "cod": 1, "primeira": date(2026, 3, 6)},
        {"cliente": 300, "cod": 1, "primeira": date(2025, 1, 10)},
        {"cliente": 400, "cod": 1, "primeira": date(2025, 1, 10)},
    ]
    r3 = [
        {"cod": 2, "cliente": 200, "dia": date(2026, 1, 10)},
        {"cod": 1, "cliente": 300, "dia": date(2025, 11, 29)},  # 2026-03-31 - 2025-11-29 = 122 dias (> 120)
        {"cod": 1, "cliente": 400, "dia": date(2025, 12, 1)},   # 2026-03-31 - 2025-12-01 = 120 dias (não > 120)
    ]
    assert indicadores.clientes_novos(r2, r4, 1, 202603) == {100}
    assert indicadores.clientes_reativados(r2, r3, r4, 1, 202603, 120) == {300}

    meta_acum = indicadores.meta_novos_acumulada(3, {"mes_inicial": 2, "quantidade": 5})
    assert meta_acum == 10
    assert indicadores.novos_faltantes(meta_acum, 4) == 6
    assert indicadores.novos_faltantes(meta_acum, 12) == 0
    assert indicadores.meta_novos_acumulada(1, {"mes_inicial": 2, "quantidade": 5}) is None


def test_pareto_exclui_131_e_calcula_n_para_corte():
    r6 = [
        {"cod": 1, "fornecedor_cod": 131, "fornecedor": "FITOHERB BRINDES", "venda": 99999.0, "unidades": 100, "positivacao": 10},
        {"cod": 1, "fornecedor_cod": 10, "fornecedor": "A", "venda": 60.0, "unidades": 10, "positivacao": 2},
        {"cod": 1, "fornecedor_cod": 20, "fornecedor": "B", "venda": 25.0, "unidades": 5, "positivacao": 1},
        {"cod": 1, "fornecedor_cod": 30, "fornecedor": "C", "venda": 15.0, "unidades": 3, "positivacao": 1},
    ]
    res = indicadores.pareto(r6, 1, corte=0.85)
    assert res["n_fornecedores"] == 3
    assert res["n_para_corte"] == 2
    assert all(item["fornecedor_cod"] != 131 for item in res["itens"])

    foco_res = indicadores.foco(r6, 1, ["a", "FITOHERB BRINDES", "INEXISTENTE"])
    assert foco_res[0] == {"fornecedor": "a", "positivacao": 2, "unidades": 10, "itens_por_pedido": 5.0}
    assert foco_res[1] == {"fornecedor": "FITOHERB BRINDES", "positivacao": None, "unidades": None, "itens_por_pedido": None}
    assert foco_res[2] == {"fornecedor": "INEXISTENTE", "positivacao": None, "unidades": None, "itens_por_pedido": None}


def test_projecao_comparativo_e_serie_mensal():
    dias = [date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4), date(2026, 3, 5)]
    assert indicadores.projecao(1000.0, date(2026, 3, 3), mes_fechado=False, dias_uteis=dias) == pytest.approx(2000.0)
    assert indicadores.projecao(1000.0, date(2026, 3, 3), mes_fechado=True, dias_uteis=dias) == 1000.0
    assert indicadores.projecao(1000.0, date(2026, 3, 1), mes_fechado=False, dias_uteis=dias) is None
    assert indicadores.projecao_acima_da_meta(2000.0, 1500.0) is True
    assert indicadores.projecao_acima_da_meta(1000.0, 1500.0) is False
    assert indicadores.projecao_acima_da_meta(None, 1500.0) is None

    r1 = [
        {"cod": 1, "ym": 202503, "liquida": 100.0},
        {"cod": 1, "ym": 202601, "liquida": 150.0},
        {"cod": 1, "ym": 202603, "liquida": 120.0},
    ]
    r8 = [{"cod": 1, "ym": 202603, "meta": 0.0}]
    comp = indicadores.comparativo_mes(r1, r8, 1, 2026, 3)
    assert comp["meta"] is None
    assert comp["pct_meta"] is None
    assert comp["crescimento"] == pytest.approx(0.20)

    serie = indicadores.serie_mensal(r1, 1, 2026, ate_mes=3)
    assert serie[:4] == [150.0, None, 120.0, None]
    assert len(serie) == 12
