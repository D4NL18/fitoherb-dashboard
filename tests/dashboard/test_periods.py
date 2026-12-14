"""Testes puros de períodos e comparações (P-174, P-175, P-176) com casos de borda de calendário."""
from datetime import date

import pytest

from src.modules.dashboard.domain.exceptions import InvalidParametersError
from src.modules.dashboard.domain.periods import (
    DateRange,
    Period,
    last_year_range,
    previous_range,
    resolve_period,
    validate_reference_date,
)

TODAY = date(2026, 12, 10)


def test_resolve_dia_mes_ano():
    assert resolve_period(Period.DIA, date(2026, 12, 9)) == DateRange(date(2026, 12, 9), date(2026, 12, 9))
    assert resolve_period(Period.MES, date(2026, 12, 9)) == DateRange(date(2026, 12, 1), date(2026, 12, 9))
    assert resolve_period(Period.ANO, date(2026, 12, 9)) == DateRange(date(2026, 1, 1), date(2026, 12, 9))


def test_semana_vai_de_segunda_ate_a_data_nunca_ultimos_7_dias():
    # 10/12/2026 é quinta-feira
    assert resolve_period(Period.SEMANA, date(2026, 12, 10)) == DateRange(date(2026, 12, 7), date(2026, 12, 10))


def test_semana_na_segunda_tem_um_dia():
    assert resolve_period(Period.SEMANA, date(2026, 12, 7)) == DateRange(date(2026, 12, 7), date(2026, 12, 7))


def test_semana_no_domingo_cobre_sete_dias():
    assert resolve_period(Period.SEMANA, date(2026, 12, 13)) == DateRange(date(2026, 12, 7), date(2026, 12, 13))


def test_semana_cruza_virada_do_ano():
    # 01/01/2026 é quinta; a semana começa em 29/12/2025
    assert resolve_period(Period.SEMANA, date(2026, 1, 1)) == DateRange(date(2025, 12, 29), date(2026, 1, 1))


def test_previous_dia_mesmo_dia_do_mes_anterior():
    assert previous_range(Period.DIA, date(2026, 12, 9)) == DateRange(date(2026, 11, 9), date(2026, 11, 9))


def test_previous_dia_31_cai_no_ultimo_dia_do_mes_curto():
    assert previous_range(Period.DIA, date(2026, 3, 31)) == DateRange(date(2026, 2, 28), date(2026, 2, 28))
    assert previous_range(Period.DIA, date(2026, 5, 31)) == DateRange(date(2026, 4, 30), date(2026, 4, 30))


def test_previous_dia_em_janeiro_vai_para_dezembro_do_ano_anterior():
    assert previous_range(Period.DIA, date(2026, 1, 15)) == DateRange(date(2025, 12, 15), date(2025, 12, 15))


def test_previous_mes_corta_no_mesmo_dia():
    assert previous_range(Period.MES, date(2026, 12, 9)) == DateRange(date(2026, 11, 1), date(2026, 11, 9))


def test_previous_mes_com_clamp_de_31():
    assert previous_range(Period.MES, date(2026, 3, 31)) == DateRange(date(2026, 2, 1), date(2026, 2, 28))


def test_previous_semana_segunda_ate_mesmo_dia_da_semana():
    assert previous_range(Period.SEMANA, date(2026, 12, 10)) == DateRange(date(2026, 11, 30), date(2026, 12, 3))


def test_previous_semana_na_segunda_tem_um_dia():
    assert previous_range(Period.SEMANA, date(2026, 12, 7)) == DateRange(date(2026, 11, 30), date(2026, 11, 30))


def test_previous_ano_nao_se_aplica():
    assert previous_range(Period.ANO, date(2026, 12, 9)) is None


def test_last_year_dia_mesma_data():
    assert last_year_range(Period.DIA, date(2026, 12, 9)) == DateRange(date(2025, 12, 9), date(2025, 12, 9))


def test_last_year_29_fev_vira_28_fev():
    assert last_year_range(Period.DIA, date(2028, 2, 29)) == DateRange(date(2027, 2, 28), date(2027, 2, 28))
    assert last_year_range(Period.MES, date(2028, 2, 29)) == DateRange(date(2027, 2, 1), date(2027, 2, 28))
    assert last_year_range(Period.ANO, date(2028, 2, 29)) == DateRange(date(2027, 1, 1), date(2027, 2, 28))


def test_last_year_mes_e_ano():
    assert last_year_range(Period.MES, date(2026, 12, 9)) == DateRange(date(2025, 12, 1), date(2025, 12, 9))
    assert last_year_range(Period.ANO, date(2026, 12, 9)) == DateRange(date(2025, 1, 1), date(2025, 12, 9))


def test_last_year_semana_iso_de_mesmo_numero():
    # 10/12/2026 = quinta, ISO 2026-W50; ISO 2025-W50 = seg 08/12/2025 -> qui 11/12/2025
    assert last_year_range(Period.SEMANA, date(2026, 12, 10)) == DateRange(date(2025, 12, 8), date(2025, 12, 11))


def test_last_year_semana_iso_1_que_cruza_o_ano():
    # 29/12/2025 (segunda) é ISO 2026-W01; ISO 2025-W01 começa em 30/12/2024
    assert last_year_range(Period.SEMANA, date(2025, 12, 29)) == DateRange(date(2024, 12, 30), date(2024, 12, 30))


def test_last_year_semana_53_sem_equivalente_usa_ultima_semana_do_ano_anterior():
    # 2026 tem W53 (31/12/2026 = quinta); 2025 só tem 52 semanas ISO
    result = last_year_range(Period.SEMANA, date(2026, 12, 31))
    assert result == DateRange(date(2025, 12, 22), date(2025, 12, 25))


def test_validate_reference_date_aceita_hoje_e_limite_minimo():
    validate_reference_date(TODAY, TODAY)
    validate_reference_date(date(2025, 1, 7), TODAY)


def test_validate_reference_date_rejeita_futura_e_anterior_ao_minimo():
    with pytest.raises(InvalidParametersError) as future:
        validate_reference_date(date(2026, 12, 11), TODAY)
    assert future.value.code == "DSH-001" and "date" in future.value.fields
    with pytest.raises(InvalidParametersError):
        validate_reference_date(date(2025, 1, 6), TODAY)


def test_period_parse_rejeita_valor_desconhecido():
    assert Period.parse("mes") is Period.MES
    with pytest.raises(InvalidParametersError) as err:
        Period.parse("QUINZENA")
    assert err.value.fields == ("period",)


def test_limites_do_periodo_inteiro_para_comparar_com_meta():
    from datetime import date

    from src.modules.dashboard.domain.periods import Period, full_period_bounds

    ref = date(2026, 12, 10)  # quinta-feira
    assert full_period_bounds(Period.DIA, ref) == (ref, ref)
    assert full_period_bounds(Period.SEMANA, ref) == (date(2026, 12, 7), date(2026, 12, 13))
    assert full_period_bounds(Period.MES, ref) == (date(2026, 12, 1), date(2026, 12, 31))
    assert full_period_bounds(Period.ANO, ref) == (date(2026, 1, 1), date(2026, 12, 31))
