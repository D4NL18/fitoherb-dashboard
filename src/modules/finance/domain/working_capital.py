"""Domínio puro de Capital de Giro: PMR, PMP, PME, Ciclo Financeiro e NCG (P-164)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.modules.finance.domain.cash_flow import round_money


@dataclass(frozen=True)
class WorkingCapitalInput:
    contas_a_receber_liquido: Decimal
    estoques: Decimal
    fornecedores: Decimal
    receita_90d: Decimal
    cmv_90d: Decimal
    window_days: int = 90


@dataclass(frozen=True)
class WorkingCapitalResult:
    pmr_dias: Decimal
    pmp_dias: Decimal
    pme_dias: Decimal
    ciclo_operacional_dias: Decimal
    ciclo_financeiro_dias: Decimal
    ativo_circulante_operacional: Decimal
    passivo_circulante_operacional: Decimal
    ncg: Decimal


def compute_working_capital(inp: WorkingCapitalInput) -> WorkingCapitalResult:
    days = Decimal(str(inp.window_days))
    rec = abs(inp.receita_90d)
    cmv = abs(inp.cmv_90d)

    pmr = round_money((inp.contas_a_receber_liquido / rec) * days) if rec > Decimal("0.00") else Decimal("0.00")
    pme = round_money((inp.estoques / cmv) * days) if cmv > Decimal("0.00") else Decimal("0.00")
    pmp = round_money((inp.fornecedores / cmv) * days) if cmv > Decimal("0.00") else Decimal("0.00")

    ciclo_op = round_money(pme + pmr)
    ciclo_fin = round_money(ciclo_op - pmp)
    aco = round_money(inp.contas_a_receber_liquido + inp.estoques)
    pco = round_money(inp.fornecedores)
    ncg = round_money(aco - pco)

    return WorkingCapitalResult(
        pmr_dias=pmr,
        pmp_dias=pmp,
        pme_dias=pme,
        ciclo_operacional_dias=ciclo_op,
        ciclo_financeiro_dias=ciclo_fin,
        ativo_circulante_operacional=aco,
        passivo_circulante_operacional=pco,
        ncg=ncg,
    )
