"""Testes do GoalsStore: arquivo local, conflito de versão (DSH-003) e GCS com ifGenerationMatch (transporte simulado)."""
import json

import httpx
import pytest

from src.modules.dashboard.domain.exceptions import GoalStoreUnavailableError, GoalVersionConflictError
from src.modules.dashboard.service.goals_store import GoalChange, GoalsStore


@pytest.fixture(autouse=True)
def _no_bucket(monkeypatch):
    for name in ("DASHBOARD_GCS_BUCKET", "FINANCE_GCS_BUCKET", "GCS_ACCESS_TOKEN"):
        monkeypatch.delenv(name, raising=False)


def test_local_documento_vazio_na_primeira_leitura(tmp_path):
    doc = GoalsStore(local_path=tmp_path / "goals.json").load()
    assert doc.version == 0 and doc.goals == {}


def test_local_grava_e_incrementa_versao(tmp_path):
    store = GoalsStore(local_path=tmp_path / "goals.json")
    first = store.save_goal(GoalChange("2026-12", 4_800_000.0, "diretoria", "0"))
    second = store.save_goal(GoalChange("2027-01", 5_000_000.0, "diretoria", "1"))
    assert first.version == 1 and second.version == 2
    reloaded = store.load()
    assert reloaded.values() == {"2026-12": 4_800_000.0, "2027-01": 5_000_000.0}
    assert reloaded.goals["2026-12"].updated_by == "diretoria"
    payload = json.loads((tmp_path / "goals.json").read_text(encoding="utf-8"))
    assert set(payload["goals"][0]) == {"month", "value", "updatedAt", "updatedBy"}  # C-5: sem dado pessoal


def test_local_conflito_de_versao_retorna_dsh_003(tmp_path):
    store = GoalsStore(local_path=tmp_path / "goals.json")
    store.save_goal(GoalChange("2026-12", 100.0, "ana", "0"))
    with pytest.raises(GoalVersionConflictError) as err:
        store.save_goal(GoalChange("2026-12", 200.0, "bia", "0"))  # versão desatualizada
    assert err.value.code == "DSH-003" and err.value.status_code == 409
    assert store.load().values()["2026-12"] == 100.0


def test_local_sem_expected_version_nao_checa_versao(tmp_path):
    store = GoalsStore(local_path=tmp_path / "goals.json")
    store.save_goal(GoalChange("2026-12", 100.0, "ana"))
    assert store.save_goal(GoalChange("2026-12", 150.0, "bia")).version == 2


def test_local_arquivo_corrompido_vira_dsh_005(tmp_path):
    path = tmp_path / "goals.json"
    path.write_text("{ nao e json", encoding="utf-8")
    with pytest.raises(GoalStoreUnavailableError) as err:
        GoalsStore(local_path=path).load()
    assert err.value.code == "DSH-005"


class _FakeGcs:
    """Servidor GCS mínimo: guarda um objeto e respeita ifGenerationMatch."""

    def __init__(self):
        self.body = None
        self.generation = 0
        self.last_upload_url = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            if self.body is None:
                return httpx.Response(404)
            return httpx.Response(200, content=self.body, headers={"x-goog-generation": str(self.generation)})
        self.last_upload_url = str(request.url)
        expected = int(request.url.params["ifGenerationMatch"])
        if expected != self.generation:
            return httpx.Response(412)
        self.body = request.content
        self.generation += 1
        return httpx.Response(200, json={})


def _gcs_store(tmp_path, monkeypatch, fake):
    monkeypatch.setenv("DASHBOARD_GCS_BUCKET", "bucket-teste")
    monkeypatch.setenv("GCS_ACCESS_TOKEN", "token-teste")
    return GoalsStore(local_path=tmp_path / "unused.json", transport=httpx.MockTransport(fake))


def test_gcs_cria_objeto_com_if_generation_match_zero(tmp_path, monkeypatch):
    fake = _FakeGcs()
    doc = _gcs_store(tmp_path, monkeypatch, fake).save_goal(GoalChange("2026-12", 100.0, "ana", "0"))
    assert doc.version == 1 and "ifGenerationMatch=0" in fake.last_upload_url
    assert not (tmp_path / "unused.json").exists()


def test_gcs_le_e_atualiza_com_geracao_corrente(tmp_path, monkeypatch):
    fake = _FakeGcs()
    store = _gcs_store(tmp_path, monkeypatch, fake)
    store.save_goal(GoalChange("2026-12", 100.0, "ana", "0"))
    store.save_goal(GoalChange("2026-12", 120.0, "ana", "1"))
    assert "ifGenerationMatch=1" in fake.last_upload_url
    assert store.load().values() == {"2026-12": 120.0}


def test_gcs_http_412_em_corrida_vira_conflito_dsh_003(tmp_path, monkeypatch):
    fake = _FakeGcs()
    store = _gcs_store(tmp_path, monkeypatch, fake)
    store.save_goal(GoalChange("2026-12", 100.0, "ana", "0"))
    original_call = fake.__call__

    def racing(request):
        if request.method == "POST":
            fake.generation += 1  # outro cliente gravou entre a leitura e a escrita
        return original_call(request)

    racing_store = GoalsStore(local_path=tmp_path / "unused.json", transport=httpx.MockTransport(racing))
    with pytest.raises(GoalVersionConflictError):
        racing_store.save_goal(GoalChange("2026-12", 130.0, "bia", "1"))


def test_gcs_falha_de_rede_vira_dsh_005_sem_vazar_detalhe(tmp_path, monkeypatch):
    def boom(request):
        raise httpx.ConnectError("conexão recusada em 10.0.0.1")

    store = _gcs_store(tmp_path, monkeypatch, boom)
    with pytest.raises(GoalStoreUnavailableError) as err:
        store.load()
    assert "10.0.0.1" not in err.value.message


def test_gcs_http_500_vira_dsh_005(tmp_path, monkeypatch):
    store = _gcs_store(tmp_path, monkeypatch, lambda request: httpx.Response(500))
    with pytest.raises(GoalStoreUnavailableError):
        store.load()


def test_producao_sem_bucket_nao_grava_em_arquivo_local_efemero(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    store = GoalsStore(local_path=tmp_path / "goals.json")
    with pytest.raises(GoalStoreUnavailableError):
        store.save_goal(GoalChange("2026-12", 100.0, "ana"))
    assert not (tmp_path / "goals.json").exists()
