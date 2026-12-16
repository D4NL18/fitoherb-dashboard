"""Montagem de rankings, cidades e Curva ABC paginada (P-184, P-186) a partir de registros agregados. Sem I/O."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from src.modules.dashboard.domain.abc import AbcInput, AbcItem
from src.modules.dashboard.domain.constants import MONEY_DECIMALS, RATIO_DECIMALS
from src.modules.dashboard.domain.metrics import delta_pct, safe_div
from src.modules.dashboard.repository.records import CityRow, RankRow
from src.modules.dashboard.service.geocoding import CityGeocoder, Coords, normalize_city

MAX_CITIES = 500


def _share(value: float, total: float) -> float:
    return round(safe_div(value, total), RATIO_DECIMALS)


def _goal_fields(revenue: float, goal: Optional[float]) -> dict:
    if goal is None or goal <= 0:
        return {"goal": None, "goal_pct": None}
    return {"goal": round(goal, MONEY_DECIMALS), "goal_pct": round(revenue / goal, RATIO_DECIMALS)}


def build_rankings(
    current: Sequence[RankRow],
    last_year: Sequence[RankRow],
    limit: Optional[int] = None,
    key_of: Callable[[str], str] = str,
    goal_of: Optional[Callable[[str], Optional[float]]] = None,
) -> dict:
    """Ranking por faturamento: todos os itens (ou top `limit` + 'demais'), com participação e variação YoY por chave (P-184).
    `key_of` transforma a chave exposta (pseudônimo do vendedor, OBS-2); o pareamento com o ano anterior usa a chave crua.
    `goal_of` (só vendedores) devolve a meta do período pela chave crua; preenche `goal` e `goal_pct` (fração faturado / meta)."""
    total = sum(r.revenue for r in current)
    base = {r.key: r.revenue for r in last_year}
    ordered = sorted(current, key=lambda r: r.revenue, reverse=True)
    selected = ordered if limit is None else ordered[:limit]
    rest = [] if limit is None else ordered[limit:]
    items = [
        {
            "rank": index, "key": key_of(r.key), "name": r.name, "revenue": round(r.revenue, MONEY_DECIMALS),
            "share": _share(r.revenue, total), "orders": r.orders, "last_year_delta_pct": delta_pct(r.revenue, base.get(r.key)),
            **_goal_fields(r.revenue, goal_of(r.key) if goal_of else None),
        }
        for index, r in enumerate(selected, start=1)
    ]
    others_revenue = sum(r.revenue for r in rest)
    return {
        "items": items,
        "others": {"revenue": round(others_revenue, MONEY_DECIMALS), "share": _share(others_revenue, total), "count": len(rest)},
        "total": round(total, MONEY_DECIMALS),
    }


@dataclass
class _CityAgg:
    display: str
    uf: str
    revenue: float
    orders: int
    top_revenue: float


def _aggregate_cities(rows: Sequence[CityRow]) -> Dict[Tuple[str, str], _CityAgg]:
    merged: Dict[Tuple[str, str], _CityAgg] = {}
    for r in rows:
        key = (normalize_city(r.city), r.uf.upper())
        agg = merged.get(key)
        if agg is None:
            merged[key] = _CityAgg(r.city, r.uf.upper(), r.revenue, r.orders, r.revenue)
            continue
        agg.revenue += r.revenue
        agg.orders += r.orders
        if r.revenue > agg.top_revenue:
            agg.display, agg.top_revenue = r.city, r.revenue
    return merged


def build_cities(rows: Sequence[CityRow], geocoder: CityGeocoder, uf: Optional[str]) -> dict:
    """Cidades (Cidade+UF normalizados) geocodificadas pelo IBGE; sem coordenadas contam em `withoutCoords`."""
    merged = sorted(_aggregate_cities(rows).values(), key=lambda a: a.revenue, reverse=True)
    total = sum(a.revenue for a in merged)
    located = {id(a): geocoder.locate(a.display, a.uf) for a in merged}
    selected = [a for a in merged if not uf or a.uf == uf.upper()][:MAX_CITIES]
    items = [
        {**_city_item(index, a, _share(a.revenue, total)), **_coord_fields(located[id(a)])}
        for index, a in enumerate(selected, start=1)
    ]
    by_uf: Dict[str, float] = {}
    for a in merged:
        by_uf[a.uf] = by_uf.get(a.uf, 0.0) + a.revenue
    ufs = [{"uf": k, "share": _share(v, total)} for k, v in sorted(by_uf.items(), key=lambda kv: kv[1], reverse=True)]
    return {
        "items": items,
        "ufs": ufs,
        "totals": {"cities": len(merged), "ufs": len(by_uf), "without_coords": sum(1 for a in merged if located[id(a)] is None)},
        "top_city": None if not merged else {"city": merged[0].display, "uf": merged[0].uf, "share": _share(merged[0].revenue, total)},
    }


def _city_item(rank: int, agg: _CityAgg, share: float) -> dict:
    return {
        "rank": rank, "city": agg.display, "uf": agg.uf, "revenue": round(agg.revenue, MONEY_DECIMALS),
        "share": share, "orders": agg.orders,
    }


def _coord_fields(coords: Optional[Coords]) -> dict:
    return {"lat": None if coords is None else coords.lat, "lng": None if coords is None else coords.lng}


def city_coverage(rows: Sequence[CityRow], geocoder: CityGeocoder) -> dict:
    """Cobertura de geocodificação por quantidade de cidades e por faturamento (diagnóstico)."""
    merged = list(_aggregate_cities(rows).values())
    total_revenue = sum(a.revenue for a in merged)
    hit = [a for a in merged if geocoder.locate(a.display, a.uf) is not None]
    return {
        "cities": len(merged), "located": len(hit),
        "cities_pct": _share(len(hit), len(merged)), "revenue_pct": _share(sum(a.revenue for a in hit), total_revenue),
    }


@dataclass(frozen=True)
class AbcQuery:
    """Filtros e paginação da Curva ABC."""

    q: Optional[str]
    cls: Optional[str]
    limit: int
    offset: int


@dataclass(frozen=True)
class AbcSnapshot:
    """Classificação completa (todos os itens) + contagens A/B/C, cacheada por período."""

    items: Sequence[AbcItem]
    counts: Dict[str, int]


def build_abc_page(snapshot: AbcSnapshot, query: AbcQuery, code_of: Callable[[str], str]) -> Tuple[dict, int]:
    """Página da Curva ABC (busca por nome/fornecedor e classe); devolve `(data, totalFiltrado)`. `code_of` pseudonimiza quando preciso."""
    needle = normalize_city(query.q) if query.q else ""
    filtered = [
        i for i in snapshot.items
        if (not query.cls or i.cls == query.cls)
        and (not needle or needle in normalize_city(i.name) or (i.supplier is not None and needle in normalize_city(i.supplier)))
    ]
    page = filtered[query.offset: query.offset + query.limit]
    payload = []
    for i in page:
        row = asdict(i)
        row["code"] = code_of(i.code)
        payload.append(row)
    return {"items": payload, "counts": snapshot.counts, "total": len(snapshot.items)}, len(filtered)


def to_abc_inputs(rows) -> List[AbcInput]:
    return [AbcInput(code=r.code, name=r.name, revenue=r.revenue, supplier=r.supplier) for r in rows]
