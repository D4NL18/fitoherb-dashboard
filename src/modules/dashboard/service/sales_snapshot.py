"""Snapshot diário agregado em memória de `Externo01.Vendas` (ADR-011 D7, rodada de performance).

Uma única varredura da view (no grão dia x nota x cliente x vendedor x produto) alimenta TODAS as agregações por
período: faturamento diário, clientes distintos (soma por cliente no intervalo, `HAVING SUM > 0`), rankings de
vendedor/fornecedor, cidades e Curva ABC. Cada dimensão fica em colunas compactas (`array`) ordenadas por dia, e o
recorte de qualquer intervalo é uma busca binária + soma em memória (sem ir ao banco).

Valores em CENTAVOS inteiros: as somas ficam exatas e o filtro `soma > 0` não sofre erro de ponto flutuante.
`SnapshotView` expõe a MESMA API de leitura do repositório (daily_sales, distinct_customers, ...), de modo que os
builders não sabem se leem do snapshot ou do SQL. Sem I/O: o carregamento mora em `snapshot_store`."""
from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Hashable, Iterable, Iterator, List, Optional, Tuple

from src.modules.dashboard.repository.dashboard_repository import CENTS_PER_UNIT, UNKNOWN_LABEL
from src.modules.dashboard.repository.records import (
    AbcRow,
    BucketCount,
    CityRow,
    DailySales,
    GrainRow,
    RankRow,
    SalesDictionaries,
)

Aggregate = Dict[Hashable, Tuple[int, int]]  # chave natural -> (centavos, notas)
KEY_SPACE = 1 << 40  # chave composta (dia ordinal * KEY_SPACE + código): inteiro em vez de tupla (menos memória e CPU)


def _money(cents: int) -> float:
    return cents / CENTS_PER_UNIT


class DimTable:
    """Uma dimensão em colunas (dia, chave, centavos, notas) ordenadas por dia. Chaves de texto são internadas."""

    def __init__(self) -> None:
        self.days = array("i")
        self.keys = array("q")
        self.cents = array("q")
        self.orders = array("i")
        self._labels: List[Hashable] = []
        self._index: Dict[Hashable, int] = {}

    def intern(self, label: Hashable) -> int:
        """Código inteiro estável para uma chave de texto (fornecedor, cidade+UF)."""
        found = self._index.get(label)
        if found is not None:
            return found
        self._index[label] = len(self._labels)
        self._labels.append(label)
        return self._index[label]

    def append_block(self, cents: Dict[int, int], orders: Dict[int, int]) -> None:
        """Acrescenta as entradas de um bloco de dias (chaves compostas; blocos chegam em ordem cronológica)."""
        for composite in sorted(cents):
            day, key = divmod(composite, KEY_SPACE)
            self.days.append(day)
            self.keys.append(key)
            self.cents.append(cents[composite])
            self.orders.append(orders.get(composite, 0))

    def rows(self, first_day: int, last_day: int) -> Iterator[Tuple[int, Hashable, int, int]]:
        """Linhas (dia ordinal, chave natural, centavos, notas) com `first_day <= dia <= last_day`."""
        low, high = bisect_left(self.days, first_day), bisect_right(self.days, last_day)
        labels = self._labels if self._index else None
        for i in range(low, high):
            key = self.keys[i]
            yield self.days[i], (key if labels is None else labels[key]), self.cents[i], self.orders[i]

    def aggregate(self, first_day: int, last_day: int) -> Aggregate:
        """Soma por chave natural no intervalo (dias ordinais, inclusivos)."""
        totals: Dict[Hashable, List[int]] = {}
        for _, key, cents, orders in self.rows(first_day, last_day):
            acc = totals.get(key)
            if acc is None:
                totals[key] = [cents, orders]
                continue
            acc[0] += cents
            acc[1] += orders
        return {key: (acc[0], acc[1]) for key, acc in totals.items()}

    def __len__(self) -> int:
        return len(self.days)


@dataclass
class SalesSnapshot:
    """Dias [first_day, last_day] agregados por dimensão; `names` traduz códigos em nomes."""

    first_day: date
    last_day: date
    daily: Dict[date, DailySales]
    names: SalesDictionaries
    customers: DimTable = field(default_factory=DimTable)
    sellers: DimTable = field(default_factory=DimTable)
    suppliers: DimTable = field(default_factory=DimTable)
    cities: DimTable = field(default_factory=DimTable)
    products: DimTable = field(default_factory=DimTable)

    def row_count(self) -> int:
        return sum(len(t) for t in (self.customers, self.sellers, self.suppliers, self.cities, self.products))


class _SliceAccumulator:
    """Acumuladores de uma fatia de dias (descartados ao fechar a fatia: o pico de memória é uma fatia)."""

    def __init__(self) -> None:
        self.day_cents: Dict[int, int] = defaultdict(int)
        self.customers: Dict[int, int] = defaultdict(int)
        self.products: Dict[int, int] = defaultdict(int)
        self.sellers: Dict[int, int] = defaultdict(int)
        self.suppliers: Dict[int, int] = defaultdict(int)
        self.cities: Dict[int, int] = defaultdict(int)
        self.seller_orders: Dict[int, int] = defaultdict(int)
        self.supplier_orders: Dict[int, int] = defaultdict(int)
        self.city_orders: Dict[int, int] = defaultdict(int)
        self.positive_notes: Dict[int, int] = {}  # nota -> dia ordinal (nota só atravessa UM dia)
        self.sku_pairs: set = set()  # (nota, produto) com linha > 0
        self.supplier_pairs: set = set()  # (nota, fornecedor) com linha > 0


class SnapshotBuilder:
    """Consome linhas do grão (em qualquer ordem dentro da fatia) e monta o `SalesSnapshot`.
    Pressupostos verificados no banco real: nota -> um vendedor e um cliente; produto -> um fornecedor; cliente -> uma
    cidade. Notas distintas por dimensão contam a primeira linha positiva da nota (vendedor/cidade) ou do par (fornecedor)."""

    def __init__(self, names: SalesDictionaries) -> None:
        self._names = names
        self._daily: Dict[date, DailySales] = {}
        self._tables = SalesSnapshot(date.min, date.min, self._daily, names)
        self._acc = _SliceAccumulator()
        self._city_of: Dict[int, int] = {}
        self._supplier_of: Dict[int, int] = {}

    def _city_key(self, customer: int) -> int:
        info = self._names.customers.get(customer)
        label = (info.city or UNKNOWN_LABEL, info.uf) if info else (UNKNOWN_LABEL, "")
        self._city_of[customer] = self._tables.cities.intern(label)
        return self._city_of[customer]

    def _supplier_key(self, product: int) -> int:
        info = self._names.products.get(product)
        self._supplier_of[product] = self._tables.suppliers.intern(info.supplier if info and info.supplier else UNKNOWN_LABEL)
        return self._supplier_of[product]

    def add_rows(self, rows: Iterable[GrainRow]) -> None:
        """Acumula um lote do grão: faturamento por dia e por dimensão + contagens de notas/SKUs distintos."""
        acc, city_of, supplier_of = self._acc, self._city_of, self._supplier_of
        for ordinal, note, customer, seller, product, cents, has_positive in rows:
            customer, seller, product = customer or 0, seller or 0, product or 0
            city = city_of[customer] if customer in city_of else self._city_key(customer)
            supplier = supplier_of[product] if product in supplier_of else self._supplier_key(product)
            base = ordinal * KEY_SPACE
            acc.day_cents[ordinal] += cents
            acc.customers[base + customer] += cents
            acc.products[base + product] += cents
            acc.sellers[base + seller] += cents
            acc.suppliers[base + supplier] += cents
            acc.cities[base + city] += cents
            if has_positive:
                self._count_positive(note, product, (base + seller, base + supplier, base + city))

    def _count_positive(self, note: int, product: int, keys: Tuple[int, int, int]) -> None:
        """Contagem de notas/SKUs distintos (SQL: COUNT DISTINCT ... WHERE Valor Venda > 0)."""
        acc = self._acc
        seller_key, supplier_key, city_key = keys
        if note not in acc.positive_notes:
            acc.positive_notes[note] = seller_key // KEY_SPACE
            acc.seller_orders[seller_key] += 1
            acc.city_orders[city_key] += 1
        acc.sku_pairs.add((note, product))
        pair = (note, supplier_key)
        if pair not in acc.supplier_pairs:
            acc.supplier_pairs.add(pair)
            acc.supplier_orders[supplier_key] += 1

    def close_slice(self) -> None:
        """Fecha a fatia de dias: grava os blocos nas tabelas e consolida o faturamento diário."""
        acc, tables = self._acc, self._tables
        invoices: Dict[int, int] = defaultdict(int)
        for ordinal in acc.positive_notes.values():
            invoices[ordinal] += 1
        skus: Dict[int, int] = defaultdict(int)
        for note, _ in acc.sku_pairs:
            skus[acc.positive_notes[note]] += 1
        for ordinal, cents in acc.day_cents.items():
            day = date.fromordinal(ordinal)
            self._daily[day] = DailySales(day, _money(cents), invoices[ordinal], skus[ordinal])
        tables.customers.append_block(acc.customers, {})
        tables.products.append_block(acc.products, {})
        tables.sellers.append_block(acc.sellers, acc.seller_orders)
        tables.suppliers.append_block(acc.suppliers, acc.supplier_orders)
        tables.cities.append_block(acc.cities, acc.city_orders)
        self._acc = _SliceAccumulator()

    def build(self, first_day: date, last_day: date) -> SalesSnapshot:
        self.close_slice()
        self._tables.first_day, self._tables.last_day = first_day, last_day
        return self._tables


# ---------------------------------------------------------------------------------------------- leitura


def _merge(first: Aggregate, second: Aggregate) -> Aggregate:
    if not second:
        return first
    merged = dict(first)
    for key, (cents, orders) in second.items():
        base = merged.get(key, (0, 0))
        merged[key] = (base[0] + cents, base[1] + orders)
    return merged


class SnapshotView:
    """Leitura por intervalo sobre o snapshot fechado (até ontem) + a "cauda" (hoje, 60 s), com a API do repositório."""

    def __init__(self, closed: SalesSnapshot, tail: Optional[SalesSnapshot] = None) -> None:
        self._parts: Tuple[SalesSnapshot, ...] = (closed,) if tail is None else (closed, tail)

    # ----- infraestrutura
    def _aggregate(self, table: str, start: date, end: date) -> Aggregate:
        total: Aggregate = {}
        for part in self._parts:
            total = _merge(total, getattr(part, table).aggregate(start.toordinal(), end.toordinal()))
        return total

    def _positive(self, table: str, start: date, end: date) -> List[Tuple[Hashable, int, int]]:
        """(chave, centavos, notas) das chaves com faturamento líquido > 0 no intervalo, maior faturamento primeiro."""
        rows = [(key, cents, orders) for key, (cents, orders) in self._aggregate(table, start, end).items() if cents > 0]
        rows.sort(key=lambda row: row[1], reverse=True)
        return rows

    def _lookup(self, attribute: str, code: int):
        for part in reversed(self._parts):  # a cauda (mais recente) prevalece
            found = getattr(part.names, attribute).get(code)
            if found is not None:
                return found
        return None

    # ----- faturamento diário
    def daily_sales(self, start: date, end: date) -> List[DailySales]:
        merged: Dict[date, DailySales] = {}
        for part in self._parts:
            merged.update({d: s for d, s in part.daily.items() if start <= d <= end})
        return [merged[d] for d in sorted(merged)]

    # ----- clientes
    def distinct_customers(self, start: date, end: date) -> int:
        """Clientes com faturamento líquido > 0 no intervalo: soma por cliente entre os dias, não união de dias."""
        return len(self._positive("customers", start, end))

    def customers_by_bucket(self, start: date, end: date, monthly: bool) -> List[BucketCount]:
        sums: Dict[Tuple[date, Hashable], int] = {}
        for part in self._parts:
            for ordinal, key, cents, _ in part.customers.rows(start.toordinal(), end.toordinal()):
                day = date.fromordinal(ordinal)
                bucket = day.replace(day=1) if monthly else day
                sums[(bucket, key)] = sums.get((bucket, key), 0) + cents
        counts: Dict[date, int] = {}
        for (bucket, _), cents in sums.items():
            if cents > 0:
                counts[bucket] = counts.get(bucket, 0) + 1
        return [BucketCount(bucket, counts[bucket]) for bucket in sorted(counts)]

    # ----- rankings, cidades e ABC
    def seller_ranking(self, start: date, end: date) -> List[RankRow]:
        rows = []
        for code, cents, orders in self._positive("sellers", start, end):
            rows.append(RankRow(str(code), self._lookup("sellers", int(code)) or UNKNOWN_LABEL, _money(cents), orders))
        return rows

    def supplier_ranking(self, start: date, end: date) -> List[RankRow]:
        return [RankRow(str(name), str(name), _money(cents), orders) for name, cents, orders in self._positive("suppliers", start, end)]

    def cities(self, start: date, end: date) -> List[CityRow]:
        return [CityRow(city, uf, _money(cents), orders) for (city, uf), cents, orders in self._positive("cities", start, end)]

    def abc_products(self, start: date, end: date) -> List[AbcRow]:
        rows = []
        for code, cents, _ in self._positive("products", start, end):
            info = self._lookup("products", int(code))
            rows.append(AbcRow(str(code), info.name if info else UNKNOWN_LABEL, _money(cents), info.supplier if info else UNKNOWN_LABEL))
        return rows

    def abc_customers(self, start: date, end: date) -> List[AbcRow]:
        rows = []
        for code, cents, _ in self._positive("customers", start, end):
            info = self._lookup("customers", int(code))
            rows.append(AbcRow(str(code), info.name if info else UNKNOWN_LABEL, _money(cents)))
        return rows


__all__ = ["DimTable", "SalesSnapshot", "SnapshotBuilder", "SnapshotView"]
