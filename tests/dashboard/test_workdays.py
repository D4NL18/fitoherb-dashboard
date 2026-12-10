"""Testes de dias úteis e feriados (P-177) usando o config/holidays.json versionado."""
from datetime import date

from src.modules.dashboard.domain.workdays import (
    HolidayCalendar,
    is_workday,
    load_holidays,
    month_end,
    workdays_in_range,
    workdays_left_including_today,
)

CAL = load_holidays()


def test_calendario_cobre_2025_a_2027_com_feriados_de_salvador():
    for year in (2025, 2026, 2027):
        for day in ((6, 24), (7, 2), (12, 8), (12, 25), (1, 1)):
            assert CAL.is_holiday(date(year, *day)), (year, day)


def test_carnaval_e_sexta_santa_de_2026():
    assert CAL.is_holiday(date(2026, 2, 16)) and CAL.is_holiday(date(2026, 2, 17))
    assert CAL.is_holiday(date(2026, 4, 3))


def test_fim_de_semana_e_feriado_nao_sao_uteis():
    assert not is_workday(date(2026, 12, 12), CAL)  # sábado
    assert not is_workday(date(2026, 12, 13), CAL)  # domingo
    assert not is_workday(date(2026, 12, 8), CAL)  # terça, N. Sra. da Conceição da Praia
    assert is_workday(date(2026, 12, 10), CAL)


def test_workdays_in_range_dezembro_2026():
    # Dezembro/2026: 23 dias seg–sex, menos 08/12 e 25/12 = 21
    assert workdays_in_range(date(2026, 12, 1), date(2026, 12, 31), CAL) == 21


def test_workdays_left_including_today():
    # 10/12 (qui) até 31/12: 10,11,14-18,21-24,28-31 (25 é feriado) = 2+5+4+4 = 15
    assert workdays_left_including_today(date(2026, 12, 10), CAL) == 15


def test_workdays_left_em_fim_de_semana_nao_conta_hoje():
    assert workdays_left_including_today(date(2026, 12, 12), CAL) == 13  # sábado: 14-18,21-24,28-31


def test_workdays_left_no_ultimo_dia_util_do_mes_e_um():
    assert workdays_left_including_today(date(2026, 12, 31), CAL) == 1


def test_workdays_left_ultimo_dia_do_mes_em_sabado_e_zero():
    assert workdays_left_including_today(date(2026, 10, 31), CAL) == 0  # 31/10/2026 é sábado


def test_month_end_bissexto():
    assert month_end(date(2028, 2, 10)) == date(2028, 2, 29)


def test_calendario_vazio_so_considera_fim_de_semana():
    empty = HolidayCalendar(frozenset())
    assert is_workday(date(2026, 12, 8), empty)
