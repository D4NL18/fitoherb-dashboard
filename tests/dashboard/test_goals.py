"""Testes de metas (P-185, P-188): meta diária/semanal/anual, esperado até hoje, sugestões e validação (DSH-002)."""
from datetime import date

import pytest

from src.modules.dashboard.domain.exceptions import InvalidGoalError, InvalidParametersError
from src.modules.dashboard.domain.goals import (
    GoalInputs,
    SuggestionInput,
    build_suggestions,
    cumulative_goal_curve,
    daily_goal,
    daily_goal_for,
    expected_pct_month,
    expected_pct_week,
    expected_pct_year,
    parse_month,
    shift_months,
    validate_goal,
    validate_pct,
    week_goal,
    year_goal,
)
from src.modules.dashboard.domain.workdays import load_holidays

CAL = load_holidays()
TODAY = date(2026, 12, 10)


def test_meta_diaria_formula_basica():
    assert daily_goal(4_800_000.0, 1_000_000.0, 15) == pytest.approx(253_333.3333, rel=1e-6)


def test_meta_diaria_minimo_zero_quando_meta_ja_batida():
    assert daily_goal(1_000.0, 5_000.0, 10) == 0.0


def test_meta_diaria_sem_dias_uteis_restantes():
    assert daily_goal(1_000.0, 0.0, 0) == 0.0


def test_meta_diaria_para_usa_faturado_ate_ontem():
    goals = {"2026-12": 1_500_000.0}
    revenue = {date(2026, 12, 9): 300_000.0, date(2026, 12, 10): 999_999.0}  # hoje não entra
    # 15 dias úteis restantes incluindo 10/12
    assert daily_goal_for(date(2026, 12, 10), GoalInputs(goals, revenue, CAL)) == pytest.approx(80_000.0)


def test_meta_diaria_none_sem_meta_ou_em_dia_nao_util():
    assert daily_goal_for(date(2026, 12, 10), GoalInputs({}, {}, CAL)) is None
    assert daily_goal_for(date(2026, 12, 12), GoalInputs({"2026-12": 100.0}, {}, CAL)) is None


def test_meta_da_semana_soma_metas_diarias_dos_dias_uteis_ate_hoje():
    goals = {"2026-12": 2_100_000.0}
    # seg 07, qua 09 e qui 10 são úteis (08/12 é feriado); restam 17, 16 e 15 dias úteis incluindo cada dia
    expected = 2_100_000.0 / 17 + 2_100_000.0 / 16 + 2_100_000.0 / 15
    assert week_goal(date(2026, 12, 10), GoalInputs(goals, {}, CAL)) == pytest.approx(expected)


def test_meta_da_semana_none_sem_metas():
    assert week_goal(date(2026, 12, 10), GoalInputs({}, {}, CAL)) is None


def test_meta_do_ano_soma_e_lista_meses_sem_meta():
    summary = year_goal(2026, {"2026-11": 100.0, "2026-12": 50.0, "2025-12": 999.0})
    assert summary.value == 150.0
    assert summary.incomplete and len(summary.missing_months) == 10


def test_esperado_ate_hoje_mes():
    assert expected_pct_month(date(2026, 12, 10), CAL) == pytest.approx(7 / 21)
    assert expected_pct_month(date(2026, 12, 31), CAL) == pytest.approx(1.0)


def test_esperado_ate_hoje_semana():
    # semana 07–13/12/2026 tem 4 dias úteis (07, 09, 10, 11); até quinta decorreram 3
    assert expected_pct_week(date(2026, 12, 10), CAL) == pytest.approx(3 / 4)


def test_esperado_ate_hoje_ano_pondera_pelas_metas():
    goals = {"2026-11": 100.0, "2026-12": 100.0}
    expected = (100.0 + 100.0 * 7 / 21) / 200.0
    assert expected_pct_year(date(2026, 12, 10), goals, CAL) == pytest.approx(expected)
    assert expected_pct_year(date(2026, 12, 10), {}, CAL) is None


def test_curva_acumulada_da_meta_distribui_pelos_dias_uteis():
    curve = cumulative_goal_curve(2100.0, date(2026, 12, 10), CAL)
    assert curve[date(2026, 12, 1)] == 100.0
    assert curve[date(2026, 12, 5)] == 400.0  # sábado repete sexta (4 dias úteis)
    assert curve[date(2026, 12, 10)] == 700.0


def test_validacao_aceita_limites():
    validate_goal(date(2026, 11, 1), 0.01, TODAY)  # mês corrente − 1
    validate_goal(date(2027, 12, 1), 100_000_000.0, TODAY)  # mês corrente + 12


@pytest.mark.parametrize("month,value,field", [
    (date(2026, 12, 1), 0.0, "value"),
    (date(2026, 12, 1), -1.0, "value"),
    (date(2026, 12, 1), 100_000_000.01, "value"),
    (date(2026, 10, 1), 1000.0, "month"),
    (date(2028, 1, 1), 1000.0, "month"),
])
def test_validacao_rejeita_fora_dos_limites(month, value, field):
    with pytest.raises(InvalidGoalError) as err:
        validate_goal(month, value, TODAY)
    assert err.value.code == "DSH-002" and field in err.value.fields


def test_parse_month_e_shift():
    assert parse_month("2026-12") == date(2026, 12, 1)
    assert shift_months(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert shift_months(date(2026, 12, 1), 1) == date(2027, 1, 1)
    for bad in ("2026-13", "2026-1", "26-01", "abc"):
        with pytest.raises(InvalidParametersError):
            parse_month(bad)


def test_sugestoes_com_percentuais_padrao():
    items = build_suggestions(SuggestionInput(4_100_000.0, [3_000_000.0, 3_200_000.0, 3_400_000.0], 3_300_000.0))
    by_id = {s.id: s for s in items}
    assert by_id["LY_PLUS"].value == 4_510_000.0 and by_id["LY_PLUS"].label == "Ano anterior +10%"
    assert by_id["AVG3_PLUS"].value == 3_360_000.0 and by_id["AVG3_PLUS"].label == "Média 3 meses +5%"
    assert by_id["ERP"].value == 3_300_000.0 and by_id["ERP"].pct is None


def test_sugestoes_percentual_parametrizavel():
    items = build_suggestions(SuggestionInput(1000.0, [], None, ly_pct=0.15))
    assert len(items) == 1 and items[0].value == 1150.0 and items[0].label == "Ano anterior +15%"


def test_sugestoes_omitem_bases_ausentes():
    assert build_suggestions(SuggestionInput(None, [], None)) == []
    assert build_suggestions(SuggestionInput(0.0, [0.0], 0.0)) == []


def test_validate_pct():
    assert validate_pct(0.1, "lyPct") == 0.1
    for bad in (-0.01, 1.01):
        with pytest.raises(InvalidParametersError):
            validate_pct(bad, "lyPct")


# ------------------------------------------------------------------ meta proporcional (ranking de vendedores)
def test_meta_proporcional_mes_inteiro_devolve_a_meta_do_mes():
    from src.modules.dashboard.domain.goals import prorated_goal

    assert prorated_goal({"2026-12": 100000.0}, date(2026, 12, 1), date(2026, 12, 31), CAL) == pytest.approx(100000.0)


def test_meta_proporcional_ano_inteiro_soma_os_meses_cadastrados():
    from src.modules.dashboard.domain.goals import prorated_goal

    metas = {"2026-01": 10.0, "2026-06": 20.0, "2026-12": 30.0}
    assert prorated_goal(metas, date(2026, 1, 1), date(2026, 12, 31), CAL) == pytest.approx(60.0)


def test_meta_proporcional_dia_util_e_fatia_dos_dias_uteis_do_mes():
    from src.modules.dashboard.domain.goals import prorated_goal
    from src.modules.dashboard.domain.workdays import month_end, workdays_in_range

    dia = date(2026, 12, 10)  # quinta-feira, dia útil
    uteis = workdays_in_range(date(2026, 12, 1), month_end(dia), CAL)
    assert prorated_goal({"2026-12": 2100.0}, dia, dia, CAL) == pytest.approx(2100.0 / uteis)


def test_meta_proporcional_sem_meta_no_intervalo_e_none():
    from src.modules.dashboard.domain.goals import prorated_goal

    assert prorated_goal({"2026-01": 10.0}, date(2026, 12, 1), date(2026, 12, 31), CAL) is None
