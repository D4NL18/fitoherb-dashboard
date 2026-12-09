"""Domínio puro de Reconciliação DFC × DRE (P-161)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.modules.finance.domain.cash_flow import round_money


@dataclass(frozen=True)
class DfcDreReconciliationItem:
    mes: str
    fco_direto: Decimal
    ebitda: Decimal
    delta_ncg: Decimal
    fco_indireto_estimado: Decimal
    diferenca_reconciliacao: Decimal


def compute_dfc_dre_reconciliation(
    mes: str,
    fco_direto: Decimal,
    ebitda: Decimal,
    delta_ncg: Decimal = Decimal("0.00"),
) -> DfcDreReconciliationItem:
    fco_d = round_money(fco_direto)
    eb = round_money(ebitda)
    d_ncg = round_money(delta_ncg)
    fco_ind = round_money(eb - d_ncg)
    dif = round_money(fco_d - fco_ind)
    return DfcDreReconciliationItem(
        mes=mes,
        fco_direto=fco_d,
        ebitda=eb,
        delta_ncg=d_ncg,
        fco_indireto_estimado=fco_ind,
        diferenca_reconciliacao=dif,
    )
