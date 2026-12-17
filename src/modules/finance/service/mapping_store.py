"""
Persistência do de-para financeiro (base versionada + overlay em GCS ou arquivo local).
Usa apenas `httpx` (já em requirements.txt) para leitura/escrita no GCS JSON API (ADR-009 D2).
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

import httpx

from src.core.shared_data import get_gcs_access_token
from src.modules.finance.domain.account_mapping import (
    ClassificationRule,
    MappingCatalog,
    build_mapping_key,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_PATH = Path(__file__).resolve().parent.parent / "config" / "finance_mapping.json"
DEFAULT_LOCAL_OVERLAY_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "outputs" / "finance_mapping_overlay.json"
DEFAULT_GCS_AI_CACHE_OBJECT = "finance/finance_ai_suggestions_cache.json"
CATALOG_CACHE_TTL_SECONDS = 600.0  # 10 minutos


class FinanceMappingStore:
    """Carrega o de-para base do repositório e mescla com aprovações salvas em GCS (ou local em dev)."""

    def __init__(
        self,
        base_path: Optional[Path] = None,
        local_overlay_path: Optional[Path] = None,
        transport: Optional[httpx.BaseTransport] = None,
        cache_ttl_seconds: float = CATALOG_CACHE_TTL_SECONDS,
    ) -> None:
        self._base_path = base_path or DEFAULT_BASE_PATH
        self._local_overlay_path = local_overlay_path or DEFAULT_LOCAL_OVERLAY_PATH
        self._transport = transport
        self._cache_ttl_seconds = float(cache_ttl_seconds)
        self._cache_lock = threading.Lock()
        self._cached_catalog: Optional[Tuple[MappingCatalog, float]] = None
        self._client_lock = threading.Lock()
        self._http_client: Optional[httpx.Client] = None

    def invalidate_cache(self) -> None:
        """Invalida o cache em memória do catálogo de mapeamento."""
        with self._cache_lock:
            self._cached_catalog = None

    def load_catalog(self) -> MappingCatalog:
        now = time.monotonic()
        with self._cache_lock:
            if self._cached_catalog is not None:
                catalog, expires_at = self._cached_catalog
                if now < expires_at:
                    return catalog

        with self._cache_lock:
            now = time.monotonic()
            if self._cached_catalog is not None:
                catalog, expires_at = self._cached_catalog
                if now < expires_at:
                    return catalog
            base_rules = self._read_rules_file(self._base_path, default_origin="YAML")
            overlay_rules = self._load_overlay()
            catalog = MappingCatalog.from_layers(base_rules, overlay_rules)
            self._cached_catalog = (catalog, time.monotonic() + self._cache_ttl_seconds)
            return catalog

    @staticmethod
    def _resolve_bucket() -> str:
        for env_var in ("FINANCE_GCS_BUCKET", "DASHBOARD_GCS_BUCKET"):
            val = os.getenv(env_var, "").strip()
            if val:
                return val
        return ""

    def save_approvals(self, new_rules: List[ClassificationRule]) -> str:
        overlay = self._load_overlay()
        for rule in new_rules:
            overlay[rule.key] = ClassificationRule(
                fonte=rule.fonte.upper(),
                codigo=int(rule.codigo),
                grupo_dfc=rule.grupo_dfc,
                linha_dre=rule.linha_dre,
                grupo_balanco=rule.grupo_balanco,
                origem="GCS_APROVADO",
            )

        payload = {
            "version": "1.0.0",
            "rules": [
                {
                    "fonte": r.fonte,
                    "codigo": r.codigo,
                    "grupoDfc": r.grupo_dfc,
                    "linhaDre": r.linha_dre,
                    "grupoBalanco": r.grupo_balanco,
                    "origem": r.origem,
                }
                for r in overlay.values()
            ],
        }

        bucket = self._resolve_bucket()
        if bucket:
            obj_name = os.getenv("FINANCE_GCS_MAPPING_OBJECT", "finance/finance_mapping_overlay.json").strip()
            if self._write_gcs_json(bucket, obj_name, payload):
                self.invalidate_cache()
                return "gcs"

        self._local_overlay_path.parent.mkdir(parents=True, exist_ok=True)
        self._local_overlay_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.invalidate_cache()
        return "local"

    def _local_ai_cache_path(self) -> Path:
        return self._local_overlay_path.parent / "finance_ai_suggestions_cache.json"

    def load_ai_suggestions_cache(self) -> dict:
        """Carrega o cache persistente de sugestões da IA (GCS ou arquivo local). Nunca lança erro."""
        bucket = self._resolve_bucket()
        if bucket:
            obj_name = os.getenv("FINANCE_GCS_AI_CACHE_OBJECT", DEFAULT_GCS_AI_CACHE_OBJECT).strip()
            data = self._read_gcs_json(bucket, obj_name)
            if isinstance(data, dict):
                return data
        cache_path = self._local_ai_cache_path()
        if not cache_path.exists():
            return {}
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Falha ao ler cache local de sugestões IA: %s", type(exc).__name__)
            return {}

    def save_ai_suggestions_cache(self, payload: dict) -> str:
        """Persiste o cache de sugestões da IA (GCS se configurado, senão local). Best-effort."""
        bucket = self._resolve_bucket()
        if bucket:
            obj_name = os.getenv("FINANCE_GCS_AI_CACHE_OBJECT", DEFAULT_GCS_AI_CACHE_OBJECT).strip()
            if self._write_gcs_json(bucket, obj_name, payload):
                return "gcs"
        try:
            cache_path = self._local_ai_cache_path()
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return "local"
        except Exception as exc:
            logger.warning("Falha ao salvar cache local de sugestões IA: %s", type(exc).__name__)
            return "none"

    def remove_ai_suggestions(self, keys: List[str]) -> None:
        """Remove chaves já aprovadas do cache persistente de sugestões da IA."""
        if not keys:
            return
        cache = self.load_ai_suggestions_cache()
        items = cache.get("items")
        if not isinstance(items, dict):
            return
        removed = False
        for key in keys:
            if key in items:
                del items[key]
                removed = True
        if removed:
            self.save_ai_suggestions_cache(cache)

    def _load_overlay(self) -> Dict[str, ClassificationRule]:
        bucket = self._resolve_bucket()
        if bucket:
            obj_name = os.getenv("FINANCE_GCS_MAPPING_OBJECT", "finance/finance_mapping_overlay.json").strip()
            data = self._read_gcs_json(bucket, obj_name)
            if data is not None:
                return self._parse_rules_payload(data, default_origin="GCS_APROVADO")
        return self._read_rules_file(self._local_overlay_path, default_origin="GCS_APROVADO")

    @staticmethod
    def _read_rules_file(path: Path, default_origin: str) -> Dict[str, ClassificationRule]:
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return FinanceMappingStore._parse_rules_payload(data, default_origin=default_origin)
        except Exception as exc:
            logger.warning("Falha ao ler arquivo de de-para financeiro (%s): %s", path.name, type(exc).__name__)
            return {}

    @staticmethod
    def _parse_rules_payload(data: dict, default_origin: str) -> Dict[str, ClassificationRule]:
        rules: Dict[str, ClassificationRule] = {}
        for item in data.get("rules", []):
            fonte = str(item.get("fonte", "")).upper()
            codigo = int(item.get("codigo", 0))
            if not fonte:
                continue
            rule = ClassificationRule(
                fonte=fonte,
                codigo=codigo,
                grupo_dfc=str(item.get("grupoDfc", "NAO_CLASSIFICADO")),
                linha_dre=str(item.get("linhaDre", "nao_classificadas")),
                grupo_balanco=str(item.get("grupoBalanco", "nao_classificado")),
                origem=str(item.get("origem", default_origin)),
            )
            rules[build_mapping_key(fonte, codigo)] = rule
        return rules

    def _get_client(self, timeout: float = 5.0) -> httpx.Client:
        with self._client_lock:
            if self._http_client is None or self._http_client.is_closed:
                kwargs: dict = {"timeout": httpx.Timeout(timeout)}
                if self._transport is not None:
                    kwargs["transport"] = self._transport
                self._http_client = httpx.Client(**kwargs)
            return self._http_client

    def _get_gcp_access_token(self) -> Optional[str]:
        return get_gcs_access_token(timeout=3.0, transport=self._transport)

    def _read_gcs_json(self, bucket: str, obj_name: str) -> Optional[dict]:
        token = self._get_gcp_access_token()
        if not token:
            return None
        url = f"https://storage.googleapis.com/storage/v1/b/{quote(bucket, safe='')}/o/{quote(obj_name, safe='')}?alt=media"
        try:
            resp = self._get_client(5.0).get(url, headers={"Authorization": f"Bearer {token}"}, timeout=5.0)
            if resp.status_code == 200:
                return resp.json()
        except Exception as exc:
            logger.warning("Falha ao ler objeto financeiro no GCS (%s): %s", obj_name, type(exc).__name__)
        return None

    def _write_gcs_json(self, bucket: str, obj_name: str, payload: dict) -> bool:
        token = self._get_gcp_access_token()
        if not token:
            return False
        url = f"https://storage.googleapis.com/upload/storage/v1/b/{quote(bucket, safe='')}/o?uploadType=media&name={quote(obj_name, safe='')}"
        try:
            resp = self._get_client(8.0).post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                timeout=8.0,
            )
            return resp.status_code in (200, 201)
        except Exception as exc:
            logger.warning("Falha ao gravar objeto financeiro no GCS (%s): %s", obj_name, type(exc).__name__)
            return False
