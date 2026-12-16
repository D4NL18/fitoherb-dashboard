"""Integração do serviço com o snapshot: períodos longos (ANO, comparativos) leem da memória e não do SQL; hoje segue direto."""
from datetime import date

from src.modules.dashboard.service.dashboard_service import DashboardService, ReportRequest, ServiceDependencies
from src.modules.dashboard.service.goals_store import GoalsStore
from src.modules.dashboard.service.lists_builder import AbcQuery
from tests.dashboard.conftest import NOW, FakeRepository
from tests.dashboard.test_sales_snapshot import FakeGrainRepository, row

SQL_READERS = ("seller_ranking", "supplier_ranking", "cities", "abc_products", "abc_customers", "distinct_customers", "customers_by_bucket")


class SnapshotRepository(FakeRepository):
    """Repositório falso com SQL de períodos (contado) + grão do snapshot: quem usar o SQL de período aparece em `calls`."""

    def __init__(self) -> None:
        super().__init__()
        rows = [
            row(date(2025, 6, 10), 1, 1, 5, 10, 50_000),
            row(date(2026, 3, 10), 2, 2, 6, 11, 80_000),
            row(date(2026, 12, 2), 3, 3, 5, 12, 30_000),
        ]
        self._grain = FakeGrainRepository(rows)

    def sales_dictionaries(self):
        return self._grain.sales_dictionaries()

    def sales_grain(self, start, end, sink):
        return self._grain.sales_grain(start, end, sink)


def make_service(tmp_path) -> tuple[DashboardService, SnapshotRepository]:
    repo = SnapshotRepository()
    deps = ServiceDependencies(repository=repo, goals_store=GoalsStore(local_path=tmp_path / "g.json"), clock=lambda: NOW)
    return DashboardService(deps), repo


def sql_period_calls(repo: SnapshotRepository) -> dict:
    return {name: repo.calls[name] for name in SQL_READERS if name in repo.calls}


def test_ano_com_comparativos_nao_executa_nenhuma_consulta_sql_de_periodo(tmp_path):
    service, repo = make_service(tmp_path)
    req = ReportRequest("ANO")
    overview = service.get_overview(req).data
    sellers = service.get_rankings(req, "SELLER", 10).data
    suppliers = service.get_rankings(req, "SUPPLIER", 10).data
    cities = service.get_cities(req, None).data
    abc = service.get_abc("products", req, AbcQuery(None, None, 20, 0)).data
    abc_customers = service.get_abc("customers", req, AbcQuery(None, None, 20, 0)).data
    assert sql_period_calls(repo) == {}  # tudo saiu do snapshot
    assert [i["name"] for i in sellers["items"]] == ["ANDERSON MARINHO", "TIAGO"]  # nome curto
    assert sellers["total"] == 1100.0 and sellers["items"][0]["last_year_delta_pct"] is None
    assert [i["name"] for i in suppliers["items"]] == ["LAB X", "LAB Y"]
    assert cities["totals"]["cities"] == 2
    assert abc["total"] == 2 and abc_customers["total"] == 2  # 2026: produtos 11 e 12; clientes 2 e 3
    assert overview["kpis"] is not None


def test_historico_fechado_vem_do_snapshot_e_so_o_dia_de_hoje_vai_ao_sql(tmp_path):
    service, repo = make_service(tmp_path)
    service._data.warm_up()
    service._data._snapshots.wait_for_worker(10)
    service.get_overview(ReportRequest("MES"))
    assert repo.calls["daily_sales"] == 1  # apenas a linha de hoje (60 s); o histórico fechado é do snapshot


def test_today_nao_depende_do_snapshot(tmp_path):
    service, repo = make_service(tmp_path)
    service.get_today()
    assert repo.calls["daily_sales"] >= 1 and "distinct_customers" in repo.calls  # hoje sempre do SQL, sem esperar carga


def test_mes_na_carga_fria_responde_pelo_sql_sem_esperar_o_snapshot(tmp_path):
    service, repo = make_service(tmp_path)
    service.get_rankings(ReportRequest("MES"), "SELLER", 10)
    assert repo.calls["seller_ranking"] >= 1  # intervalo curto e snapshot frio: SQL imediato
    service._data._snapshots.wait_for_worker(10)  # o aquecimento em segundo plano termina sem ninguém esperar
    assert service._data._snapshots.view(date(2025, 1, 1), date(2026, 12, 9)) is not None
