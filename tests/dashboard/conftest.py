"""Fixtures do Dashboard: repositório falso determinístico, relógio fixo (10/12/2026 16:00 America/Bahia) e TestClient."""
from datetime import date, datetime, timedelta
from typing import Dict, List

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.modules.dashboard.api.router import dashboard_router, get_dashboard_service
from src.modules.dashboard.domain.constants import business_tz
from src.modules.dashboard.repository.records import (
    AbcRow,
    BucketCount,
    CityRow,
    CompositionRow,
    DailyCost,
    DailySales,
    ErpGoal,
    HourRow,
    MovementTotals,
    RankRow,
    SellerDiscountRow,
    StatusRow,
)
from src.modules.dashboard.service.dashboard_service import DashboardService, ServiceDependencies
from src.modules.dashboard.service.goals_store import GoalsStore

NOW = datetime(2026, 12, 10, 16, 0, tzinfo=business_tz())
DAILY_REVENUE = 10_000.0
DAILY_INVOICES = 10
DAILY_SKU_LINES = 50
DAILY_CMV = 6_000.0


def _weekdays(start: date, end: date) -> List[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1) if (start + timedelta(days=i)).weekday() < 5]


class FakeRepository:
    """Devolve agregados determinísticos e conta as chamadas (garante ausência de N+1)."""

    def __init__(self) -> None:
        self.calls: Dict[str, int] = {}
        self.fail_with: Exception | None = None

    def _hit(self, name: str) -> None:
        self.calls[name] = self.calls.get(name, 0) + 1
        if self.fail_with is not None:
            raise self.fail_with

    def daily_sales(self, start, end):
        self._hit("daily_sales")
        return [DailySales(d, DAILY_REVENUE, DAILY_INVOICES, DAILY_SKU_LINES) for d in _weekdays(start, end)]

    def daily_cost(self, start, end):
        self._hit("daily_cost")
        return [DailyCost(d, DAILY_CMV) for d in _weekdays(start, end)]

    def distinct_customers(self, start, end):
        self._hit("distinct_customers")
        return 40

    def customers_by_bucket(self, start, end, monthly):
        self._hit("customers_by_bucket")
        days = _weekdays(start, end)
        if monthly:
            return [BucketCount(date(d.year, d.month, 1), 40) for d in {date(x.year, x.month, 1) for x in days}]
        return [BucketCount(d, 8) for d in days]

    def seller_ranking(self, start, end):
        self._hit("seller_ranking")
        return [RankRow("1", "VENDEDOR 1", 60_000.0, 30), RankRow("2", "VENDEDOR 2", 30_000.0, 20), RankRow("3", "VENDEDOR 3", 10_000.0, 5)]

    def supplier_ranking(self, start, end):
        self._hit("supplier_ranking")
        return [RankRow("LAB X", "LAB X", 70_000.0, 40), RankRow("LAB Y", "LAB Y", 30_000.0, 15)]

    def cities(self, start, end):
        self._hit("cities")
        return [
            CityRow("SALVADOR", "BA", 50_000.0, 30),
            CityRow("Feira de Santana", "BA", 30_000.0, 12),
            CityRow("CIDADE FANTASMA", "BA", 20_000.0, 5),
        ]

    def abc_products(self, start, end):
        self._hit("abc_products")
        return [AbcRow(str(i), f"Produto {i}", 1000.0 - i * 10, supplier=f"Fornecedor {(i % 3) + 1}") for i in range(1, 61)]

    def abc_customers(self, start, end):
        self._hit("abc_customers")
        return [AbcRow(str(900_000 + i), f"Cliente {i} LTDA", 500.0 - i) for i in range(1, 31)]

    def erp_goals(self, first_month, last_month):
        self._hit("erp_goals")
        return [ErpGoal(date(2026, 12, 1), 3_300_000.0)]

    def orders_by_status(self, day):
        self._hit("orders_by_status")
        return [StatusRow("1", 4, 20_000.0), StatusRow("2", 10, 50_000.0), StatusRow("5", 129, 190_000.0), StatusRow("C", 2, 999.0)]

    def orders_by_hour(self, day):
        self._hit("orders_by_hour")
        return [HourRow(9, 20, 30_000.0), HourRow(10, 25, 40_000.0)]

    def order_composition(self, day):
        self._hit("order_composition")
        return [
            CompositionRow("5", gross=270_000.0, net=243_000.0, estimated_cost=150_000.0, promo=100_000.0),
            CompositionRow("2", gross=60_000.0, net=50_000.0, estimated_cost=30_000.0, promo=10_000.0),
        ]

    def seller_discounts(self, day):
        self._hit("seller_discounts")
        return [SellerDiscountRow(1, "VENDEDOR 1", 40_000.0, 45_000.0, 18_000.0), SellerDiscountRow(2, "VENDEDOR 2", 20_000.0, 30_000.0, 5_000.0)]

    def invoiced_movements(self, day):
        self._hit("invoiced_movements")
        return MovementTotals(cmv=150_000.0, icms_st=60.0, icms_cost=15_000.0, promo=90_000.0, value=240_000.0)


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def make_client(tmp_path):
    def _make(repository: FakeRepository, store: GoalsStore | None = None) -> tuple[TestClient, DashboardService]:
        deps = ServiceDependencies(
            repository=repository,
            goals_store=store or GoalsStore(local_path=tmp_path / "goals.json"),
            clock=lambda: NOW,
        )
        service = DashboardService(deps)
        app = FastAPI()
        app.include_router(dashboard_router, prefix="/api/v1")
        app.dependency_overrides[get_dashboard_service] = lambda: service
        return TestClient(app, raise_server_exceptions=False), service

    return _make


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch):
    for name in ("DASHBOARD_GCS_BUCKET", "FINANCE_GCS_BUCKET", "GCS_ACCESS_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DASHBOARD_PSEUDONYM_KEY", "chave-de-teste")


@pytest.fixture
def client(repo, make_client):
    return make_client(repo)[0]
