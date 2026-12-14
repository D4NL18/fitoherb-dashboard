"""Montagem das respostas de pedidos do dia: lista de pedidos em aberto (por etapa) e pedidos por pessoa e papel."""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Sequence

from src.modules.dashboard.domain.order_stages import STAGE_LEGEND, stage_of
from src.modules.dashboard.repository.records import OpenOrderRow, PersonOrdersRow

TOP_PEOPLE_PER_ROLE = 30
ROLE_LABELS: Dict[str, str] = {
    "OPERATOR": "Digitação",
    "SELLER": "Vendedor",
    "SEPARATOR": "Separação",
    "CHECKER": "Conferência",
    "PACKER": "Embalagem",
}
NOT_ASSIGNED = ""


def _started_time(row: OpenOrderRow, day: date) -> str | None:
    """Hora de início (HH:MM) só quando o início é do próprio dia: pedidos reabertos trazem datas antigas."""
    started = row.started_at
    return started.strftime("%H:%M") if started is not None and started.date() == day else None


def build_open_orders(rows: Sequence[OpenOrderRow], day: date) -> dict:
    """Etapas (na ordem do fluxo, com contagem e valor) e a lista de pedidos em aberto de hoje."""
    orders: List[dict] = []
    totals: Dict[str, List[float]] = {status: [0, 0.0] for status in STAGE_LEGEND}
    for row in rows:
        stage = stage_of(row.status)
        if stage is None:
            continue
        totals[row.status.strip()][0] += 1
        totals[row.status.strip()][1] += row.total
        orders.append({
            "number": row.number,
            "stage": stage[0],
            "customer": row.customer,
            "seller": row.seller,
            "operator": row.operator or None,
            "separator": row.separator or None,
            "checker": row.checker or None,
            "packer": row.packer or None,
            "total": round(row.total, 2),
            "started_at": _started_time(row, day),
        })
    stages = [
        {"stage": code, "label": label, "count": int(totals[status][0]), "total": round(totals[status][1], 2)}
        for status, (code, label) in STAGE_LEGEND.items()
        if totals[status][0] > 0
    ]
    return {"stages": stages, "orders": orders}


def build_people_metrics(rows: Sequence[PersonOrdersRow]) -> dict:
    """Pedidos de hoje por pessoa, agrupados por papel (digitação, venda, separação, conferência, embalagem)."""
    roles: List[dict] = []
    for role, label in ROLE_LABELS.items():
        people = sorted((r for r in rows if r.role == role), key=lambda r: (-r.orders, -r.total, r.person))
        if not people:
            continue
        roles.append({
            "role": role,
            "label": label,
            "people": [{"name": r.person, "orders": r.orders, "total": round(r.total, 2)} for r in people[:TOP_PEOPLE_PER_ROLE]],
        })
    return {"roles": roles}
