"""Legenda das etapas de `Status_CabPed` (hipótese D-01, confirmar com o usuário). Constante fácil de alterar:
basta ajustar `STAGE_LEGEND`; `IN_FLOW_STATUSES` e `COUNTED_STATUSES` derivam dela."""
from __future__ import annotations

from typing import Dict, List, Tuple

INVOICED_STATUS = "5"  # pedido faturado (já tem nota)

# status → (código da etapa, rótulo exibido). Ordem = ordem do fluxo.
STAGE_LEGEND: Dict[str, Tuple[str, str]] = {
    "0": ("DIGITACAO", "em digitação"),
    "1": ("ANALISE", "aguard. análise"),
    "2": ("SEPARACAO", "aguard. separação"),
    "3": ("EM_SEPARACAO", "em separação"),
    "4": ("CONFERENCIA", "em conferência"),
}

IN_FLOW_STATUSES: Tuple[str, ...] = tuple(STAGE_LEGEND.keys())  # a faturar
COUNTED_STATUSES: Tuple[str, ...] = IN_FLOW_STATUSES + (INVOICED_STATUS,)  # 'C', 'R' e 'A' ficam fora


def stage_of(status: str) -> Tuple[str, str] | None:
    """(código, rótulo) da etapa; `None` para status fora do fluxo."""
    return STAGE_LEGEND.get(str(status).strip())


def ordered_stages(counts: Dict[str, int]) -> List[Tuple[str, str, int]]:
    """Etapas com pelo menos 1 pedido, na ordem do fluxo."""
    result: List[Tuple[str, str, int]] = []
    for status, (code, label) in STAGE_LEGEND.items():
        if counts.get(status, 0) > 0:
            result.append((code, label, counts[status]))
    return result
