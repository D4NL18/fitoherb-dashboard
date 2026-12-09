"""Domínio puro de DRE Gerencial (P-154 a P-158)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional

from src.modules.finance.domain.cash_flow import (
    HUNDRED,
    UNCLASSIFIED_ALERT_THRESHOLD_PCT,
    round_money,
)

# Alíquotas estimadas de IRPJ + CSLL (P-158 / F0 H4)
PRESUMIDO_IRPJ_CSLL_RATE = Decimal("0.0339")  # 2.17% IRPJ + 1.22% CSLL (ParametrosCusto)
REAL_IRPJ_CSLL_RATE = Decimal("0.34")         # 25% IRPJ + 9% CSLL sobre LAIR positivo
SIMPLES_IRPJ_CSLL_RATE = Decimal("0.00")      # Embutido no DAS sobre faturamento


@dataclass(frozen=True)
class MonthlyDreInput:
    mes: str  # YYYY-MM
    receita_bruta: Decimal
    devolucoes: Decimal              # negativo
    impostos_sobre_vendas: Decimal   # negativo
    cmv: Decimal                     # negativo (CMV líquido de crédito ICMS)
    desp_comerciais: Decimal         # negativo
    desp_logisticas: Decimal         # negativo
    desp_administrativas: Decimal    # negativo
    desp_pessoal: Decimal            # negativo
    desp_nao_classificadas: Decimal  # negativo
    resultado_financeiro: Decimal    # positivo ou negativo
    cmv_bruto_nota: Optional[Decimal] = None  # negativo (custo nota bruto p/ Margem Comercial)


@dataclass(frozen=True)
class OperatingExpensesBreakdown:
    comerciais: Decimal
    logisticas: Decimal
    administrativas: Decimal
    pessoal: Decimal
    nao_classificadas: Decimal
    total: Decimal


@dataclass(frozen=True)
class MonthlyDreResult:
    mes: str
    receita_bruta: Decimal
    devolucoes: Decimal
    impostos_sobre_vendas: Decimal
    receita_liquida: Decimal
    cmv: Decimal
    lucro_bruto: Decimal
    margem_bruta_pct: Decimal
    margem_comercial_pct: Decimal
    despesas_operacionais: OperatingExpensesBreakdown
    ebitda: Decimal
    margem_ebitda_pct: Decimal
    depreciacao_amortizacao: Decimal
    ebit: Decimal
    resultado_financeiro: Decimal
    lair: Decimal
    irpj_csll_estimado: Decimal
    lucro_liquido: Decimal
    margem_liquida_pct: Decimal
    variacao_mom_receita_pct: Optional[Decimal]
    variacao_yoy_receita_pct: Optional[Decimal]
    percentual_nao_classificado: Decimal
    alerta_nao_classificado: bool


@dataclass(frozen=True)
class IncomeStatementResult:
    regime_tributario: str
    metodo_cmv: str
    premissas: List[str]
    meses: List[MonthlyDreResult]


def _prev_month(mes: str) -> str:
    year, month = int(mes[:4]), int(mes[5:7])
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def _prev_year_month(mes: str) -> str:
    year, month = int(mes[:4]), int(mes[5:7])
    return f"{year - 1:04d}-{month:02d}"


def _pct_variation(current: Decimal, previous: Optional[Decimal]) -> Optional[Decimal]:
    if previous is None or previous == Decimal("0.00"):
        return None
    return round_money(((current - previous) / abs(previous)) * HUNDRED)


def _estimate_irpj_csll(regime: str, rol: Decimal, lair: Decimal) -> Decimal:
    if regime == "presumido":
        return -round_money(max(Decimal("0.00"), rol) * PRESUMIDO_IRPJ_CSLL_RATE)
    if regime == "real":
        return -round_money(max(Decimal("0.00"), lair) * REAL_IRPJ_CSLL_RATE)
    return Decimal("0.00")


def compute_income_statement(
    inputs: List[MonthlyDreInput],
    regime: str = "presumido",
    visible_months: Optional[List[str]] = None,
) -> IncomeStatementResult:
    sorted_inputs = sorted(inputs, key=lambda x: x.mes)
    rol_by_month: Dict[str, Decimal] = {}
    for item in sorted_inputs:
        rol_by_month[item.mes] = round_money(item.receita_bruta + item.devolucoes + item.impostos_sobre_vendas)

    visible_set = set(visible_months) if visible_months is not None else None
    results: List[MonthlyDreResult] = []

    for item in sorted_inputs:
        if visible_set is not None and item.mes not in visible_set:
            continue

        rb = round_money(item.receita_bruta)
        dev = round_money(item.devolucoes)
        imp = round_money(item.impostos_sobre_vendas)
        rol = rol_by_month[item.mes]
        cmv = round_money(item.cmv)
        cmv_nota = round_money(item.cmv_bruto_nota) if item.cmv_bruto_nota is not None else cmv
        lb = round_money(rol + cmv)
        mb_pct = round_money((lb / rol) * HUNDRED) if rol > Decimal("0.00") else Decimal("0.00")
        mc_pct = round_money(((rb + cmv_nota) / rb) * HUNDRED) if rb > Decimal("0.00") else Decimal("0.00")

        desp_total = round_money(
            item.desp_comerciais
            + item.desp_logisticas
            + item.desp_administrativas
            + item.desp_pessoal
            + item.desp_nao_classificadas
        )
        desp = OperatingExpensesBreakdown(
            comerciais=round_money(item.desp_comerciais),
            logisticas=round_money(item.desp_logisticas),
            administrativas=round_money(item.desp_administrativas),
            pessoal=round_money(item.desp_pessoal),
            nao_classificadas=round_money(item.desp_nao_classificadas),
            total=desp_total,
        )

        ebitda = round_money(lb + desp_total)
        m_ebitda = round_money((ebitda / rol) * HUNDRED) if rol > Decimal("0.00") else Decimal("0.00")
        da = Decimal("0.00")
        ebit = round_money(ebitda - da)
        rf = round_money(item.resultado_financeiro)
        lair = round_money(ebit + rf)
        irpj_csll = _estimate_irpj_csll(regime, rol, lair)
        ll = round_money(lair + irpj_csll)
        m_ll = round_money((ll / rol) * HUNDRED) if rol > Decimal("0.00") else Decimal("0.00")

        pct_nao_class = (
            round_money((abs(desp.nao_classificadas) / abs(desp_total)) * HUNDRED)
            if abs(desp_total) > Decimal("0.00")
            else Decimal("0.00")
        )

        results.append(
            MonthlyDreResult(
                mes=item.mes,
                receita_bruta=rb,
                devolucoes=dev,
                impostos_sobre_vendas=imp,
                receita_liquida=rol,
                cmv=cmv,
                lucro_bruto=lb,
                margem_bruta_pct=mb_pct,
                margem_comercial_pct=mc_pct,
                despesas_operacionais=desp,
                ebitda=ebitda,
                margem_ebitda_pct=m_ebitda,
                depreciacao_amortizacao=da,
                ebit=ebit,
                resultado_financeiro=rf,
                lair=lair,
                irpj_csll_estimado=irpj_csll,
                lucro_liquido=ll,
                margem_liquida_pct=m_ll,
                variacao_mom_receita_pct=_pct_variation(rol, rol_by_month.get(_prev_month(item.mes))),
                variacao_yoy_receita_pct=_pct_variation(rol, rol_by_month.get(_prev_year_month(item.mes))),
                percentual_nao_classificado=pct_nao_class,
                alerta_nao_classificado=pct_nao_class > UNCLASSIFIED_ALERT_THRESHOLD_PCT,
            )
        )

    return IncomeStatementResult(
        regime_tributario=regime,
        metodo_cmv="CustoPro_Mov líquido de crédito ICMS (Icm_Mov − CustoIcm_Mov)",
        premissas=[
            "Gerencial — não contábil (P-150).",
            "CMV apurado pelo custo histórico na venda (CustoPro_Mov) deduzido do crédito de ICMS embutido na compra (evita dupla contagem com ICMS sobre vendas).",
            "D&A = R$ 0,00 (imobilizado não disponível no MVP — ADR-009 D4).",
            f"IRPJ/CSLL estimados pelo regime tributário '{regime}' (P-158).",
        ],
        meses=results,
    )
