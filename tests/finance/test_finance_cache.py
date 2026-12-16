"""
Testes unitários de cache Single-Flight, paralelismo, invalidação e L2 GCS no módulo Finance.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import threading
import time

from src.modules.finance.domain.account_mapping import ClassificationRule, MappingCatalog
from src.modules.finance.domain.balance_sheet import AgingBucketInput
from src.modules.finance.domain.cash_flow import (
    BankAccountBalance,
    CashMovementRecord,
    OpenTitleRecord,
)
from src.modules.finance.domain.income_statement import MonthlyDreInput
from src.modules.finance.service.finance_service import FinanceService
from src.modules.finance.service.mapping_store import FinanceMappingStore


class _CountingFinanceRepository:
    def __init__(self, delay: float = 0.0) -> None:
        self.calls: Counter[str] = Counter()
        self._lock = threading.Lock()
        self._delay = delay

    def _hit(self, name: str) -> None:
        if self._delay:
            time.sleep(self._delay)
        with self._lock:
            self.calls[name] += 1

    def fetch_bank_accounts(self, company: int = 1):
        self._hit("fetch_bank_accounts")
        return [BankAccountBalance(id=1, descricao="CAIXA", saldo=Decimal("500000.00"), ultima_movimentacao="2026-12-09")]

    def fetch_initial_balance_before(self, start_month: str, company: int = 1) -> Decimal:
        self._hit("fetch_initial_balance_before")
        return Decimal("450000.00")

    def fetch_cash_movements(self, start_month: str, end_month: str, company: int = 1):
        self._hit("fetch_cash_movements")
        return [
            CashMovementRecord(mes="2026-01", historico_id=10, descricao="RECEBIMENTO", valor=Decimal("100000.00")),
            CashMovementRecord(mes="2026-01", historico_id=20112, descricao="DIVERSOS", valor=Decimal("-50000.00")),
        ]

    def fetch_open_titles(self, reference_date: date, weeks: int, company: int = 1):
        self._hit("fetch_open_titles")
        return [
            OpenTitleRecord(vencimento=date(2026, 12, 10), valor=Decimal("150000.00"), tipo="RECEBER"),
        ]

    def fetch_dre_inputs(self, start_month: str, end_month: str, catalog: MappingCatalog, company: int = 1):
        self._hit("fetch_dre_inputs")
        return [
            MonthlyDreInput(
                mes="2026-01",
                receita_bruta=Decimal("1000000.00"),
                devolucoes=Decimal("-10000.00"),
                impostos_sobre_vendas=Decimal("-150000.00"),
                cmv=Decimal("-500000.00"),
                desp_comerciais=Decimal("-40000.00"),
                desp_logisticas=Decimal("-50000.00"),
                desp_administrativas=Decimal("-60000.00"),
                desp_pessoal=Decimal("-80000.00"),
                desp_nao_classificadas=Decimal("-5000.00"),
                resultado_financeiro=Decimal("-5000.00"),
            )
        ]

    def fetch_balance_sheet_raw(self, reference_date: date, company: int = 1):
        self._hit("fetch_balance_sheet_raw")
        return {
            "caixa_e_bancos": Decimal("500000.00"),
            "aging_recebiveis": [AgingBucketInput("0_A_VENCER", "A vencer", Decimal("700000.00"))],
            "estoques": Decimal("600000.00"),
            "tributos_a_recuperar": Decimal("0.00"),
            "fornecedores": Decimal("900000.00"),
            "obrigacoes_fiscais": Decimal("0.00"),
        }

    def fetch_working_capital_90d(self, reference_date: date, company: int = 1):
        self._hit("fetch_working_capital_90d")
        return {
            "receita_90d": Decimal("1800000.00"),
            "cmv_90d": Decimal("900000.00"),
        }


def test_mapping_store_caches_and_invalidates_on_save(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(json.dumps({"version": "1.0.0", "rules": []}), encoding="utf-8")

    store = FinanceMappingStore(base_path=base_file, local_overlay_path=overlay_file)
    read_calls = []
    orig_read = store._read_rules_file

    def tracked_read(path, default_origin):
        read_calls.append(path.name)
        return orig_read(path, default_origin)

    monkeypatch.setattr(store, "_read_rules_file", tracked_read)

    cat1 = store.load_catalog()
    cat2 = store.load_catalog()
    assert cat1 is cat2
    assert len(read_calls) == 2  # base + overlay apenas na primeira leitura

    # Salvar aprovação deve invalidar o cache automaticamente
    store.save_approvals(
        [ClassificationRule("HISTORICO", 999, "FCO", "administrativas", "caixa", "GCS_APROVADO")]
    )
    cat3 = store.load_catalog()
    assert cat3 is not cat1
    assert cat3.resolve("HISTORICO", 999) is not None


def test_finance_service_reuses_cache_across_endpoints_and_invalidates_on_approve(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("SNAPSHOT_GCS_BUCKET", raising=False)
    monkeypatch.delenv("DASHBOARD_GCS_BUCKET", raising=False)

    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(json.dumps({"version": "1.0.0", "rules": []}), encoding="utf-8")

    repo = _CountingFinanceRepository()
    store = FinanceMappingStore(base_path=base_file, local_overlay_path=overlay_file)
    service = FinanceService(repository=repo, mapping_store=store)

    # 1. DFC + DRE + Reconciliação no mesmo período: reconciliação reaproveita cache sem repetir queries!
    cf = service.get_cash_flow("2026-01", "2026-01")
    dre = service.get_income_statement("2026-01", "2026-01", regime="presumido")
    rec = service.get_reconciliation("2026-01", "2026-01")

    assert cf["periodo"] == {"from": "2026-01", "to": "2026-01"}
    assert len(dre["meses"]) == 1
    assert len(rec["reconciliacaoDfcDre"]) == 1
    assert repo.calls["fetch_bank_accounts"] == 1
    assert repo.calls["fetch_initial_balance_before"] == 1
    assert repo.calls["fetch_cash_movements"] == 1
    assert repo.calls["fetch_dre_inputs"] == 1

    # 2. Balanço + Capital de Giro na mesma data: working_capital reaproveita balance_sheet!
    ref = date(2026, 1, 31)
    service.get_balance_sheet(ref_date=ref)
    service.get_working_capital(ref_date=ref)
    assert repo.calls["fetch_balance_sheet_raw"] == 1
    assert repo.calls["fetch_working_capital_90d"] == 1

    # 3. Projeção reaproveita fetch_bank_accounts já cacheado!
    service.get_cash_flow_projection(weeks=13, scenario="nominal")
    assert repo.calls["fetch_bank_accounts"] == 1
    assert repo.calls["fetch_open_titles"] == 1

    # 4. Aprovar classificação invalida cache e força recarga na próxima chamada
    service.approve_classifications(
        [
            {
                "fonte": "HISTORICO",
                "codigo": 20112,
                "grupoDfc": "FCO",
                "linhaDre": "administrativas",
                "grupoBalanco": "caixa",
            }
        ]
    )
    service.get_cash_flow("2026-01", "2026-01")
    assert repo.calls["fetch_cash_movements"] == 2


def test_finance_service_single_flight_and_parallelism(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("SNAPSHOT_GCS_BUCKET", raising=False)
    monkeypatch.delenv("DASHBOARD_GCS_BUCKET", raising=False)

    base_file = tmp_path / "base.json"
    base_file.write_text(json.dumps({"version": "1.0.0", "rules": []}), encoding="utf-8")

    # Cada query leva 0.08s; 3 queries independentes em paralelo devem terminar em ~0.10s (não 0.24s)
    repo = _CountingFinanceRepository(delay=0.08)
    store = FinanceMappingStore(base_path=base_file, local_overlay_path=tmp_path / "overlay.json")
    service = FinanceService(repository=repo, mapping_store=store)

    barrier = threading.Barrier(4)
    results = []

    def worker():
        barrier.wait()
        results.append(service.get_cash_flow("2026-01", "2026-01"))

    t0 = time.monotonic()
    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.monotonic() - t0

    assert len(results) == 4
    assert repo.calls["fetch_cash_movements"] == 1  # single-flight!
    assert elapsed < 0.22  # execução paralela das 3 queries independentes


def test_finance_service_gcs_l2_warm_and_read(tmp_path: Path):
    base_file = tmp_path / "base.json"
    base_file.write_text(json.dumps({"version": "1.0.0", "rules": []}), encoding="utf-8")

    class _MemGcs:
        is_configured = True

        def __init__(self) -> None:
            self.data = {}

        def read_json_gz(self, blob_name: str, max_age_seconds: float = 86400.0):
            return self.data.get(blob_name)

        def write_json_gz(self, blob_name: str, payload: dict) -> bool:
            self.data[blob_name] = payload
            return True

    gcs = _MemGcs()
    repo1 = _CountingFinanceRepository()
    store = FinanceMappingStore(base_path=base_file, local_overlay_path=tmp_path / "overlay.json")
    svc1 = FinanceService(repository=repo1, mapping_store=store, gcs_store=gcs)

    warm_info = svc1.warm_summary_snapshot(company=1)
    assert warm_info["persistedGcs"] is True
    assert "snapshots/finance_summary.json.gz" in gcs.data

    # Segunda instância fria lê diretamente do GCS L2 sem bater no SQL Server!
    repo2 = _CountingFinanceRepository()
    svc2 = FinanceService(repository=repo2, mapping_store=store, gcs_store=gcs)
    cf = svc2.get_cash_flow(None, None, company=1)
    assert cf["saldoAtualContas"] == 500000.0
    assert repo2.calls["fetch_cash_movements"] == 0
