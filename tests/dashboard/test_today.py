"""Testes do Relatório do Dia (P-187, P-189, P-190): previsão, selo, ritmo, projeção e composição."""
from datetime import datetime

import pytest

from src.modules.dashboard.domain.today import (
    CompositionInput,
    ForecastInput,
    build_composition,
    classify_status,
    compute_forecast,
    elapsed_business_hours,
    remaining_business_hours,
)


def _at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 10, hour, minute)


def test_horas_decorridas_e_restantes():
    assert elapsed_business_hours(_at(16)) == 8.0
    assert remaining_business_hours(_at(16)) == 2.0
    assert elapsed_business_hours(_at(5)) == 0.0 and remaining_business_hours(_at(5)) == 10.0
    assert elapsed_business_hours(_at(20)) == 10.0 and remaining_business_hours(_at(20)) == 0.0


def test_previsao_ritmo_e_projecao_no_exemplo_do_contrato():
    fc = compute_forecast(ForecastInput(invoiced=190_000.0, to_invoice=105_000.0, day_goal=150_000.0, now=_at(16)))
    assert fc.total == 295_000.0
    assert fc.pace_per_hour == 36_875.0  # 295.000 / 8h
    assert fc.projection_18h == pytest.approx(295_000.0 + 2 * 36_875.0, abs=0.01)
    assert fc.hours_left == 2.0
    assert fc.invoiced_goal_pct == 1.2667 and fc.total_goal_pct == 1.9667
    assert fc.status == "ON_TRACK"


@pytest.mark.parametrize("pct,status", [(1.0, "ON_TRACK"), (1.5, "ON_TRACK"), (0.9999, "ATTENTION"), (0.8, "ATTENTION"),
                                         (0.7999, "BELOW"), (0.0, "BELOW"), (None, "NO_GOAL")])
def test_selo_por_faixa(pct, status):
    assert classify_status(pct) == status


def test_status_pela_projecao_18h_e_nao_pelo_faturado():
    fc = compute_forecast(ForecastInput(invoiced=10_000.0, to_invoice=0.0, day_goal=100_000.0, now=_at(13)))
    # 10k em 5h -> 2k/h; projeção = 10k + 2k*5 = 20k = 20% da meta
    assert fc.projection_18h == 20_000.0 and fc.status == "BELOW"


def test_antes_das_8h_ritmo_e_projecao_nulos_expediente_nao_iniciado():
    fc = compute_forecast(ForecastInput(invoiced=0.0, to_invoice=30_000.0, day_goal=100_000.0, now=_at(7, 15)))
    assert fc.pace_per_hour is None and fc.projection_18h is None and fc.projection_18h_goal_pct is None
    assert fc.hours_left == 10.0 and fc.total == 30_000.0 and fc.day_goal == 100_000.0  # NOT_STARTED: restam as 10 h


def test_as_8h_em_ponto_o_expediente_comecou_e_expoe_ritmo_zero():
    fc = compute_forecast(ForecastInput(invoiced=0.0, to_invoice=30_000.0, day_goal=100_000.0, now=_at(8, 0)))
    assert fc.pace_per_hour == 0.0 and fc.projection_18h == 30_000.0 and fc.hours_left == 10.0


def test_primeiros_30_minutos_nao_extrapolam():
    fc = compute_forecast(ForecastInput(invoiced=0.0, to_invoice=30_000.0, day_goal=100_000.0, now=_at(8, 20)))
    assert fc.pace_per_hour == 0.0 and fc.projection_18h == 30_000.0


def test_apos_18h_projecao_igual_ao_total_e_horas_restantes_zero():
    fc = compute_forecast(ForecastInput(invoiced=90_000.0, to_invoice=10_000.0, day_goal=100_000.0, now=_at(19)))
    assert fc.hours_left == 0.0 and fc.projection_18h == 100_000.0 and fc.pace_per_hour == 10_000.0
    assert fc.status == "ON_TRACK"


def test_fim_de_semana_sem_selo():
    fc = compute_forecast(ForecastInput(5_000.0, 0.0, day_goal=100.0, now=_at(12), is_workday=False))
    assert fc.status == "NO_GOAL" and fc.day_goal is None and fc.total_goal_pct is None
    assert fc.pace_per_hour is None and fc.projection_18h is None and fc.projection_18h_goal_pct is None
    assert fc.hours_left is None  # NO_WORKDAY: sem expediente


def test_sem_meta():
    fc = compute_forecast(ForecastInput(5_000.0, 1_000.0, day_goal=None, now=_at(12)))
    assert fc.status == "NO_GOAL" and fc.projection_18h_goal_pct is None


def test_meta_do_dia_zero_mes_ja_batido_e_on_track():
    fc = compute_forecast(ForecastInput(0.0, 0.0, day_goal=0.0, now=_at(12)))
    assert fc.status == "ON_TRACK" and fc.total_goal_pct is None


def test_composicao_formula_de_aceite_com_numeros_sinteticos():
    """Mesma fórmula da conciliação real (T1), com números sintéticos: desconto = bruta − líquida; margem = líquida − CMV."""
    comp = build_composition(CompositionInput(
        gross_sales=270_000.0, net_sales=243_000.0, icms_st=0.0, promo_sales=100_000.0,
        cmv=150_000.0, icms_cost=15_000.0,
    ))
    assert comp.discounts == 27_000.0
    assert comp.discount_pct == 0.1
    assert comp.gross_margin == 93_000.0 and comp.gross_margin_pct == 0.3827
    assert comp.cmv_pct == 0.6173
    assert comp.icms_cost == 15_000.0 and comp.spread == 0.0
    assert comp.promo_pct == 0.4115


def test_composicao_sem_venda_liquida_tem_percentuais_nulos():
    comp = build_composition(CompositionInput(0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
    assert comp.discount_pct is None and comp.gross_margin_pct is None and comp.cmv_pct is None
