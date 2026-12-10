"""Testes de métricas e Comparison (P-175, P-176, P-178..P-182)."""
from datetime import date

from src.modules.dashboard.domain.metrics import (
    ComparisonInput,
    avg_ticket,
    build_comparison,
    delta_pct,
    gross_margin,
    gross_margin_pct,
    orders_per_customer,
)
from src.modules.dashboard.domain.periods import DateRange

PREV = DateRange(date(2026, 11, 1), date(2026, 11, 9))
LY = DateRange(date(2025, 12, 1), date(2025, 12, 9))


def test_delta_pct_none_quando_base_zero():
    assert delta_pct(100.0, 0.0) is None
    assert delta_pct(100.0, None) is None


def test_delta_pct_positivo_e_negativo():
    assert delta_pct(110.0, 100.0) == 0.1
    assert delta_pct(90.0, 100.0) == -0.1


def test_comparison_valores_e_deltas():
    comp = build_comparison(ComparisonInput(1234567.89, 1100000.0, 980000.0, PREV, LY))
    assert comp.value == 1234567.89
    assert comp.previous.delta_abs == 134567.89
    assert comp.previous.delta_pct == 0.1223
    assert comp.last_year.delta_pct == 0.2598
    assert comp.previous.start == date(2026, 11, 1)


def test_comparison_ano_sem_periodo_anterior():
    comp = build_comparison(ComparisonInput(10.0, None, 5.0, None, LY))
    assert comp.previous is None
    assert comp.last_year.delta_pct == 1.0


def test_comparison_base_zero_tem_delta_abs_mas_nao_pct():
    comp = build_comparison(ComparisonInput(50.0, 0.0, 0.0, PREV, LY))
    assert comp.previous.delta_abs == 50.0
    assert comp.previous.delta_pct is None


def test_comparison_margem_percentual_delta_em_fracao_de_pontos_percentuais():
    comp = build_comparison(ComparisonInput(0.3787, 0.3500, 0.4000, PREV, LY, as_pp=True))
    assert comp.previous.delta_abs == 0.0287  # 2,87 p.p. expresso como fração
    assert comp.previous.delta_pct is None
    assert comp.last_year.delta_abs == -0.0213


def test_comparison_com_margem_nula_nao_quebra():
    comp = build_comparison(ComparisonInput(None, 0.3, None, PREV, LY, as_pp=True))
    assert comp.value is None and comp.previous.delta_abs is None


def test_margem_valor_e_pct_formula_de_aceite_t1():
    # números sintéticos: líquido 243.000 e CMV 150.000 (margem = líquida − CMV)
    assert round(gross_margin(243000.0, 150000.0), 2) == 93000.0
    assert gross_margin_pct(243000.0, 150000.0) == 0.3827


def test_margem_pct_none_com_venda_liquida_nao_positiva():
    assert gross_margin_pct(0.0, 10.0) is None
    assert gross_margin_pct(-5.0, 10.0) is None


def test_ticket_e_pedidos_por_cliente_com_divisor_zero():
    assert avg_ticket(1000.0, 4) == 250.0
    assert avg_ticket(1000.0, 0) == 0.0
    assert orders_per_customer(129, 115) == 129 / 115
    assert orders_per_customer(5, 0) == 0.0
