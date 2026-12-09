"""Domínio puro de Balanço Patrimonial Gerencial e PDD por Aging (P-162, P-163)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

from src.modules.finance.domain.cash_flow import HUNDRED, round_money

DEFAULT_PDD_RATES: Dict[str, Decimal] = {
    "0_A_VENCER": Decimal("0.00"),
    "1_1_30D": Decimal("1.00"),
    "2_31_90D": Decimal("5.00"),
    "3_91_180D": Decimal("30.00"),
    "4_MAIS_180D": Decimal("100.00"),
}


@dataclass(frozen=True)
class AgingBucketInput:
    codigo: str
    faixa: str
    valor_bruto: Decimal


@dataclass(frozen=True)
class AgingBucketResult:
    codigo: str
    faixa: str
    valor_bruto: Decimal
    percentual_pdd: Decimal
    valor_pdd: Decimal


@dataclass(frozen=True)
class BalanceSheetInput:
    data_referencia: date
    caixa_e_bancos: Decimal
    aging_recebiveis: List[AgingBucketInput]
    estoques: Decimal
    tributos_a_recuperar: Decimal
    fornecedores: Decimal
    obrigacoes_fiscais: Decimal
    origem_historico: str = "POSICAO_ATUAL"


@dataclass(frozen=True)
class CurrentAssets:
    caixa_e_bancos: Decimal
    contas_a_receber_bruto: Decimal
    pdd_estimada: Decimal
    contas_a_receber_liquido: Decimal
    estoques: Decimal
    tributos_a_recuperar: Decimal
    total: Decimal


@dataclass(frozen=True)
class CurrentLiabilities:
    fornecedores: Decimal
    obrigacoes_fiscais: Decimal
    total: Decimal


@dataclass(frozen=True)
class BalanceSheetResult:
    data_referencia: date
    origem_historico: str
    ativo_circulante: CurrentAssets
    imobilizado: Optional[Decimal]
    total_ativo: Decimal
    passivo_circulante: CurrentLiabilities
    emprestimos: Optional[Decimal]
    total_passivo: Decimal
    pl_residuo: Decimal
    capital_social: Optional[Decimal]
    equacao_fechada: bool
    aging_recebiveis: List[AgingBucketResult]


def compute_balance_sheet(
    inp: BalanceSheetInput,
    pdd_rates: Optional[Dict[str, Decimal]] = None,
) -> BalanceSheetResult:
    rates = pdd_rates or DEFAULT_PDD_RATES
    aging_results: List[AgingBucketResult] = []
    cr_bruto = Decimal("0.00")
    pdd_total = Decimal("0.00")

    for bucket in inp.aging_recebiveis:
        bruto = round_money(bucket.valor_bruto)
        pct = rates.get(bucket.codigo, Decimal("0.00"))
        pdd_val = -round_money(bruto * (pct / HUNDRED))
        cr_bruto += bruto
        pdd_total += pdd_val
        aging_results.append(
            AgingBucketResult(
                codigo=bucket.codigo,
                faixa=bucket.faixa,
                valor_bruto=bruto,
                percentual_pdd=round_money(pct),
                valor_pdd=pdd_val,
            )
        )

    cr_bruto = round_money(cr_bruto)
    pdd_total = round_money(pdd_total)
    cr_liq = round_money(cr_bruto + pdd_total)
    caixa = round_money(inp.caixa_e_bancos)
    estoques = round_money(inp.estoques)
    trib_rec = round_money(inp.tributos_a_recuperar)
    ac_total = round_money(caixa + cr_liq + estoques + trib_rec)

    fornec = round_money(inp.fornecedores)
    obrig_fisc = round_money(inp.obrigacoes_fiscais)
    pc_total = round_money(fornec + obrig_fisc)

    total_ativo = ac_total
    total_passivo = pc_total
    pl_residuo = round_money(total_ativo - total_passivo)
    equacao_fechada = total_ativo == round_money(total_passivo + pl_residuo)

    return BalanceSheetResult(
        data_referencia=inp.data_referencia,
        origem_historico=inp.origem_historico,
        ativo_circulante=CurrentAssets(
            caixa_e_bancos=caixa,
            contas_a_receber_bruto=cr_bruto,
            pdd_estimada=pdd_total,
            contas_a_receber_liquido=cr_liq,
            estoques=estoques,
            tributos_a_recuperar=trib_rec,
            total=ac_total,
        ),
        imobilizado=None,
        total_ativo=total_ativo,
        passivo_circulante=CurrentLiabilities(
            fornecedores=fornec,
            obrigacoes_fiscais=obrig_fisc,
            total=pc_total,
        ),
        emprestimos=None,
        total_passivo=total_passivo,
        pl_residuo=pl_residuo,
        capital_social=None,
        equacao_fechada=equacao_fechada,
        aging_recebiveis=aging_results,
    )
