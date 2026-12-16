"""
Testes unitários de performance Core, Dashboard cold-start e Snapshots L2 GCS.
"""
from __future__ import annotations

from datetime import date
import gzip
import json
import threading
import time
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import httpx
import pandas as pd
import pytest

from src.api import app
from src.core import database as db_module
from src.core import shared_data
from src.core.shared_data import (
    GcsSnapshotStore,
    get_gcs_access_token,
    get_shared_active_catalog,
    get_shared_monthly_net_sales,
    invalidate_shared_data,
)
from src.core.warmup_router import get_oidc_verifier, get_warmup_runners
from src.modules.dashboard.service.dashboard_service import DashboardService, ReportRequest, ServiceDependencies
from src.modules.dashboard.service.data_access import MAX_PARALLEL_QUERIES
from src.modules.dashboard.service.goals_store import GoalsStore
from src.modules.dashboard.service.snapshot_store import (
    SnapshotStore,
    deserialize_snapshot,
    load_snapshot,
    serialize_snapshot,
)
from tests.dashboard.conftest import NOW, FakeRepository
from tests.dashboard.test_sales_snapshot import FakeGrainRepository, row


@pytest.fixture(autouse=True)
def _reset_shared_caches(monkeypatch):
    invalidate_shared_data()
    for var in ("SNAPSHOT_GCS_BUCKET", "DASHBOARD_GCS_BUCKET", "FINANCE_GCS_BUCKET", "GCS_ACCESS_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    yield
    invalidate_shared_data()
    db_module.close_db_pool()


def test_gzip_middleware_compresses_large_responses(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    monkeypatch.setenv("ENVIRONMENT", "development")

    with TestClient(app) as client:
        resp = client.get("/openapi.json", headers={"Accept-Encoding": "gzip"})
        assert resp.status_code == 200
        assert resp.headers.get("content-encoding") == "gzip"
        assert "paths" in resp.json()


def test_lifespan_does_not_warmup_pricing(monkeypatch):
    called = []
    import src.api as api_module

    monkeypatch.setattr(api_module, "get_cached_base_data", lambda *a, **kw: called.append(1))
    with TestClient(app):
        time.sleep(0.05)
    assert called == []


def test_database_connection_pool_reuses_and_discards_broken(monkeypatch):
    db_module.close_db_pool()
    created = []

    def fake_connect(conn_str, timeout=30):
        conn = MagicMock(name=f"conn-{len(created)}")
        created.append(conn)
        return conn

    monkeypatch.setattr(db_module.pyodbc, "connect", fake_connect)
    c1 = db_module.get_db_connection(conn_str="DSN=TEST_POOL")
    c1.close()  # devolve ao pool
    assert len(created) == 1
    assert created[0].close.call_count == 0

    c2 = db_module.get_db_connection(conn_str="DSN=TEST_POOL")
    assert len(created) == 1  # reutilizou conexão
    c2.mark_broken()
    c2.close()  # conexão quebrada deve ser descartada
    assert created[0].close.call_count == 1

    c3 = db_module.get_db_connection(conn_str="DSN=TEST_POOL")
    assert len(created) == 2  # abriu nova conexão
    c3.close()
    db_module.close_db_pool()


def test_shared_active_catalog_single_flight_and_invalidation():
    calls = []

    def slow_fetcher():
        calls.append(threading.get_ident())
        time.sleep(0.08)
        return pd.DataFrame([{"Codigo": 1, "Pc.Venda": 10.0}])

    barrier = threading.Barrier(5)
    results = []

    def worker():
        barrier.wait()
        results.append(get_shared_active_catalog(fetcher=slow_fetcher, ttl_seconds=60.0))

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(calls) == 1
    assert len(results) == 5
    assert all(len(df) == 1 for df in results)

    invalidate_shared_data()
    get_shared_active_catalog(fetcher=slow_fetcher, ttl_seconds=60.0)
    assert len(calls) == 2


def test_gcs_snapshot_store_noop_without_bucket():
    store = GcsSnapshotStore()
    assert not store.is_configured
    assert store.read_json_gz("snapshots/any.json.gz") is None
    assert store.write_json_gz("snapshots/any.json.gz", {"ok": True}) is False


def test_gcs_snapshot_store_gzip_roundtrip_and_expiration(monkeypatch):
    monkeypatch.setenv("GCS_ACCESS_TOKEN", "tok-test")
    blobs = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            name = request.url.params["name"]
            blobs[name] = request.content
            return httpx.Response(200, json={"name": name})
        # GET
        raw_path = request.url.path.split("/o/", 1)[1]
        from urllib.parse import unquote

        name = unquote(raw_path)
        if name not in blobs:
            return httpx.Response(404)
        return httpx.Response(200, content=blobs[name])

    store = GcsSnapshotStore(bucket="bkt-test", transport=httpx.MockTransport(handler))
    assert store.is_configured
    assert store.write_json_gz("snapshots/test.json.gz", {"hello": "world", "n": 42}) is True

    # Verifica que o conteúdo gravado está comprimido com gzip
    raw = blobs["snapshots/test.json.gz"]
    assert raw[:2] == b"\x1f\x8b"
    envelope = json.loads(gzip.decompress(raw).decode("utf-8"))
    assert envelope["payload"] == {"hello": "world", "n": 42}

    assert store.read_json_gz("snapshots/test.json.gz", max_age_seconds=3600) == {"hello": "world", "n": 42}
    # Simula expiração manipulando written_at
    envelope["written_at"] = time.time() - 7200
    blobs["snapshots/test.json.gz"] = gzip.compress(json.dumps(envelope).encode("utf-8"))
    assert store.read_json_gz("snapshots/test.json.gz", max_age_seconds=60) is None


def test_shared_monthly_net_sales_single_flight():
    calls = []

    def fetcher():
        calls.append(1)
        return {"rows": [1, 2, 3]}

    r1 = get_shared_monthly_net_sales("2026-12", fetcher=fetcher)
    r2 = get_shared_monthly_net_sales("2026-12", fetcher=fetcher)
    assert r1 == {"rows": [1, 2, 3]} and r2 == r1
    assert len(calls) == 1


def test_get_gcs_access_token_caches_metadata_token(monkeypatch):
    monkeypatch.delenv("GCS_ACCESS_TOKEN", raising=False)
    calls = []

    class _FakeResp:
        status_code = 200

        def json(self):
            return {"access_token": "meta-tok-123"}

    class _FakeClient:
        is_closed = False

        def get(self, url, **kwargs):
            calls.append(url)
            return _FakeResp()

    monkeypatch.setattr(shared_data, "_get_shared_metadata_client", lambda timeout: _FakeClient())
    assert get_gcs_access_token() == "meta-tok-123"
    assert get_gcs_access_token() == "meta-tok-123"
    assert len(calls) == 1


def test_warmup_router_auth_and_execution(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AFFINITY_SYNC_AUDIENCE", "https://fitoherb.run.app")
    monkeypatch.setenv("AFFINITY_SYNC_INVOKER_SA", "sched@proj.iam.gserviceaccount.com")

    class _FakeVerifier:
        def verify(self, token: str, audience: str):
            if token != "valid-oidc-token":
                raise ValueError("bad token")
            return {
                "aud": audience,
                "email": "sched@proj.iam.gserviceaccount.com",
                "email_verified": True,
            }

    def _boom():
        raise RuntimeError("detalhe interno sensivel 10.0.0.1")

    app.dependency_overrides[get_oidc_verifier] = lambda: _FakeVerifier()
    app.dependency_overrides[get_warmup_runners] = lambda: {
        "active_catalog": lambda: {"rows": 120},
        "finance": _boom,
    }
    try:
        client = TestClient(app)
        # Sem token -> 401
        unauth = client.post("/internal/v1/cache/warm-snapshots")
        assert unauth.status_code == 401

        # Token válido -> 200 com resumo e sem vazar detalhe/stacktrace
        ok = client.post(
            "/internal/v1/cache/warm-snapshots?modules=active_catalog,finance",
            headers={"Authorization": "Bearer valid-oidc-token"},
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["data"]["modules"]["active_catalog"]["status"] == "ok"
        assert body["data"]["modules"]["active_catalog"]["details"]["rows"] == 120
        assert body["data"]["modules"]["finance"]["status"] == "error"
        assert body["data"]["modules"]["finance"]["errorType"] == "RuntimeError"
        assert "10.0.0.1" not in ok.text
    finally:
        app.dependency_overrides.clear()


def test_dashboard_parallel_queries_increased_and_cold_start_non_blocking(tmp_path):
    assert MAX_PARALLEL_QUERIES == 8

    class _SlowSnapshotRepo(FakeRepository):
        def __init__(self) -> None:
            super().__init__()
            self._grain = FakeGrainRepository(
                [row(date(2026, 3, 10), 2, 2, 6, 11, 80_000)],
                delay=0.35,  # simula carga lenta do SQL Server em fatias trimestrais
            )

        def sales_dictionaries(self):
            return self._grain.sales_dictionaries()

        def sales_grain(self, start, end, sink):
            return self._grain.sales_grain(start, end, sink)

    repo = _SlowSnapshotRepo()
    deps = ServiceDependencies(
        repository=repo,
        goals_store=GoalsStore(local_path=tmp_path / "g.json"),
        clock=lambda: NOW,
    )
    service = DashboardService(deps)

    t0 = time.monotonic()
    res = service.get_overview(ReportRequest("MES"))
    elapsed = time.monotonic() - t0

    assert res.data["kpis"] is not None
    # Não bloqueou esperando os ~2.8s das fatias trimestrais (8 fatias * 0.35s)
    assert elapsed < 0.6


def test_dashboard_snapshot_store_gcs_l2_roundtrip():
    repo = FakeGrainRepository(
        [
            row(date(2025, 6, 10), 1, 1, 5, 10, 50_000),
            row(date(2026, 12, 2), 3, 3, 5, 12, 30_000),
        ]
    )
    snap = load_snapshot(repo, date(2025, 1, 1), date(2026, 12, 9))
    serialized = serialize_snapshot(snap)
    restored = deserialize_snapshot(serialized)
    assert restored is not None
    assert restored.first_day == snap.first_day
    assert restored.last_day == snap.last_day
    assert restored.row_count() == snap.row_count()

    # Simula carga via GCS L2 sem tocar no SQL Server
    class _MemoryGcsStore:
        is_configured = True

        def __init__(self, payload):
            self._payload = payload
            self.writes = 0

        def read_json_gz(self, blob_name: str, max_age_seconds: float = 86400.0):
            return self._payload

        def write_json_gz(self, blob_name: str, payload: dict) -> bool:
            self.writes += 1
            return True

    fresh_repo = FakeGrainRepository([])
    store = SnapshotStore(fresh_repo, lambda: NOW, gcs_store=_MemoryGcsStore(serialized))
    view = store.view(date(2025, 1, 1), date(2026, 12, 9))
    assert view is not None
    assert fresh_repo.calls["sales_dictionaries"] == 0  # veio 100% do GCS L2!
    assert len(view.daily_sales(date(2025, 1, 1), date(2026, 12, 9))) == 2
