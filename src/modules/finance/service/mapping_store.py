"""
Persistência do de-para financeiro (base versionada + overlay em GCS ou arquivo local).
Usa apenas `httpx` (já em requirements.txt) para leitura/escrita no GCS JSON API (ADR-009 D2).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

import httpx

from src.modules.finance.domain.account_mapping import (
    ClassificationRule,
    MappingCatalog,
    build_mapping_key,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_PATH = Path(__file__).resolve().parent.parent / "config" / "finance_mapping.json"
DEFAULT_LOCAL_OVERLAY_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "outputs" / "finance_mapping_overlay.json"
GCS_METADATA_TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"


class FinanceMappingStore:
    """Carrega o de-para base do repositório e mescla com aprovações salvas em GCS (ou local em dev)."""

    def __init__(
        self,
        base_path: Optional[Path] = None,
        local_overlay_path: Optional[Path] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._base_path = base_path or DEFAULT_BASE_PATH
        self._local_overlay_path = local_overlay_path or DEFAULT_LOCAL_OVERLAY_PATH
        self._transport = transport

    def load_catalog(self) -> MappingCatalog:
        base_rules = self._read_rules_file(self._base_path, default_origin="YAML")
        overlay_rules = self._load_overlay()
        return MappingCatalog.from_layers(base_rules, overlay_rules)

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

        bucket = os.getenv("FINANCE_GCS_BUCKET", "").strip()
        if bucket:
            obj_name = os.getenv("FINANCE_GCS_MAPPING_OBJECT", "finance/finance_mapping_overlay.json").strip()
            if self._write_gcs_json(bucket, obj_name, payload):
                return "gcs"

        self._local_overlay_path.parent.mkdir(parents=True, exist_ok=True)
        self._local_overlay_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return "local"

    def _load_overlay(self) -> Dict[str, ClassificationRule]:
        bucket = os.getenv("FINANCE_GCS_BUCKET", "").strip()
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

    def _get_gcp_access_token(self) -> Optional[str]:
        env_token = os.getenv("GCS_ACCESS_TOKEN", "").strip()
        if env_token:
            return env_token
        kwargs = {"timeout": httpx.Timeout(3.0)}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        try:
            with httpx.Client(**kwargs) as client:
                resp = client.get(GCS_METADATA_TOKEN_URL, headers={"Metadata-Flavor": "Google"})
                if resp.status_code == 200:
                    return str(resp.json().get("access_token", "")).strip() or None
        except Exception:
            return None
        return None

    def _read_gcs_json(self, bucket: str, obj_name: str) -> Optional[dict]:
        token = self._get_gcp_access_token()
        if not token:
            return None
        url = f"https://storage.googleapis.com/storage/v1/b/{quote(bucket, safe='')}/o/{quote(obj_name, safe='')}?alt=media"
        kwargs = {"timeout": httpx.Timeout(5.0)}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        try:
            with httpx.Client(**kwargs) as client:
                resp = client.get(url, headers={"Authorization": f"Bearer {token}"})
                if resp.status_code == 200:
                    return resp.json()
        except Exception as exc:
            logger.warning("Falha ao ler overlay financeiro no GCS: %s", type(exc).__name__)
        return None

    def _write_gcs_json(self, bucket: str, obj_name: str, payload: dict) -> bool:
        token = self._get_gcp_access_token()
        if not token:
            return False
        url = f"https://storage.googleapis.com/upload/storage/v1/b/{quote(bucket, safe='')}/o?uploadType=media&name={quote(obj_name, safe='')}"
        kwargs = {"timeout": httpx.Timeout(8.0)}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        try:
            with httpx.Client(**kwargs) as client:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                    content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                )
                return resp.status_code in (200, 201)
        except Exception as exc:
            logger.warning("Falha ao gravar overlay financeiro no GCS: %s", type(exc).__name__)
            return False
