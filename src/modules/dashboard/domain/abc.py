"""Curva ABC (P-186): classes por faturamento acumulado 80/95 com a regra da fronteira. Funções puras."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from src.modules.dashboard.domain.constants import ABC_CLASS_A_LIMIT, ABC_CLASS_B_LIMIT

CENTS = 100
PCT_BASE = 100


@dataclass(frozen=True)
class AbcInput:
    """Item a classificar (código e nome já definidos pela camada de serviço)."""

    code: str
    name: str
    revenue: float
    supplier: Optional[str] = None


@dataclass(frozen=True)
class AbcItem:
    rank: int
    code: str
    name: str
    revenue: float
    share: float
    cumulative_share: float
    cls: str
    supplier: Optional[str] = None


def _to_cents(value: float) -> int:
    return int(round(value * CENTS))


def classify_by_previous(previous_cumulative_cents: int, total_cents: int) -> str:
    """Classe pelo acumulado ANTES do item: quem cruza a fronteira fica na classe da fronteira (79%→81% = A)."""
    scaled = previous_cumulative_cents * PCT_BASE
    if scaled < round(ABC_CLASS_A_LIMIT * PCT_BASE) * total_cents:
        return "A"
    if scaled < round(ABC_CLASS_B_LIMIT * PCT_BASE) * total_cents:
        return "B"
    return "C"


def _sorted_positive(items: Sequence[AbcInput]) -> List[Tuple[AbcInput, int]]:
    positive = [(item, _to_cents(item.revenue)) for item in items]
    positive = [(item, cents) for item, cents in positive if cents > 0]
    positive.sort(key=lambda pair: (-pair[1], pair[0].name, pair[0].code))
    return positive


def classify_abc(items: Sequence[AbcInput]) -> Tuple[List[AbcItem], Dict[str, int]]:
    """Ordena por faturamento líquido decrescente, exclui itens ≤ 0 e devolve itens + contagens A/B/C."""
    ordered = _sorted_positive(items)
    total_cents = sum(cents for _, cents in ordered)
    counts = {"A": 0, "B": 0, "C": 0}
    result: List[AbcItem] = []
    running = 0
    for index, (item, cents) in enumerate(ordered, start=1):
        cls = classify_by_previous(running, total_cents)
        running += cents
        counts[cls] += 1
        result.append(
            AbcItem(
                rank=index,
                code=item.code,
                name=item.name,
                revenue=cents / CENTS,
                share=round(cents / total_cents, 6),
                cumulative_share=round(running / total_cents, 6),
                cls=cls,
                supplier=item.supplier,
            )
        )
    return result, counts
