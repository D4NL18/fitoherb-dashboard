"""Testes do calendário de dias úteis e feriados de Lauro de Freitas (P-450)."""
from __future__ import annotations

from datetime import date

import pytest

from src.modules.seller_report.domain import dias_uteis
from src.modules.seller_report.domain.exceptions import CorpoInvalido


def test_pascoa_e_sexta_feira_santa_2026():
    assert dias_uteis.pascoa(2026) == date(2026, 4, 5)
    abril_feriados = dias_uteis.feriados(2026, 4)
    datas = {f.data: f.nome for f in abril_feriados}
    assert date(2026, 4, 3) in datas  # Sexta-feira Santa
    assert date(2026, 4, 21) in datas  # Tiradentes


def test_dia_do_comerciario_terceira_segunda_outubro():
    outubro_feriados = dias_uteis.feriados(2026, 10)
    datas = {f.data for f in outubro_feriados}
    # Outubro 2026 começa na quinta (1/10); 1ª seg = 5/10, 2ª = 12/10, 3ª = 19/10
    assert date(2026, 10, 19) in datas
    assert date(2026, 10, 12) in datas


def test_dias_padrao_exclui_fins_de_semana_e_feriados_lauro_de_freitas():
    dias_jan = dias_uteis.dias_padrao(2026, 1)
    assert all(d.weekday() < 5 for d in dias_jan)
    assert date(2026, 1, 1) not in dias_jan   # Confraternização Universal
    assert date(2026, 1, 15) not in dias_jan  # Santo Amaro de Ipitanga
    assert date(2026, 1, 2) in dias_jan


def test_dias_decorridos_conta_ate_data_ref_inclusive():
    dias = [date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4), date(2026, 3, 5)]
    assert dias_uteis.dias_decorridos(dias, date(2026, 3, 1)) == 0
    assert dias_uteis.dias_decorridos(dias, date(2026, 3, 3)) == 2
    assert dias_uteis.dias_decorridos(dias, date(2026, 3, 10)) == 4


def test_validar_dias_uteis_rejeita_vazio_repetido_ou_fora_do_mes():
    with pytest.raises(CorpoInvalido):
        dias_uteis.validar([], 2026, 3)
    with pytest.raises(CorpoInvalido):
        dias_uteis.validar([date(2026, 3, 2), date(2026, 3, 2)], 2026, 3)
    with pytest.raises(CorpoInvalido):
        dias_uteis.validar([date(2026, 3, 2), date(2026, 4, 1)], 2026, 3)
    assert dias_uteis.validar([date(2026, 3, 5), date(2026, 3, 2)], 2026, 3) == (
        date(2026, 3, 2),
        date(2026, 3, 5),
    )
