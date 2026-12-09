"""Domínio puro de Fluxo de Caixa Direto e Projeção 13 Semanas (P-152, P-159, P-160)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from src.modules.finance.domain.account_mapping import MappingCatalog

TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")
UNCLASSIFIED_ALERT_THRESHOLD_PCT = Decimal("2.00")


def round_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class BankAccountBalance:
    id: int
    descricao: str
    saldo: Decimal
    ultima_movimentacao: Optional[str]


@dataclass(frozen=True)
class CashMovementRecord:
    mes: str  # YYYY-MM
    historico_id: int
    descricao: str
    valor: Decimal


@dataclass(frozen=True)
class CashFlowLineItem:
    grupo: str
    linha: str
    valor: Decimal
    origem: str


@dataclass(frozen=True)
class MonthlyCashFlow:
    mes: str
    saldo_inicial: Decimal
    fco: Decimal
    fci: Decimal
    fcf: Decimal
    nao_classificado: Decimal
    variacao_liquida: Decimal
    saldo_final: Decimal
    percentual_nao_classificado: Decimal
    alerta_nao_classificado: bool
    linhas: List[CashFlowLineItem]


@dataclass(frozen=True)
class BalanceControlCheck:
    saldo_calculado: Decimal
    saldo_bancario: Decimal
    diferenca: Decimal
    tolerancia: Decimal
    fechou: bool


@dataclass(frozen=True)
class DirectCashFlowResult:
    saldo_atual_contas: Decimal
    contas: List[BankAccountBalance]
    meses: List[MonthlyCashFlow]
    controle_reconciliacao: BalanceControlCheck


def compute_direct_cash_flow(
    movements: List[CashMovementRecord],
    accounts: List[BankAccountBalance],
    initial_balance: Decimal,
    catalog: MappingCatalog,
    tolerance: Decimal = Decimal("1.00"),
) -> DirectCashFlowResult:
    saldo_bancario = round_money(sum((a.saldo for a in accounts), Decimal("0.00")))
    by_month: Dict[str, List[CashMovementRecord]] = defaultdict(list)
    for mov in movements:
        by_month[mov.mes].append(mov)

    meses_result: List[MonthlyCashFlow] = []
    running_balance = round_money(initial_balance)

    for mes in sorted(by_month.keys()):
        fco = Decimal("0.00")
        fci = Decimal("0.00")
        fcf = Decimal("0.00")
        nao_class = Decimal("0.00")
        abs_total = Decimal("0.00")
        abs_nao_class = Decimal("0.00")
        line_buckets: Dict[Tuple[str, str, str], Decimal] = defaultdict(lambda: Decimal("0.00"))

        for mov in by_month[mes]:
            val = round_money(mov.valor)
            abs_total += abs(val)
            rule = catalog.resolve("HISTORICO", mov.historico_id)
            if rule is None or rule.grupo_dfc == "NAO_CLASSIFICADO":
                nao_class += val
                abs_nao_class += abs(val)
                line_buckets[("NAO_CLASSIFICADO", mov.descricao or f"Histórico {mov.historico_id}", "NAO_MAPEADO")] += val
            else:
                if rule.grupo_dfc == "FCO":
                    fco += val
                elif rule.grupo_dfc == "FCI":
                    fci += val
                elif rule.grupo_dfc == "FCF":
                    fcf += val
                else:
                    nao_class += val
                    abs_nao_class += abs(val)
                line_buckets[(rule.grupo_dfc, rule.linha_dre, rule.origem)] += val

        fco = round_money(fco)
        fci = round_money(fci)
        fcf = round_money(fcf)
        nao_class = round_money(nao_class)
        variacao = round_money(fco + fci + fcf + nao_class)
        saldo_inicial = running_balance
        saldo_final = round_money(saldo_inicial + variacao)
        running_balance = saldo_final

        pct_nao_class = (
            round_money((abs_nao_class / abs_total) * HUNDRED) if abs_total > Decimal("0.00") else Decimal("0.00")
        )
        linhas = [
            CashFlowLineItem(grupo=g, linha=l, valor=round_money(v), origem=o)
            for (g, l, o), v in sorted(line_buckets.items(), key=lambda item: abs(item[1]), reverse=True)
        ]
        meses_result.append(
            MonthlyCashFlow(
                mes=mes,
                saldo_inicial=saldo_inicial,
                fco=fco,
                fci=fci,
                fcf=fcf,
                nao_classificado=nao_class,
                variacao_liquida=variacao,
                saldo_final=saldo_final,
                percentual_nao_classificado=pct_nao_class,
                alerta_nao_classificado=pct_nao_class > UNCLASSIFIED_ALERT_THRESHOLD_PCT,
                linhas=linhas,
            )
        )

    saldo_calculado = running_balance
    diferenca = round_money(saldo_calculado - saldo_bancario)
    controle = BalanceControlCheck(
        saldo_calculado=saldo_calculado,
        saldo_bancario=saldo_bancario,
        diferenca=diferenca,
        tolerancia=round_money(tolerance),
        fechou=abs(diferenca) <= round_money(tolerance),
    )
    return DirectCashFlowResult(
        saldo_atual_contas=saldo_bancario,
        contas=accounts,
        meses=meses_result,
        controle_reconciliacao=controle,
    )


@dataclass(frozen=True)
class OpenTitleRecord:
    vencimento: date
    valor: Decimal  # positivo para RECEBER, negativo para PAGAR
    tipo: str  # RECEBER | PAGAR
    categoria: str = "Títulos em Aberto"
    qtd_titulos: int = 1


@dataclass(frozen=True)
class ProjectionLineItem:
    tipo: str  # ENTRADA | SAIDA
    categoria: str
    qtd_titulos: int
    valor: Decimal


@dataclass(frozen=True)
class DailyProjectionItem:
    data: date
    entradas: Decimal
    saidas: Decimal
    saldo_dia: Decimal


@dataclass(frozen=True)
class WeeklyProjectionPoint:
    semana: str
    inicio: date
    fim: date
    entradas_previstas: Decimal
    saidas_previstas: Decimal
    saldo_liquido_semana: Decimal
    saldo_acumulado: Decimal
    alerta_negativo: bool
    linhas: List[ProjectionLineItem]
    dias: List[DailyProjectionItem]


@dataclass(frozen=True)
class CashFlowProjectionResult:
    cenario: str
    saldo_inicial: Decimal
    saldo_minimo_projetado: Decimal
    semana_saldo_minimo: str
    semanas_negativas: List[str]
    atraso_medio_dias: int
    haircut_inadimplencia_pct: Decimal
    semanas: List[WeeklyProjectionPoint]


def compute_cash_flow_projection(
    initial_balance: Decimal,
    titles: List[OpenTitleRecord],
    reference_date: date,
    weeks: int = 13,
    scenario: str = "nominal",
    delay_days: int = 7,
    haircut_pct: Decimal = Decimal("4.50"),
) -> CashFlowProjectionResult:
    start_of_week = reference_date - timedelta(days=reference_date.weekday())
    eff_delay = delay_days if scenario == "conservador" else 0
    eff_haircut = haircut_pct if scenario == "conservador" else Decimal("0.00")
    keep_factor = (HUNDRED - eff_haircut) / HUNDRED

    entradas_by_idx: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    saidas_by_idx: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    lines_by_idx: Dict[int, Dict[Tuple[str, str], List]] = defaultdict(dict)
    days_by_idx: Dict[int, Dict[date, List[Decimal]]] = defaultdict(dict)

    for title in titles:
        eff_date = title.vencimento
        eff_val = round_money(title.valor)
        if title.tipo == "RECEBER":
            eff_date = eff_date + timedelta(days=eff_delay)
            eff_val = round_money(abs(eff_val) * keep_factor)
            idx = max(0, (eff_date - start_of_week).days // 7)
            if idx < weeks:
                entradas_by_idx[idx] += eff_val
                lk = ("ENTRADA", title.categoria or "Recebimentos")
                if lk not in lines_by_idx[idx]:
                    lines_by_idx[idx][lk] = [Decimal("0.00"), 0]
                lines_by_idx[idx][lk][0] += eff_val
                lines_by_idx[idx][lk][1] += int(title.qtd_titulos)
                day_bucket = days_by_idx[idx].setdefault(eff_date, [Decimal("0.00"), Decimal("0.00")])
                day_bucket[0] += eff_val
        else:
            eff_val = -abs(eff_val)
            idx = max(0, (eff_date - start_of_week).days // 7)
            if idx < weeks:
                saidas_by_idx[idx] += eff_val
                lk = ("SAIDA", title.categoria or "Pagamentos")
                if lk not in lines_by_idx[idx]:
                    lines_by_idx[idx][lk] = [Decimal("0.00"), 0]
                lines_by_idx[idx][lk][0] += eff_val
                lines_by_idx[idx][lk][1] += int(title.qtd_titulos)
                day_bucket = days_by_idx[idx].setdefault(eff_date, [Decimal("0.00"), Decimal("0.00")])
                day_bucket[1] += eff_val

    running = round_money(initial_balance)
    semanas: List[WeeklyProjectionPoint] = []
    min_balance: Optional[Decimal] = None
    min_week = ""
    neg_weeks: List[str] = []

    for i in range(weeks):
        w_start = start_of_week + timedelta(days=i * 7)
        w_end = w_start + timedelta(days=6)
        iso = w_start.isocalendar()
        label = f"{iso.year}-W{iso.week:02d}"
        ent = round_money(entradas_by_idx[i])
        sai = round_money(saidas_by_idx[i])
        liq = round_money(ent + sai)
        running = round_money(running + liq)
        is_neg = running < Decimal("0.00")
        if is_neg:
            neg_weeks.append(label)
        if min_balance is None or running < min_balance:
            min_balance = running
            min_week = label

        week_lines = [
            ProjectionLineItem(
                tipo=tipo,
                categoria=cat,
                qtd_titulos=qtd,
                valor=round_money(val),
            )
            for (tipo, cat), (val, qtd) in sorted(
                lines_by_idx[i].items(),
                key=lambda item: (0 if item[0][0] == "ENTRADA" else 1, -abs(item[1][0])),
            )
        ]
        week_days = [
            DailyProjectionItem(
                data=dt,
                entradas=round_money(vals[0]),
                saidas=round_money(vals[1]),
                saldo_dia=round_money(vals[0] + vals[1]),
            )
            for dt, vals in sorted(days_by_idx[i].items())
        ]

        semanas.append(
            WeeklyProjectionPoint(
                semana=label,
                inicio=w_start,
                fim=w_end,
                entradas_previstas=ent,
                saidas_previstas=sai,
                saldo_liquido_semana=liq,
                saldo_acumulado=running,
                alerta_negativo=is_neg,
                linhas=week_lines,
                dias=week_days,
            )
        )

    return CashFlowProjectionResult(
        cenario=scenario,
        saldo_inicial=round_money(initial_balance),
        saldo_minimo_projetado=min_balance if min_balance is not None else round_money(initial_balance),
        semana_saldo_minimo=min_week,
        semanas_negativas=neg_weeks,
        atraso_medio_dias=eff_delay,
        haircut_inadimplencia_pct=round_money(eff_haircut),
        semanas=semanas,
    )
