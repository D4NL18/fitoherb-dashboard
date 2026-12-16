"""
Rota interna `POST /internal/v1/cache/warm-snapshots` para pré-aquecimento agendado
(Cloud Scheduler via token OIDC) dos snapshots analíticos L2 no GCS.

Protegida pelo mesmo verificador OIDC de `trend_insights/api/internal_router.py`
(ADR-009 DA-06): todas as falhas de credencial retornam 401 genérico sem vazar causa
e falhas por módulo nunca expõem stacktraces na resposta HTTP.
"""
from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from src.modules.trend_insights.config import SchedulerAuthSettings
from src.modules.trend_insights.domain.scheduler_identity import is_authorized_invoker

logger = logging.getLogger(__name__)

BEARER_PREFIX = "bearer "
DEFAULT_WARMUP_MODULES = ("active_catalog", "dashboard", "finance")
WARMUP_CONTRACT_VERSION = "1.0.0"


class OidcVerifier(Protocol):
    def verify(self, token: str, audience: str) -> Mapping[str, Any]: ...


def get_oidc_verifier() -> OidcVerifier:
    """Dependência substituível nos testes; implementação Google OIDC compartilhada com `trend_insights`."""
    from src.modules.trend_insights.auth.oidc_verifier import shared_verifier

    return shared_verifier()


def require_warmup_scheduler_identity(
    authorization: Optional[str] = Header(default=None),
    verifier: OidcVerifier = Depends(get_oidc_verifier),
) -> None:
    """Valida token OIDC Bearer do Cloud Scheduler (mesmo padrão de `trend_insights`)."""
    settings = SchedulerAuthSettings.from_env(os.environ)
    if not settings.is_configured or not authorization or not authorization.lower().startswith(BEARER_PREFIX):
        raise HTTPException(
            status_code=401,
            detail={"code": "WARM-401", "message": "Credencial OIDC ausente ou inválida."},
        )
    try:
        claims = verifier.verify(authorization[len(BEARER_PREFIX):].strip(), settings.audience)
    except Exception:
        raise HTTPException(
            status_code=401,
            detail={"code": "WARM-401", "message": "Credencial OIDC ausente ou inválida."},
        ) from None
    if not is_authorized_invoker(claims, settings.audience, settings.invoker_email):
        raise HTTPException(
            status_code=401,
            detail={"code": "WARM-401", "message": "Credencial OIDC ausente ou inválida."},
        )


def _warm_active_catalog() -> Dict[str, Any]:
    from src.core.shared_data import get_shared_active_catalog

    df = get_shared_active_catalog(force_refresh=True)
    return {"rows": int(len(df)) if hasattr(df, "__len__") else 0}


def _warm_dashboard() -> Dict[str, Any]:
    from src.modules.dashboard.api.router import get_dashboard_service

    service = get_dashboard_service()
    snapshots = getattr(service._data, "_snapshots", None)
    if snapshots is None:
        return {"skipped": True, "reason": "snapshot_store_unavailable"}
    snap = snapshots.refresh_and_persist()
    return {
        "loaded": snap is not None,
        "rows": int(snap.row_count()) if snap is not None else 0,
    }


def _warm_finance() -> Dict[str, Any]:
    from src.modules.finance.api.router import get_finance_service

    service = get_finance_service()
    return service.warm_summary_snapshot()


def get_warmup_runners() -> Dict[str, Callable[[], Dict[str, Any]]]:
    """Mapa substituível nos testes com os executores de aquecimento por módulo."""
    return {
        "active_catalog": _warm_active_catalog,
        "dashboard": _warm_dashboard,
        "finance": _warm_finance,
    }


warmup_router = APIRouter(prefix="/internal/v1", tags=["Interno"])


@warmup_router.post(
    "/cache/warm-snapshots",
    summary="Pré-aquece snapshots L2 no GCS (Cloud Scheduler, OIDC)",
)
def warm_snapshots(
    modules: Optional[str] = Query(
        default=None,
        description="Lista separada por vírgula de módulos a aquecer (padrão: active_catalog,dashboard,finance).",
    ),
    _identity: None = Depends(require_warmup_scheduler_identity),
    runners: Dict[str, Callable[[], Dict[str, Any]]] = Depends(get_warmup_runners),
) -> Dict[str, Any]:
    requested: List[str] = (
        [m.strip().lower() for m in modules.split(",") if m.strip()]
        if modules
        else list(DEFAULT_WARMUP_MODULES)
    )

    total_start = time.monotonic()
    results: Dict[str, Dict[str, Any]] = {}
    for mod in requested:
        runner = runners.get(mod)
        if runner is None:
            results[mod] = {"status": "unknown", "durationMs": 0.0}
            continue
        mod_start = time.monotonic()
        try:
            details = runner() or {}
            results[mod] = {
                "status": "ok",
                "durationMs": round((time.monotonic() - mod_start) * 1000.0, 2),
                "details": details,
            }
        except Exception as exc:
            logger.warning("Falha no warmup do módulo %s: %s", mod, type(exc).__name__)
            results[mod] = {
                "status": "error",
                "durationMs": round((time.monotonic() - mod_start) * 1000.0, 2),
                "errorType": type(exc).__name__,
            }

    total_ms = round((time.monotonic() - total_start) * 1000.0, 2)
    return {
        "data": {
            "modules": results,
            "totalDurationMs": total_ms,
        },
        "meta": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": WARMUP_CONTRACT_VERSION,
        },
    }
