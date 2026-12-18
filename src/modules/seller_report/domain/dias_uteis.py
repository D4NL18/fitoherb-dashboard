"""Calendário de dias úteis do Dashboard Mensal de Vendedores (P-450). Funções puras, sem banco.

O padrão é segunda a sexta menos os 15 feriados de Lauro de Freitas/BA (13 fixos + Sexta-feira Santa +
Dia do Comerciário na 3ª segunda-feira de outubro). Pontos facultativos (Carnaval, Cinzas, Corpus Christi,
28/10, 24/12, 31/12) contam como dias úteis.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable, List, Sequence, Tuple

from src.modules.seller_report.domain.exceptions import CorpoInvalido

NACIONAL = "nacional"
ESTADUAL = "estadual"
MUNICIPAL = "municipal"
CONVENCAO = "convencao"
EXTRA = "extra"

SABADO = 5
DOMINGO = 6
SEGUNDA = 0
DIAS_ATE_SEXTA_SANTA = 2
MES_COMERCIARIO = 10
SEMANA_COMERCIARIO = 3

MENSAGEM_DIAS_INVALIDOS = "Escolha pelo menos um dia útil, sem repetição, todos dentro do mês de referência."

# Feriados de data fixa em Lauro de Freitas/BA (mês, dia, nome, âmbito)
FERIADOS_FIXOS: Tuple[Tuple[int, int, str, str], ...] = (
    (1, 1, "Confraternização Universal", NACIONAL),
    (1, 15, "Santo Amaro de Ipitanga (padroeiro)", MUNICIPAL),
    (4, 21, "Tiradentes", NACIONAL),
    (5, 1, "Dia do Trabalho", NACIONAL),
    (6, 24, "São João", MUNICIPAL),
    (7, 2, "Independência da Bahia", ESTADUAL),
    (7, 31, "Emancipação de Lauro de Freitas / Santo Inácio de Loyola", MUNICIPAL),
    (9, 7, "Independência do Brasil", NACIONAL),
    (10, 12, "Nossa Senhora Aparecida", NACIONAL),
    (11, 2, "Finados", NACIONAL),
    (11, 15, "Proclamação da República", NACIONAL),
    (11, 20, "Zumbi e Consciência Negra", NACIONAL),
    (12, 25, "Natal", NACIONAL),
)


@dataclass(frozen=True)
class Feriado:
    data: date
    nome: str
    ambito: str  # nacional | estadual | municipal | convencao | extra


def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)


def _terceira_segunda(ano: int, mes: int) -> date:
    primeiro = date(ano, mes, 1)
    ate_segunda = (SEGUNDA - primeiro.weekday()) % 7
    return primeiro + timedelta(days=ate_segunda + 7 * (SEMANA_COMERCIARIO - 1))


def _feriados_do_ano(ano: int) -> List[Feriado]:
    """Os 15 feriados oficiais de Lauro de Freitas/BA."""
    lista = [Feriado(date(ano, mes, dia), nome, ambito) for mes, dia, nome, ambito in FERIADOS_FIXOS]
    lista.append(Feriado(pascoa(ano) - timedelta(days=DIAS_ATE_SEXTA_SANTA), "Sexta-feira Santa", NACIONAL))
    lista.append(
        Feriado(
            _terceira_segunda(ano, MES_COMERCIARIO),
            "Dia do Comerciário (folga da convenção coletiva)",
            CONVENCAO,
        )
    )
    return lista


def feriados(ano: int, mes: int, extras: Iterable[Tuple[date, str]] = ()) -> List[Feriado]:
    """Feriados do mês em Lauro de Freitas (+ extras opcionais), em ordem de data."""
    por_data = {f.data: f for f in _feriados_do_ano(ano) if f.data.month == mes}
    for data_extra, nome in extras:
        if data_extra.year == ano and data_extra.month == mes and data_extra not in por_data:
            por_data[data_extra] = Feriado(data_extra, nome, EXTRA)
    return [por_data[d] for d in sorted(por_data)]


def eh_fim_de_semana(dia: date) -> bool:
    """Regime seg–sex: sábado e domingo são repouso."""
    return dia.weekday() in (SABADO, DOMINGO)


def dias_padrao(ano: int, mes: int, extras: Iterable[Tuple[date, str]] = ()) -> Tuple[date, ...]:
    """Segunda a sexta do mês menos os feriados."""
    datas_de_feriado = {f.data for f in feriados(ano, mes, extras)}
    total_dias = calendar.monthrange(ano, mes)[1]
    return tuple(
        dia
        for numero in range(1, total_dias + 1)
        for dia in (date(ano, mes, numero),)
        if not eh_fim_de_semana(dia) and dia not in datas_de_feriado
    )


def dias_decorridos(dias_uteis: Sequence[date], data_ref: date) -> int:
    """Quantidade de dias úteis marcados até `data_ref` (inclusive)."""
    return sum(1 for dia in dias_uteis if dia <= data_ref)


def validar(dias: Sequence[date], ano: int, mes: int) -> Tuple[date, ...]:
    """Valida a seleção do usuário: não vazia, sem repetição e toda dentro do mês."""
    do_mes = all((dia.year, dia.month) == (ano, mes) for dia in dias)
    if dias and do_mes and len(set(dias)) == len(dias):
        return tuple(sorted(dias))
    raise CorpoInvalido(MENSAGEM_DIAS_INVALIDOS, {"campos": ["business_days"]})
