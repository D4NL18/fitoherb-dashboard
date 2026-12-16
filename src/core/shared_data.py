"""
Camada compartilhada de dados, cache Single-Flight (L1 RAM), Snapshots comprimidos no GCS (L2)
e cache de token OAuth do Metadata Server do Cloud Run.

Compartilhado entre Dashboard, Finance, Pricing, Inventory, Analytics e Sales Trend.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import quote

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

GCS_METADATA_TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)
GCS_TOKEN_TTL_SECONDS = 3000.0  # 50 min (tokens GCP expiram em 60 min)

# Cache global de token OAuth do Metadata Server
_TOKEN_LOCK = threading.Lock()
_TOKEN_CACHE: Tuple[Optional[str], float] = (None, 0.0)
_METADATA_CLIENT_LOCK = threading.Lock()
_METADATA_CLIENT: Optional[httpx.Client] = None


def _get_shared_metadata_client(timeout: float) -> httpx.Client:
    global _METADATA_CLIENT
    with _METADATA_CLIENT_LOCK:
        if _METADATA_CLIENT is None or _METADATA_CLIENT.is_closed:
            _METADATA_CLIENT = httpx.Client(timeout=httpx.Timeout(timeout))
        return _METADATA_CLIENT


def get_gcs_access_token(
    timeout: float = 3.0,
    *,
    transport: Optional[httpx.BaseTransport] = None,
) -> Optional[str]:
    """
    Retorna o access token OAuth do Cloud Run Metadata Server com cache em memória (TTL 50 min).
    Respeita `GCS_ACCESS_TOKEN` de variável de ambiente quando definido (dev/testes).
    """
    env_token = os.getenv("GCS_ACCESS_TOKEN", "").strip()
    if env_token:
        return env_token

    now = time.monotonic()
    if transport is None:
        token, expires_at = _TOKEN_CACHE
        if token and now < expires_at:
            return token

    with _TOKEN_LOCK:
        now = time.monotonic()
        if transport is None:
            token, expires_at = _TOKEN_CACHE
            if token and now < expires_at:
                return token

        try:
            if transport is not None:
                with httpx.Client(timeout=httpx.Timeout(timeout), transport=transport) as client:
                    resp = client.get(GCS_METADATA_TOKEN_URL, headers={"Metadata-Flavor": "Google"})
            else:
                client = _get_shared_metadata_client(timeout)
                resp = client.get(
                    GCS_METADATA_TOKEN_URL,
                    headers={"Metadata-Flavor": "Google"},
                    timeout=timeout,
                )
            if resp.status_code == 200:
                new_token = str(resp.json().get("access_token", "")).strip()
                if new_token:
                    if transport is None:
                        _set_token_cache(new_token, time.monotonic() + GCS_TOKEN_TTL_SECONDS)
                    return new_token
        except Exception as exc:
            logger.debug("Falha ao obter token do Metadata Server: %s", type(exc).__name__)
    return None


def _set_token_cache(token: Optional[str], expires_at: float) -> None:
    global _TOKEN_CACHE
    _TOKEN_CACHE = (token, expires_at)


class GcsSnapshotStore:
    """
    Leitura e escrita leve de snapshots JSON comprimidos (`.json.gz`) no Google Cloud Storage.
    É no-op seguro (retorna None/False sem erro) quando nenhum bucket GCS está configurado em env.
    """

    def __init__(
        self,
        bucket: Optional[str] = None,
        *,
        transport: Optional[httpx.BaseTransport] = None,
        timeout: float = 8.0,
    ) -> None:
        self._explicit_bucket = bucket
        self._transport = transport
        self._timeout = timeout
        self._client_lock = threading.Lock()
        self._client: Optional[httpx.Client] = None

    def _resolve_bucket(self) -> str:
        if self._explicit_bucket is not None:
            return self._explicit_bucket.strip()
        for env_var in ("SNAPSHOT_GCS_BUCKET", "DASHBOARD_GCS_BUCKET", "FINANCE_GCS_BUCKET"):
            val = os.getenv(env_var, "").strip()
            if val:
                return val
        return ""

    @property
    def is_configured(self) -> bool:
        return bool(self._resolve_bucket())

    def _get_client(self) -> httpx.Client:
        with self._client_lock:
            if self._client is None or self._client.is_closed:
                kwargs: Dict[str, Any] = {"timeout": httpx.Timeout(self._timeout)}
                if self._transport is not None:
                    kwargs["transport"] = self._transport
                self._client = httpx.Client(**kwargs)
            return self._client

    def read_json_gz(self, blob_name: str, max_age_seconds: float = 86400.0) -> Optional[dict]:
        """Lê e descomprime um snapshot `.json.gz` do GCS; retorna None se ausente, expirado ou em erro."""
        bucket = self._resolve_bucket()
        if not bucket:
            return None

        token = get_gcs_access_token(transport=self._transport)
        if not token:
            return None

        url = (
            f"https://storage.googleapis.com/storage/v1/b/{quote(bucket, safe='')}"
            f"/o/{quote(blob_name, safe='')}?alt=media"
        )
        try:
            resp = self._get_client().get(
                url,
                headers={"Authorization": f"Bearer {token}"},
                timeout=self._timeout,
            )
            if resp.status_code != 200:
                return None
            raw_bytes = resp.content
            try:
                text = gzip.decompress(raw_bytes).decode("utf-8")
            except (OSError, gzip.BadGzipFile):
                text = raw_bytes.decode("utf-8")
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                return None

            if "written_at" in parsed and "payload" in parsed:
                written_at = float(parsed["written_at"])
                if max_age_seconds >= 0 and (time.time() - written_at) > max_age_seconds:
                    return None
                payload = parsed["payload"]
                return payload if isinstance(payload, dict) else None
            return parsed
        except Exception as exc:
            logger.warning("GcsSnapshotStore.read_json_gz falhou (%s): %s", blob_name, type(exc).__name__)
            return None

    def write_json_gz(self, blob_name: str, payload: dict) -> bool:
        """Comprime (gzip) e grava um snapshot JSON no GCS; retorna False sem lançar erro em falhas."""
        bucket = self._resolve_bucket()
        if not bucket:
            return False

        token = get_gcs_access_token(transport=self._transport)
        if not token:
            return False

        url = (
            f"https://storage.googleapis.com/upload/storage/v1/b/{quote(bucket, safe='')}/o"
            f"?uploadType=media&name={quote(blob_name, safe='')}"
        )
        try:
            envelope = {"written_at": time.time(), "payload": payload}
            raw_json = json.dumps(envelope, ensure_ascii=False, default=str).encode("utf-8")
            gz_bytes = gzip.compress(raw_json, compresslevel=6)
            resp = self._get_client().post(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/gzip",
                },
                content=gz_bytes,
                timeout=self._timeout,
            )
            return resp.status_code in (200, 201)
        except Exception as exc:
            logger.warning("GcsSnapshotStore.write_json_gz falhou (%s): %s", blob_name, type(exc).__name__)
            return False


_DEFAULT_SNAPSHOT_STORE = GcsSnapshotStore()


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


class _SharedSingleFlight:
    """Cache em memória thread-safe com trava de voo único por chave."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._entries: Dict[str, _CacheEntry] = {}
        self._key_locks: Dict[str, threading.Lock] = {}

    def _lock_for(self, key: str) -> threading.Lock:
        with self._guard:
            lock = self._key_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._key_locks[key] = lock
            return lock

    def get_or_load(
        self,
        key: str,
        ttl_seconds: float,
        loader: Callable[[], Any],
        *,
        force_refresh: bool = False,
    ) -> Any:
        now = time.monotonic()
        if not force_refresh:
            with self._guard:
                entry = self._entries.get(key)
                if entry is not None and now < entry.expires_at:
                    return entry.value

        with self._lock_for(key):
            now = time.monotonic()
            if not force_refresh:
                with self._guard:
                    entry = self._entries.get(key)
                    if entry is not None and now < entry.expires_at:
                        return entry.value

            value = loader()
            with self._guard:
                self._entries[key] = _CacheEntry(value=value, expires_at=time.monotonic() + ttl_seconds)
            return value

    def clear(self) -> None:
        with self._guard:
            self._entries.clear()


_SHARED_CACHE = _SharedSingleFlight()


def _serialize_for_gcs(value: Any) -> Optional[dict]:
    if isinstance(value, pd.DataFrame):
        return {
            "_kind": "dataframe",
            "columns": list(value.columns),
            "records": value.to_dict(orient="records"),
        }
    if isinstance(value, (dict, list)):
        return {"_kind": "json", "data": value}
    return None


def _deserialize_from_gcs(payload: dict) -> Any:
    kind = payload.get("_kind")
    if kind == "dataframe":
        columns = payload.get("columns") or []
        records = payload.get("records") or []
        return pd.DataFrame(records, columns=columns)
    if kind == "json":
        return payload.get("data")
    return payload


def _persist_gcs_async(blob_name: str, value: Any, *, sync: bool = False) -> None:
    if not _DEFAULT_SNAPSHOT_STORE.is_configured:
        return
    serialized = _serialize_for_gcs(value)
    if serialized is None:
        return
    if sync:
        _DEFAULT_SNAPSHOT_STORE.write_json_gz(blob_name, serialized)
        return
    threading.Thread(
        target=_DEFAULT_SNAPSHOT_STORE.write_json_gz,
        args=(blob_name, serialized),
        name=f"gcs-snap-{blob_name}",
        daemon=True,
    ).start()


def _default_active_catalog_fetcher() -> pd.DataFrame:
    from src.core.database import fetch_products_from_database

    return fetch_products_from_database()


def get_shared_active_catalog(
    fetcher: Optional[Callable[[], Any]] = None,
    *,
    ttl_seconds: float = 1800.0,
    force_refresh: bool = False,
) -> Any:
    """
    Cache Single-Flight compartilhado do Catálogo Ativo (`ACTIVE_CATALOG_FILTER_SQL`).
    L1 RAM -> L2 GCS (`snapshots/active_catalog.json.gz`) -> L3 SQL (`fetcher`).
    """
    blob_name = "snapshots/active_catalog.json.gz"
    resolved_fetcher = fetcher or _default_active_catalog_fetcher

    def _load() -> Any:
        if not force_refresh and _DEFAULT_SNAPSHOT_STORE.is_configured:
            gcs_data = _DEFAULT_SNAPSHOT_STORE.read_json_gz(blob_name, max_age_seconds=ttl_seconds)
            if gcs_data is not None:
                return _deserialize_from_gcs(gcs_data)
        value = resolved_fetcher()
        _persist_gcs_async(blob_name, value, sync=force_refresh)
        return value

    return _SHARED_CACHE.get_or_load(
        "active_catalog",
        ttl_seconds,
        _load,
        force_refresh=force_refresh,
    )


def get_shared_monthly_net_sales(
    cutoff_key: str,
    fetcher: Optional[Callable[[], Any]] = None,
    *,
    ttl_seconds: float = 21600.0,
    force_refresh: bool = False,
) -> Any:
    """
    Cache Single-Flight compartilhado de Vendas Mensais Líquidas por SKU (`cutoff_key`).
    L1 RAM -> L2 GCS (`snapshots/monthly_net_sales_{cutoff_key}.json.gz`) -> L3 SQL (`fetcher`).
    """
    safe_key = str(cutoff_key).strip().replace("/", "_")
    blob_name = f"snapshots/monthly_net_sales_{safe_key}.json.gz"

    def _load() -> Any:
        if not force_refresh and _DEFAULT_SNAPSHOT_STORE.is_configured:
            gcs_data = _DEFAULT_SNAPSHOT_STORE.read_json_gz(blob_name, max_age_seconds=ttl_seconds)
            if gcs_data is not None:
                return _deserialize_from_gcs(gcs_data)
        if fetcher is None:
            raise ValueError(
                f"fetcher é obrigatório quando monthly_net_sales ({safe_key}) não está em cache."
            )
        value = fetcher()
        _persist_gcs_async(blob_name, value, sync=force_refresh)
        return value

    return _SHARED_CACHE.get_or_load(
        f"monthly_net_sales:{safe_key}",
        ttl_seconds,
        _load,
        force_refresh=force_refresh,
    )


def invalidate_shared_data() -> None:
    """Limpa caches compartilhados em memória (L1 e token GCS) para testes ou sync manual."""
    _SHARED_CACHE.clear()
    with _TOKEN_LOCK:
        _set_token_cache(None, 0.0)


__all__ = [
    "GcsSnapshotStore",
    "get_gcs_access_token",
    "get_shared_active_catalog",
    "get_shared_monthly_net_sales",
    "invalidate_shared_data",
]
