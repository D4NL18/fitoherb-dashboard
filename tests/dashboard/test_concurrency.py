"""Concorrência: requisições simultâneas não esgotam o pool interno (sem deadlock) e compartilham a carga (single-flight)."""
import threading
import time
from datetime import date

from src.modules.dashboard.service.dashboard_service import DashboardService, ReportRequest, ServiceDependencies
from src.modules.dashboard.service.goals_store import GoalsStore
from tests.dashboard.conftest import NOW, FakeRepository


class _SlowRepository(FakeRepository):
    def _hit(self, name):
        time.sleep(0.05)
        super()._hit(name)


def test_varios_overviews_concorrentes_terminam_e_nao_repetem_o_historico(tmp_path):
    repo = _SlowRepository()
    service = DashboardService(ServiceDependencies(repository=repo, goals_store=GoalsStore(local_path=tmp_path / "g.json"), clock=lambda: NOW))
    errors, results = [], []

    def call(day: int):
        try:
            results.append(service.get_overview(ReportRequest("MES", date(2026, 12, day))))
        except Exception as exc:  # pragma: no cover - falha reportada abaixo
            errors.append(exc)

    threads = [threading.Thread(target=call, args=(d,)) for d in range(1, 10)]
    started = time.monotonic()
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert not any(t.is_alive() for t in threads), "deadlock no pool de consultas"
    assert not errors and len(results) == 9
    assert repo.calls["daily_sales"] == 2  # histórico fechado + linha de hoje, uma única vez para todas as requisições
    assert time.monotonic() - started < 15
