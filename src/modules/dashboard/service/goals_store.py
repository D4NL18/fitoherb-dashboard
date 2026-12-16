"""Persistência das metas mensais do dashboard (ADR-011 D4): JSON `dashboard/goals.json` no GCS (via httpx, com
`ifGenerationMatch` para concorrência otimista) ou arquivo local em `outputs/` quando não há bucket (dev).
O objeto contém apenas mês, valor, data e usuário que alterou (condição C-5 do parecer LGPD)."""
from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import quote

import httpx

from src.core.shared_data import get_gcs_access_token
from src.modules.dashboard.domain.exceptions import GoalStoreUnavailableError, GoalVersionConflictError

logger = logging.getLogger(__name__)

DEFAULT_LOCAL_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "outputs" / "dashboard_goals.json"
DEFAULT_OBJECT_NAME = "dashboard/goals.json"
GCS_METADATA_TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
READ_TIMEOUT_SECONDS = 5.0
WRITE_TIMEOUT_SECONDS = 8.0
TOKEN_TIMEOUT_SECONDS = 3.0
HTTP_OK = (200, 201)
HTTP_NOT_FOUND = 404
HTTP_PRECONDITION_FAILED = 412
NO_GENERATION = 0  # `ifGenerationMatch=0` = "só grava se o objeto ainda não existir"


@dataclass(frozen=True)
class GoalRecord:
    month: str
    value: float
    updated_at: str
    updated_by: str


@dataclass(frozen=True)
class GoalsDocument:
    version: int = 0
    goals: Dict[str, GoalRecord] = field(default_factory=dict)

    def values(self) -> Dict[str, float]:
        return {month: record.value for month, record in self.goals.items()}


@dataclass(frozen=True)
class GoalChange:
    """Alteração solicitada: mês, valor, autor e versão que o cliente leu (None = sem checagem de versão)."""

    month: str
    value: float
    updated_by: str
    expected_version: Optional[str] = None


def _document_to_payload(doc: GoalsDocument) -> dict:
    return {
        "version": doc.version,
        "goals": [
            {"month": g.month, "value": g.value, "updatedAt": g.updated_at, "updatedBy": g.updated_by}
            for g in sorted(doc.goals.values(), key=lambda g: g.month)
        ],
    }


def _payload_to_document(payload: dict) -> GoalsDocument:
    goals = {
        str(item["month"]): GoalRecord(str(item["month"]), float(item["value"]), str(item.get("updatedAt", "")), str(item.get("updatedBy", "")))
        for item in payload.get("goals", [])
    }
    return GoalsDocument(version=int(payload.get("version", 0)), goals=goals)


def _apply_change(doc: GoalsDocument, change: GoalChange) -> GoalsDocument:
    """Valida a versão esperada (DSH-003) e devolve o documento com a meta atualizada e versão + 1."""
    if change.expected_version is not None and str(doc.version) != str(change.expected_version):
        raise GoalVersionConflictError()
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = GoalRecord(change.month, round(float(change.value), 2), stamp, change.updated_by)
    return replace(doc, version=doc.version + 1, goals={**doc.goals, change.month: record})


class GoalsStore:
    """Lê e grava metas; GCS quando há bucket configurado, caso contrário arquivo local (dev)."""

    def __init__(self, local_path: Optional[Path] = None, transport: Optional[httpx.BaseTransport] = None) -> None:
        self._local_path = local_path or DEFAULT_LOCAL_PATH
        self._transport = transport
        self._local_lock = threading.Lock()
        self._client_lock = threading.Lock()
        self._http_client: Optional[httpx.Client] = None

    @staticmethod
    def _bucket() -> str:
        return (os.getenv("DASHBOARD_GCS_BUCKET", "") or os.getenv("FINANCE_GCS_BUCKET", "")).strip()

    @staticmethod
    def _object_name() -> str:
        return os.getenv("DASHBOARD_GCS_GOALS_OBJECT", DEFAULT_OBJECT_NAME).strip() or DEFAULT_OBJECT_NAME

    def load(self) -> GoalsDocument:
        if self._bucket():
            return self._read_gcs()[0]
        return self._read_local()

    def save_goal(self, change: GoalChange) -> GoalsDocument:
        """Grava a meta aplicando concorrência otimista; DSH-003 em conflito, DSH-005 em falha de I/O."""
        if self._bucket():
            return self._save_gcs(change)
        if os.getenv("ENVIRONMENT", "").lower() == "production":
            # Sem bucket em produção o arquivo local seria perdido no scale-to-zero: falha explícita (DSH-005).
            logger.error("DASHBOARD_GCS_BUCKET ausente em produção: meta não gravada.")
            raise GoalStoreUnavailableError()
        return self._save_local(change)

    # ---------------- local (dev) ----------------
    def _read_local(self) -> GoalsDocument:
        if not self._local_path.exists():
            return GoalsDocument()
        try:
            return _payload_to_document(json.loads(self._local_path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.error("Falha ao ler metas locais: %s", type(exc).__name__)
            raise GoalStoreUnavailableError() from None

    def _save_local(self, change: GoalChange) -> GoalsDocument:
        with self._local_lock:
            updated = _apply_change(self._read_local(), change)
            try:
                self._local_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self._local_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(_document_to_payload(updated), ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(self._local_path)
            except OSError as exc:
                logger.error("Falha ao gravar metas locais: %s", type(exc).__name__)
                raise GoalStoreUnavailableError() from None
            return updated

    # ---------------- GCS ----------------
    def _client(self, timeout: float) -> httpx.Client:
        with self._client_lock:
            if self._http_client is None or self._http_client.is_closed:
                kwargs: dict = {"timeout": httpx.Timeout(timeout)}
                if self._transport is not None:
                    kwargs["transport"] = self._transport
                self._http_client = httpx.Client(**kwargs)
            return self._http_client

    def _access_token(self) -> str:
        token = get_gcs_access_token(timeout=TOKEN_TIMEOUT_SECONDS, transport=self._transport)
        if not token:
            logger.error("Falha ao obter token do GCS.")
            raise GoalStoreUnavailableError()
        return token

    def _read_gcs(self) -> Tuple[GoalsDocument, int]:
        url = f"https://storage.googleapis.com/storage/v1/b/{quote(self._bucket(), safe='')}/o/{quote(self._object_name(), safe='')}?alt=media"
        try:
            client = self._client(READ_TIMEOUT_SECONDS)
            resp = client.get(
                url,
                headers={"Authorization": f"Bearer {self._access_token()}"},
                timeout=READ_TIMEOUT_SECONDS,
            )
        except GoalStoreUnavailableError:
            raise
        except Exception as exc:
            logger.error("Falha ao ler metas no GCS: %s", type(exc).__name__)
            raise GoalStoreUnavailableError() from None
        if resp.status_code == HTTP_NOT_FOUND:
            return GoalsDocument(), NO_GENERATION
        if resp.status_code != 200:
            logger.error("Leitura de metas no GCS respondeu HTTP %s", resp.status_code)
            raise GoalStoreUnavailableError()
        try:
            return _payload_to_document(resp.json()), int(resp.headers.get("x-goog-generation", NO_GENERATION))
        except (ValueError, KeyError, TypeError):
            raise GoalStoreUnavailableError() from None

    def _save_gcs(self, change: GoalChange) -> GoalsDocument:
        current, generation = self._read_gcs()
        updated = _apply_change(current, change)
        bucket, name = quote(self._bucket(), safe=""), quote(self._object_name(), safe="")
        url = (
            f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o"
            f"?uploadType=media&name={name}&ifGenerationMatch={generation}"
        )
        headers = {"Authorization": f"Bearer {self._access_token()}", "Content-Type": "application/json"}
        body = json.dumps(_document_to_payload(updated), ensure_ascii=False).encode("utf-8")
        try:
            client = self._client(WRITE_TIMEOUT_SECONDS)
            resp = client.post(url, headers=headers, content=body, timeout=WRITE_TIMEOUT_SECONDS)
        except GoalStoreUnavailableError:
            raise
        except Exception as exc:
            logger.error("Falha ao gravar metas no GCS: %s", type(exc).__name__)
            raise GoalStoreUnavailableError() from None
        if resp.status_code == HTTP_PRECONDITION_FAILED:
            raise GoalVersionConflictError()
        if resp.status_code not in HTTP_OK:
            logger.error("Gravação de metas no GCS respondeu HTTP %s", resp.status_code)
            raise GoalStoreUnavailableError()
        return updated
