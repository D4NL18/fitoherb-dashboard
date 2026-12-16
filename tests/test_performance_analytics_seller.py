"""
Testes unitários de performance, paralelismo, LGPD e resiliência — Frente 2
(`analytics`, `sales_trend` e `seller`).
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
import threading
import time
from typing import Dict, List
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api import app
from src.modules.analytics.domain.cross_sell import CatalogEntry
from src.modules.analytics.service import analytics_cache, analytics_service
from src.modules.analytics.service.analytics_cache import CatalogSnapshot
from src.modules.sales_trend.domain.sales_trend import MonthlySales, SkuSeries, TrendCatalogEntry
from src.modules.sales_trend.service import sales_trend_cache
from src.modules.seller.domain.churn import SellerCustomerHistory
from src.modules.seller.domain.suggested_sale import CatalogProduct, CoOccurrenceRule, CustomerSkuPurchase
from src.modules.seller.repository import seller_repository as seller_repo_module
from src.modules.seller.repository.records import SellerCustomerRecord, SellerInfoRecord, SellerMonthlySnapshot
from src.modules.seller.repository.seller_repository import SellerRepository
from src.modules.seller.service.seller_service import SellerService


# ---------------------------------------------------------------------------
# 1. Analytics: Event Loop não bloqueado em post_seasonality_ai_insights
# ---------------------------------------------------------------------------


def test_post_seasonality_ai_insights_does_not_block_event_loop(monkeypatch):
    """
    Garante que a computação síncrona (pyodbc/Pandas/NumPy) em `generate_seasonality_ai_insights`
    roda no threadpool via `run_in_threadpool`, sem travar o event loop do worker Uvicorn.
    """
    loop_thread_id = threading.get_ident()
    compute_thread_ids: List[int] = []
    concurrent_ticks = 0

    def slow_compute_sync(sku: int):
        compute_thread_ids.append(threading.get_ident())
        time.sleep(0.12)
        fake_res = MagicMock()
        fake_res.produto.codigo = sku
        return fake_res, "2026-12-16"

    async def fake_ai_insights(*, seasonality_result, data_referencia, force_refresh=False):
        profile = MagicMock(
            resumo="Resumo",
            principio_ativo_ou_composicao="Ativo",
            finalidade="Uso",
            perfil_consumo="Diário",
        )
        payload = MagicMock(
            perfil_produto=profile,
            resumo_sazonal="Sazonal",
            fatores_explicativos=[],
            recomendacoes=["Ação 1"],
            aviso_metodologico="Aviso",
        )
        return MagicMock(
            sku=seasonality_result.produto.codigo,
            payload=payload,
            fontes=[],
            modelo="gemini-test",
            cached=False,
            gerado_em="2026-12-16T12:00:00Z",
        )

    monkeypatch.setattr(analytics_service, "_compute_seasonality_for_ai", slow_compute_sync)
    monkeypatch.setattr(analytics_service.seasonality_ai_service, "get_or_generate_ai_insights", fake_ai_insights)

    async def ticker():
        nonlocal concurrent_ticks
        for _ in range(5):
            await asyncio.sleep(0.015)
            concurrent_ticks += 1

    async def run_scenario():
        nonlocal loop_thread_id
        loop_thread_id = threading.get_ident()
        resp, _ = await asyncio.gather(
            analytics_service.generate_seasonality_ai_insights(sku=1001, force_refresh=False),
            ticker(),
        )
        return resp

    response = asyncio.run(run_scenario())
    assert response.data.sku == 1001
    assert compute_thread_ids, "A computação síncrona deveria ter sido executada"
    assert compute_thread_ids[0] != loop_thread_id, "Computação síncrona bloqueou a thread do event loop!"
    assert concurrent_ticks == 5


# ---------------------------------------------------------------------------
# 2. Analytics: Paralelismo em _build_churn_snapshot
# ---------------------------------------------------------------------------


def test_build_churn_snapshot_executes_queries_in_parallel(monkeypatch):
    """
    Valida que `_build_churn_snapshot` dispara as queries independentes em paralelo
    usando ThreadPoolExecutor (barreira de 4 threads sincronizadas simultaneamente).
    """
    analytics_cache.reset_cache()
    barrier = threading.Barrier(4, timeout=3.0)
    active = 0
    max_active = 0
    lock = threading.Lock()

    def _track_parallel():
        nonlocal active, max_active
        with lock:
            active += 1
            if active > max_active:
                max_active = active
        barrier.wait()
        with lock:
            active -= 1

    def fake_orders(cutoff):
        _track_parallel()
        return pd.DataFrame(columns=["customer_code", "order_date"])

    def fake_revenue(cutoff):
        _track_parallel()
        return pd.DataFrame(columns=["customer_code", "year", "month", "net_revenue", "order_count"])

    def fake_top_products(cutoff):
        _track_parallel()
        return pd.DataFrame(columns=["customer_code", "sku", "revenue", "last_date"])

    def fake_metadata(cutoff):
        _track_parallel()
        return pd.DataFrame(columns=["customer_code", "customer_name", "seller_name", "city", "uf"])

    fake_catalog = CatalogSnapshot(
        reference_date=date(2026, 12, 16),
        loaded_at=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc),
        entries={},
        search_index=(),
    )

    monkeypatch.setattr(analytics_cache.sales_repository, "fetch_customer_orders", fake_orders)
    monkeypatch.setattr(analytics_cache.sales_repository, "fetch_customer_monthly_revenue", fake_revenue)
    monkeypatch.setattr(analytics_cache.sales_repository, "fetch_customer_top_products", fake_top_products)
    monkeypatch.setattr(analytics_cache.sales_repository, "fetch_customer_metadata", fake_metadata)
    monkeypatch.setattr(analytics_cache, "get_catalog", lambda: fake_catalog)

    snapshot = analytics_cache._build_churn_snapshot()
    assert snapshot is not None
    assert max_active >= 4, f"Esperado >= 4 queries paralelas, observado {max_active}"
    analytics_cache.reset_cache()


# ---------------------------------------------------------------------------
# 3. Analytics: Unificação de catálogo da Canibalização
# ---------------------------------------------------------------------------


def test_cannibalization_catalog_reuses_analytics_cache(monkeypatch):
    """Garante que `get_cannibalization_catalog()` reutiliza `analytics_cache.get_catalog()` sem query duplicada."""
    fake_entry = CatalogEntry(
        code=1234,
        description="PROPOLIS VERDE",
        supplier="FITOHERB",
        stock=42.0,
        price=29.90,
        unit_cost=15.0,
        is_cost_estimated=False,
        category="EXTRATOS",
    )
    fake_snap = CatalogSnapshot(
        reference_date=date(2026, 12, 16),
        loaded_at=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc),
        entries={1234: fake_entry},
        search_index=(),
    )
    calls = 0

    def fake_get_catalog():
        nonlocal calls
        calls += 1
        return fake_snap

    monkeypatch.setattr(analytics_cache, "get_catalog", fake_get_catalog)

    catalog = analytics_service.get_cannibalization_catalog()
    assert calls == 1
    assert "1234" in catalog
    assert catalog["1234"]["description"] == "PROPOLIS VERDE"
    assert catalog["1234"]["category"] == "EXTRATOS"
    assert catalog["1234"]["current_stock"] == 42
    assert catalog["1234"]["last_cost"] == 15.0
    assert catalog["1234"]["current_price"] == 29.90


# ---------------------------------------------------------------------------
# 4. Analytics: LGPD Cache-Control: no-store nas rotas de cliente e churn
# ---------------------------------------------------------------------------


def test_lgpd_cache_control_no_store_on_customer_and_churn_routes(monkeypatch):
    """Valida header `Cache-Control: no-store` nas 4 rotas com dados de clientes."""
    from src.modules.analytics.api.schemas import (
        AnalyticsMeta,
        ChurnCustomersData,
        ChurnCustomersResponse,
        ChurnSummaryKpi,
        CrossSellParameters,
        CustomerChurnDetailData,
        CustomerChurnDetailResponse,
        CustomerCrossSellData,
        CustomerCrossSellResponse,
        CustomerPagedMeta,
        InactiveChurnData,
        InactiveChurnResponse,
        PagedMeta,
    )

    now_iso = "2026-12-16T12:00:00Z"
    paged_meta = PagedMeta(
        timestamp=now_iso,
        version="1.1.0",
        data_referencia="2026-12-16",
        page=1,
        limit=20,
        offset=0,
        total_items=0,
        total_pages=0,
    )
    customer_paged_meta = CustomerPagedMeta(
        timestamp=now_iso,
        version="1.1.0",
        data_referencia="2026-12-16",
        page=1,
        limit=20,
        offset=0,
        total_items=0,
        total_pages=0,
        parametros=CrossSellParameters(),
        motivo_vazio=None,
    )
    simple_meta = AnalyticsMeta(timestamp=now_iso, version="1.0.0", data_referencia="2026-12-16")

    monkeypatch.setattr(
        analytics_service,
        "get_customer_cross_sell",
        lambda code, page_req: CustomerCrossSellResponse(
            data=CustomerCrossSellData(recomendacoes=[]),
            meta=customer_paged_meta,
        ),
    )
    monkeypatch.setattr(
        analytics_service,
        "get_churn_customers",
        lambda *args, **kwargs: ChurnCustomersResponse(
            data=ChurnCustomersData(
                resumo=ChurnSummaryKpi(
                    total_em_risco=0,
                    total_alerta=0,
                    total_saudavel=0,
                    total_inativos=0,
                    receita_mensal_em_risco=0.0,
                ),
                items=[],
            ),
            meta=paged_meta,
        ),
    )
    monkeypatch.setattr(
        analytics_service,
        "get_inactive_churn",
        lambda *args, **kwargs: InactiveChurnResponse(
            data=InactiveChurnData(total_inativos=0, items=[]),
            meta=paged_meta,
        ),
    )
    monkeypatch.setattr(
        analytics_service,
        "get_customer_churn_detail",
        lambda code: CustomerChurnDetailResponse(
            data=CustomerChurnDetailData(
                customer_code=code,
                customer_name="Cliente Teste",
                seller_name="Vendedor",
                city="Cidade/SP",
                status="EM_RISCO",
                dias_sem_comprar=60,
                data_ultimo_pedido="2026-10-16",
                gap_tipico=30.0,
                dias_referencia=30,
                fator_tempo=2.0,
                faturamento_medio_mensal=1000.0,
                score_prioridade=2000.0,
                historico_curto=False,
                variacao_receita_trimestral_pct=-25.0,
                historico_mensal=[],
                produtos_perdidos=[],
            ),
            meta=simple_meta,
        ),
    )

    client = TestClient(app)
    routes = [
        "/api/v1/analytics/cross-sell/customer/12345",
        "/api/v1/analytics/churn/customers",
        "/api/v1/analytics/churn/inactive",
        "/api/v1/analytics/churn/customers/12345",
    ]
    for route in routes:
        resp = client.get(route)
        assert resp.status_code == 200, f"Rota {route} retornou {resp.status_code}"
        assert resp.headers.get("cache-control") == "no-store", f"Rota {route} sem Cache-Control: no-store"


# ---------------------------------------------------------------------------
# 5. Sales Trend: Catálogo e vendas mensais em paralelo
# ---------------------------------------------------------------------------


def test_sales_trend_builds_snapshot_in_parallel():
    """Valida que `sales_trend_cache._build_snapshot()` executa catálogo e vendas em paralelo."""
    sales_trend_cache.reset_cache()
    barrier = threading.Barrier(2, timeout=3.0)

    mock_catalog = {
        101: TrendCatalogEntry(101, "CHA VERDE", "FITO", "cha verde"),
    }
    mock_sales = MonthlySales(
        first_month=202601,
        month_count=2,
        series={
            101: SkuSeries(quantity=(10000, 20000), revenue=(100000, 200000), movement_mask=3),
            999: SkuSeries(quantity=(10000, 10000), revenue=(50000, 50000), movement_mask=3),  # inativo
        },
        first_sale_date=date(2026, 1, 1),
    )

    def parallel_catalog():
        barrier.wait()
        return mock_catalog

    def parallel_sales(cutoff_date, active_skus=None):
        barrier.wait()
        return mock_sales

    with patch("src.modules.sales_trend.service.sales_trend_cache.fetch_active_catalog", side_effect=parallel_catalog):
        with patch("src.modules.sales_trend.service.sales_trend_cache.fetch_monthly_net_sales", side_effect=parallel_sales):
            snap = sales_trend_cache.get_snapshot()

    assert 101 in snap.monthly_sales.series
    assert 999 not in snap.monthly_sales.series, "SKU inativo deve ser filtrado pós-paralelismo"
    sales_trend_cache.reset_cache()


# ---------------------------------------------------------------------------
# 6. Seller: LRU eviction, cache de list_sellers, paralelismo >= 4 e SQL sargável
# ---------------------------------------------------------------------------


def test_seller_repository_lru_eviction_on_main_and_sku_cache():
    """Valida que `_cache` e `_sku_cache` aplicam eviction LRU respeitando `max_cache_entries`."""
    repo = SellerRepository(max_cache_entries=3)

    repo._cached(("k", 1), lambda: "v1")
    repo._cached(("k", 2), lambda: "v2")
    repo._cached(("k", 3), lambda: "v3")
    # Acessa k1 para promovê-lo a MRU (k2 passa a ser o LRU)
    assert repo._cached(("k", 1), lambda: "should-not-reload") == "v1"
    # Inserção da 4ª chave deve remover k2
    repo._cached(("k", 4), lambda: "v4")

    assert len(repo._cache) == 3
    assert ("k", 2) not in repo._cache
    assert ("k", 1) in repo._cache
    assert ("k", 3) in repo._cache
    assert ("k", 4) in repo._cache

    # Valida também `_sku_cache` LRU
    repo._query = MagicMock(return_value=[])
    ref = date(2026, 12, 16)
    repo._seller_sku_purchases("S1", ref)
    repo._seller_sku_purchases("S2", ref)
    repo._seller_sku_purchases("S3", ref)
    # Acessa S1 para promovê-lo a MRU (S2 vira LRU)
    repo._seller_sku_purchases("S1", ref)
    repo._seller_sku_purchases("S4", ref)

    assert len(repo._sku_cache) == 3
    assert ("S2", ref) not in repo._sku_cache
    assert ("S1", ref) in repo._sku_cache
    assert ("S3", ref) in repo._sku_cache
    assert ("S4", ref) in repo._sku_cache


def test_seller_repository_list_sellers_uses_cache():
    """Valida que `list_sellers()` utiliza `self._cached` e evita repetir a query no TTL."""
    repo = SellerRepository()
    query_mock = MagicMock(return_value=[("10", "Vendedor A"), ("20", "Vendedor B")])
    repo._query = query_mock

    ref = date(2026, 12, 16)
    first = repo.list_sellers(ref)
    second = repo.list_sellers(ref)

    assert len(first) == 2
    assert first == second
    assert query_mock.call_count == 1


def test_seller_service_dashboard_uses_at_least_4_concurrent_workers():
    """Valida que `SellerService.get_dashboard()` executa >= 4 chamadas do repositório em paralelo."""
    barrier = threading.Barrier(4, timeout=3.0)
    active = 0
    max_active = 0
    lock = threading.Lock()

    def _enter_parallel():
        nonlocal active, max_active
        with lock:
            active += 1
            if active > max_active:
                max_active = active
        barrier.wait()
        with lock:
            active -= 1

    class ParallelFakeRepo:
        def get_monthly_snapshot(self, code, month_start, month_end, ref):
            _enter_parallel()
            return SellerMonthlySnapshot(
                seller=SellerInfoRecord(code=code, name="Vendedor Teste"),
                target=10000.0,
                goal_source="ERP_SELLERS",
                invoiced=5000.0,
                customers_total=10,
                customers_positivated=5,
                by_supplier=(),
                by_product=(),
            )

        def get_churn_histories(self, code, ref) -> List[SellerCustomerHistory]:
            _enter_parallel()
            return []

        def list_customers(self, code, ref) -> List[SellerCustomerRecord]:
            _enter_parallel()
            return []

        def get_active_catalog(self) -> Dict[str, CatalogProduct]:
            _enter_parallel()
            return {}

        def get_cooccurrence_rules(self, code, ref) -> List[CoOccurrenceRule]:
            return []

        def warm_sku_purchases(self, code, ref) -> None:
            return None

        def get_customer_sku_purchases(self, code, cust_code, ref) -> List[CustomerSkuPurchase]:
            return []

    svc = SellerService(erp_repo=ParallelFakeRepo(), today_fn=lambda: date(2026, 12, 16))
    result = svc.get_dashboard("10", month="2026-12")
    assert result.data["seller"]["code"] == "10"
    assert max_active >= 4, f"Esperado concorrência >= 4 no dashboard do vendedor, observado {max_active}"


def test_seller_queries_use_sargable_seller_code_predicate():
    """Garante que todas as queries sobre `Externo01.Vendas` usam filtro sargável direto `v.[Cod Vendedor] = ?`."""
    non_sargable = []
    for name, sql in seller_repo_module.ALL_SELLER_QUERIES.items():
        if "Externo01.Vendas" not in sql or name == "list_active_sellers":
            continue
        if f"{seller_repo_module.SELLER_CODE_EXPR} = ?" in sql:
            non_sargable.append(name)
        assert "v.[Cod Vendedor] = ?" in sql, f"Query {name} sem predicado sargável v.[Cod Vendedor] = ?"
    assert non_sargable == [], f"Queries com predicado não-sargável: {non_sargable}"
