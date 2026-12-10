"""Snapshot diário agregado em memória (ADR-011 D7): agregação exata, recorte de intervalos, cauda de hoje, TTL,
single-flight, aquecimento e fallback. Repositório falso com grão sintético (sem banco)."""
import threading
import time
from datetime import date, datetime, timedelta
from typing import Callable, Dict, List

import pytest

from src.modules.dashboard.domain.constants import business_tz
from src.modules.dashboard.domain.exceptions import QueryTimeoutError
from src.modules.dashboard.repository.records import CustomerInfo, ProductInfo, SalesDictionaries
from src.modules.dashboard.service.sales_snapshot import SnapshotBuilder, SnapshotView
from src.modules.dashboard.service.snapshot_store import (
    FAILURE_COOLDOWN_SECONDS,
    SNAPSHOT_START,
    SNAPSHOT_TTL_SECONDS,
    TAIL_TTL_SECONDS,
    SnapshotStore,
    iter_slices,
    load_snapshot,
)

D = lambda y, m, d: date(y, m, d)  # noqa: E731
NOW = datetime(2026, 12, 10, 16, 0, tzinfo=business_tz())

NAMES = SalesDictionaries(
    customers={
        1: CustomerInfo("CLIENTE 1", "SALVADOR", "BA"),
        2: CustomerInfo("CLIENTE 2", "Feira de Santana", "BA"),
        3: CustomerInfo("CLIENTE 3", "SALVADOR", "BA"),
    },
    products={10: ProductInfo("PRODUTO 10", "LAB X"), 11: ProductInfo("PRODUTO 11", "LAB X"), 12: ProductInfo("PRODUTO 12", "LAB Y")},
    sellers={5: "TIAGO", 6: "ANDERSON MARINHO"},
)


def row(day: date, note: int, customer: int, seller: int, product: int, cents: int, positive: int = 1) -> tuple:
    return (day.toordinal(), note, customer, seller, product, cents, positive)


# nota 100 (01/12): cliente 1, vendedor 5, produtos 10 e 12; nota 101 (01/12): cliente 2, vendedor 6, produto 11
# nota 200 (02/12): cliente 1 devolve tudo (negativo); nota 201 (02/12): cliente 3, vendedor 5, produto 10
ROWS = [
    row(D(2026, 12, 1), 100, 1, 5, 10, 10_000),
    row(D(2026, 12, 1), 100, 1, 5, 12, 5_000),
    row(D(2026, 12, 1), 101, 2, 6, 11, 20_000),
    row(D(2026, 12, 2), 200, 1, 5, 10, -15_000, positive=0),
    row(D(2026, 12, 2), 201, 3, 5, 10, 7_000),
    row(D(2026, 12, 2), 201, 3, 5, 11, 3_000),
]


class FakeGrainRepository:
    """Só o que o snapshot usa: dicionários + grão filtrado por intervalo; conta chamadas e simula latência/falha."""

    def __init__(self, rows: List[tuple] | None = None, delay: float = 0.0) -> None:
        self.rows = list(ROWS if rows is None else rows)
        self.delay = delay
        self.calls: Dict[str, int] = {"sales_grain": 0, "sales_dictionaries": 0}
        self.fail_with: Exception | None = None
        self.intervals: List[tuple] = []
        self._lock = threading.Lock()

    def sales_dictionaries(self) -> SalesDictionaries:
        with self._lock:
            self.calls["sales_dictionaries"] += 1
        self._maybe_fail()
        return NAMES

    def sales_grain(self, start: date, end: date, sink: Callable[[List[tuple]], None]) -> int:
        with self._lock:
            self.calls["sales_grain"] += 1
            self.intervals.append((start, end))
        self._maybe_fail()
        time.sleep(self.delay)
        selected = [r for r in self.rows if start.toordinal() <= r[0] <= end.toordinal()]
        sink(selected)
        return len(selected)

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with


def build_view(rows: List[tuple] | None = None, first: date = D(2026, 12, 1), last: date = D(2026, 12, 9)) -> SnapshotView:
    return SnapshotView(load_snapshot(FakeGrainRepository(rows), first, last))


# ---------------------------------------------------------------------------------------------- agregação


def test_faturamento_diario_notas_e_skus_distintos_so_com_linhas_positivas():
    view = build_view()
    day1, day2 = view.daily_sales(D(2026, 12, 1), D(2026, 12, 2))
    assert (day1.revenue, day1.invoices, day1.sku_lines) == (350.0, 2, 3)  # nota 100: 2 SKUs; nota 101: 1 SKU
    assert day2.revenue == pytest.approx(-150.0 + 70.0 + 30.0)  # devolução do cliente 1 + nota 201
    assert (day2.invoices, day2.sku_lines) == (1, 2)  # a devolução (sem linha > 0) não conta como nota


def test_clientes_distintos_somam_o_liquido_por_cliente_no_intervalo_e_nao_unem_dias():
    view = build_view()
    assert view.distinct_customers(D(2026, 12, 1), D(2026, 12, 1)) == 2
    # cliente 1: +150 no dia 1 e -150 no dia 2 => líquido 0 no intervalo, fora do conjunto (HAVING SUM > 0)
    assert view.distinct_customers(D(2026, 12, 1), D(2026, 12, 2)) == 2  # clientes 2 e 3
    assert view.distinct_customers(D(2026, 12, 2), D(2026, 12, 2)) == 1  # só o cliente 3 (cliente 1 negativo)


def test_uniao_de_clientes_entre_intervalos_adjacentes_conta_cada_cliente_uma_vez():
    view = build_view()
    first = {r.code for r in view.abc_customers(D(2026, 12, 1), D(2026, 12, 1))}
    second = {r.code for r in view.abc_customers(D(2026, 12, 2), D(2026, 12, 2))}
    assert first == {"1", "2"} and second == {"3"}
    assert view.distinct_customers(D(2026, 12, 1), D(2026, 12, 2)) <= len(first | second)


def test_centavos_inteiros_evitam_erro_de_ponto_flutuante_no_filtro_soma_positiva():
    rows = [row(D(2026, 12, 1), 1, 1, 5, 10, 10_010), row(D(2026, 12, 2), 2, 1, 5, 10, -10_010, positive=0)]
    view = build_view(rows)
    assert view.distinct_customers(D(2026, 12, 1), D(2026, 12, 2)) == 0  # 100,10 - 100,10 = 0 exato
    assert view.seller_ranking(D(2026, 12, 1), D(2026, 12, 2)) == []


def test_ranking_de_vendedores_usa_nome_curto_e_conta_notas_distintas():
    view = build_view()
    ranking = view.seller_ranking(D(2026, 12, 1), D(2026, 12, 2))
    by_name = {r.name: r for r in ranking}
    assert set(by_name) == {"TIAGO", "ANDERSON MARINHO"}
    assert by_name["TIAGO"].revenue == pytest.approx(150.0 - 150.0 + 100.0)  # 10k+5k-15k+7k+3k centavos = 100,00
    assert by_name["TIAGO"].orders == 2  # notas 100 e 201 (a 200 não tem linha positiva)
    assert by_name["ANDERSON MARINHO"].orders == 1
    assert [r.name for r in ranking] == ["ANDERSON MARINHO", "TIAGO"]  # maior faturamento primeiro


def test_ranking_de_fornecedores_conta_cada_nota_uma_vez_por_fornecedor():
    view = build_view()
    by_name = {r.name: r for r in view.supplier_ranking(D(2026, 12, 1), D(2026, 12, 2))}
    assert by_name["LAB X"].orders == 3  # notas 100, 101 e 201 (a nota 100 tem 1 produto LAB X e 1 LAB Y)
    assert by_name["LAB Y"].orders == 1 and by_name["LAB Y"].revenue == 50.0


def test_cidades_agrupam_cidade_e_uf_e_somam_notas():
    view = build_view()
    cities = {(c.city, c.uf): c for c in view.cities(D(2026, 12, 1), D(2026, 12, 2))}
    assert set(cities) == {("SALVADOR", "BA"), ("Feira de Santana", "BA")}
    assert cities[("SALVADOR", "BA")].orders == 2  # notas 100 e 201
    assert cities[("SALVADOR", "BA")].revenue == pytest.approx(100.0)


def test_abc_de_produtos_traz_nome_e_exclui_faturamento_nao_positivo():
    rows = ROWS + [row(D(2026, 12, 3), 300, 2, 6, 12, -9_000, positive=0)]
    products = build_view(rows).abc_products(D(2026, 12, 1), D(2026, 12, 3))
    assert {p.name for p in products} == {"PRODUTO 10", "PRODUTO 11"}  # produto 12: 50 - 90 < 0
    assert products[0].revenue >= products[-1].revenue


def test_clientes_por_dia_e_por_mes_somam_por_cliente_dentro_do_balde():
    rows = ROWS + [row(D(2027, 1, 5), 400, 2, 6, 11, 1_000)]
    view = build_view(rows, last=D(2027, 1, 31))
    daily = {b.bucket: b.value for b in view.customers_by_bucket(D(2026, 12, 1), D(2027, 1, 31), monthly=False)}
    assert daily == {D(2026, 12, 1): 2, D(2026, 12, 2): 1, D(2027, 1, 5): 1}
    monthly = {b.bucket: b.value for b in view.customers_by_bucket(D(2026, 12, 1), D(2027, 1, 31), monthly=True)}
    assert monthly == {D(2026, 12, 1): 2, D(2027, 1, 1): 1}  # dezembro: cliente 1 líquido 0 fora; 2 e 3 dentro


def test_recorte_de_intervalo_so_enxerga_os_dias_pedidos():
    view = build_view()
    assert [s.day for s in view.daily_sales(D(2026, 12, 2), D(2026, 12, 20))] == [D(2026, 12, 2)]
    assert view.supplier_ranking(D(2026, 11, 1), D(2026, 11, 30)) == []
    assert view.distinct_customers(D(2026, 12, 3), D(2026, 12, 9)) == 0


def test_codigo_desconhecido_cai_em_nao_informado_sem_quebrar():
    view = build_view([row(D(2026, 12, 1), 1, 99, 77, 88, 5_000)])
    assert view.seller_ranking(D(2026, 12, 1), D(2026, 12, 1))[0].name == "NAO INFORMADO"
    assert view.abc_products(D(2026, 12, 1), D(2026, 12, 1))[0].name == "NAO INFORMADO"
    assert view.cities(D(2026, 12, 1), D(2026, 12, 1))[0].city == "NAO INFORMADO"


def test_fatias_trimestrais_cobrem_o_intervalo_sem_buracos_nem_sobreposicao():
    slices = list(iter_slices(D(2025, 1, 1), D(2026, 12, 9)))
    assert slices[0] == (D(2025, 1, 1), D(2025, 3, 31)) and slices[-1] == (D(2026, 10, 1), D(2026, 12, 9))
    assert len(slices) == 8
    for (_, end), (start, _) in zip(slices, slices[1:]):
        assert start == end + timedelta(days=1)
    assert list(iter_slices(D(2026, 12, 5), D(2026, 12, 5))) == [(D(2026, 12, 5), D(2026, 12, 5))]


def test_builder_aceita_lotes_em_partes_e_fatias_em_ordem():
    builder = SnapshotBuilder(NAMES)
    builder.add_rows(ROWS[:2])
    builder.add_rows(ROWS[2:3])
    builder.close_slice()
    builder.add_rows(ROWS[3:])
    snapshot = builder.build(D(2026, 12, 1), D(2026, 12, 9))
    assert SnapshotView(snapshot).distinct_customers(D(2026, 12, 1), D(2026, 12, 9)) == 2


# ---------------------------------------------------------------------------------------------- ciclo de vida


class Clock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now
        self.mono = 1_000.0

    def __call__(self) -> datetime:
        return self.now

    def monotonic(self) -> float:
        return self.mono


def make_store(repo: FakeGrainRepository, clock: Clock | None = None) -> tuple[SnapshotStore, Clock]:
    clock = clock or Clock()
    return SnapshotStore(repo, clock, clock.monotonic), clock


def test_carga_fria_de_intervalo_longo_espera_o_snapshot_e_carrega_uma_unica_vez():
    repo = FakeGrainRepository()
    store, _ = make_store(repo)
    view = store.view(D(2025, 1, 1), D(2026, 12, 9))
    assert view is not None
    assert repo.calls["sales_dictionaries"] == 1
    assert repo.intervals[0][0] == SNAPSHOT_START and repo.intervals[-1][1] == D(2026, 12, 9)  # até ontem
    assert store.view(D(2026, 1, 1), D(2026, 12, 9)) is not None
    assert repo.calls["sales_dictionaries"] == 1  # hit de cache


def test_single_flight_requisicoes_concorrentes_na_carga_fria_compartilham_uma_carga():
    repo = FakeGrainRepository(delay=0.05)
    store, _ = make_store(repo)
    results: List[object] = []
    barrier = threading.Barrier(6)

    def worker() -> None:
        barrier.wait()
        results.append(store.view(D(2025, 1, 1), D(2026, 12, 9)))

    threads = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(results) == 6 and all(r is not None for r in results)
    assert repo.calls["sales_dictionaries"] == 1


def test_intervalo_curto_na_carga_fria_vai_ao_sql_e_dispara_aquecimento_em_segundo_plano():
    repo = FakeGrainRepository(delay=0.05)
    store, _ = make_store(repo)
    assert store.view(D(2026, 12, 1), D(2026, 12, 9)) is None  # fallback: o SQL atual responde em < 1 s
    store.warm_up()  # idempotente
    store.wait_for_worker(5)
    assert repo.calls["sales_dictionaries"] == 1
    assert store.view(D(2026, 12, 1), D(2026, 12, 9)) is not None


def test_aquecimento_nao_bloqueia_quem_chama():
    repo = FakeGrainRepository(delay=0.3)
    store, _ = make_store(repo)
    started = time.monotonic()
    store.warm_up()
    assert time.monotonic() - started < 0.2
    store.wait_for_worker(10)


def test_hoje_vem_da_cauda_separada_e_recarrega_a_cada_60_segundos_sem_recarregar_o_fechado():
    today_row = row(D(2026, 12, 10), 900, 2, 6, 11, 4_000)
    repo = FakeGrainRepository(ROWS + [today_row])
    store, clock = make_store(repo)
    span = (D(2025, 1, 1), D(2026, 12, 10))
    view = store.view(*span)
    assert view is not None
    assert [s.day for s in view.daily_sales(*span)][-1] == D(2026, 12, 10)
    assert view.daily_sales(D(2026, 12, 10), D(2026, 12, 10))[0].revenue == 40.0
    closed_loads = repo.calls["sales_grain"]
    assert (D(2026, 12, 10), D(2026, 12, 10)) in repo.intervals and all(end <= D(2026, 12, 9) for _, end in repo.intervals[:-1])
    store.view(*span)  # dentro dos 60 s: nenhuma consulta nova
    assert repo.calls["sales_grain"] == closed_loads
    repo.rows.append(row(D(2026, 12, 10), 901, 2, 6, 11, 1_000))
    clock.mono += TAIL_TTL_SECONDS + 1
    refreshed = store.view(*span)
    assert refreshed.daily_sales(D(2026, 12, 10), D(2026, 12, 10))[0].revenue == 50.0  # hoje fresco
    assert repo.calls["sales_grain"] == closed_loads + 1  # só a cauda; o fechado continua em cache
    assert repo.calls["sales_dictionaries"] == 3  # fechado + 2 caudas


def test_intervalo_fechado_nao_consulta_a_cauda_de_hoje():
    repo = FakeGrainRepository()
    store, _ = make_store(repo)
    store.view(D(2026, 12, 1), D(2026, 12, 9))
    assert repo.calls["sales_dictionaries"] == 1 and all(end <= D(2026, 12, 9) for _, end in repo.intervals)


def test_virada_do_dia_cobre_ontem_pela_cauda_sem_recarregar_o_fechado():
    repo = FakeGrainRepository(ROWS + [row(D(2026, 12, 10), 900, 2, 6, 11, 4_000)])
    store, clock = make_store(repo)
    store.view(D(2025, 1, 1), D(2026, 12, 9))
    clock.now = NOW + timedelta(days=1)  # 11/12: 10/12 virou "ontem"
    view = store.view(D(2026, 12, 1), D(2026, 12, 10))
    assert view is not None
    assert view.daily_sales(D(2026, 12, 10), D(2026, 12, 10))[0].revenue == 40.0
    assert (D(2026, 12, 10), D(2026, 12, 11)) in repo.intervals


def test_expiracao_de_6h_recarrega_em_segundo_plano_e_serve_o_antigo_enquanto_isso():
    repo = FakeGrainRepository()
    store, clock = make_store(repo)
    store.view(D(2025, 1, 1), D(2026, 12, 9))
    before = repo.calls["sales_dictionaries"]
    clock.mono += SNAPSHOT_TTL_SECONDS + 1
    repo.rows.append(row(D(2026, 12, 3), 500, 2, 6, 11, 99_900))
    stale = store.view(D(2025, 1, 1), D(2026, 12, 9))
    assert stale is not None  # serve o snapshot antigo sem bloquear
    store.wait_for_worker(10)
    assert repo.calls["sales_dictionaries"] == before + 1
    fresh = store.view(D(2025, 1, 1), D(2026, 12, 9))
    assert fresh.daily_sales(D(2026, 12, 3), D(2026, 12, 3))[0].revenue == 999.0
    clock.mono += 10
    store.view(D(2025, 1, 1), D(2026, 12, 9))
    store.wait_for_worker(1)
    assert repo.calls["sales_dictionaries"] == before + 1  # recarga nova só após novo TTL


def test_falha_na_carga_nao_e_cacheada_e_respeita_janela_de_espera():
    repo = FakeGrainRepository()
    repo.fail_with = QueryTimeoutError()
    store, clock = make_store(repo)
    assert store.view(D(2025, 1, 1), D(2026, 12, 9)) is None  # cai no SQL
    assert store.view(D(2025, 1, 1), D(2026, 12, 9)) is None
    assert repo.calls["sales_dictionaries"] == 1  # janela de espera: não martela o banco
    repo.fail_with = None
    clock.mono += FAILURE_COOLDOWN_SECONDS + 1
    assert store.view(D(2025, 1, 1), D(2026, 12, 9)) is not None


def test_falha_na_cauda_devolve_none_para_usar_o_sql():
    repo = FakeGrainRepository()
    store, clock = make_store(repo)
    assert store.view(D(2025, 1, 1), D(2026, 12, 9)) is not None
    repo.fail_with = QueryTimeoutError()
    assert store.view(D(2026, 12, 1), D(2026, 12, 10)) is None


def test_intervalo_antes_do_inicio_do_snapshot_usa_o_sql():
    store, _ = make_store(FakeGrainRepository())
    assert store.view(D(2024, 12, 1), D(2026, 12, 9)) is None


def test_clear_descarta_snapshot_e_caudas():
    repo = FakeGrainRepository()
    store, _ = make_store(repo)
    store.view(D(2025, 1, 1), D(2026, 12, 9))
    store.clear()
    store.view(D(2025, 1, 1), D(2026, 12, 9))
    assert repo.calls["sales_dictionaries"] == 2
