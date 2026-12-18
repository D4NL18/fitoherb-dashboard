"""
API RESTful FastAPI para a Plataforma Fitoherb AI Suite.
Atua como ponto de entrada corporativo e orquestrador de microsserviços/módulos DDD.
Fitoherb Nordeste Distribuidora.
"""
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

# Carrega .env da raiz do repositório
_env_path = Path(__file__).resolve().parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)
else:
    load_dotenv()

logger = logging.getLogger(__name__)

from src.core.auth import AuthASGIMiddleware
from src.core.cors import cors_origins_from_env
from src.core.database import close_db_pool
from src.core.warmup_router import warmup_router
from src.modules.analytics.api.error_handlers import register_analytics_error_handlers
from src.modules.analytics.api.router import analytics_router
from src.modules.dashboard.api.router import dashboard_router
from src.modules.finance.api.error_handlers import register_finance_error_handlers
from src.modules.finance.api.router import finance_router
from src.modules.inventory.api.router import inventory_router
from src.modules.pricing.api.router import pricing_router
from src.modules.sales_trend.api.router import sales_trend_router
from src.modules.seller.api.router import seller_router
from src.modules.seller_report.api.router import seller_report_router
from src.modules.trend_insights.api.internal_router import internal_router
from src.modules.trend_insights.api.router import insights_router
from src.modules.pricing.api.schemas import (
    AutoTuneData,
    AutoTuneRequest,
    AutoTuneResponse,
    OptimalParams,
    PricingRequest,
    PricingSummary,
    ProductPreview,
)
from src.modules.pricing.service.pricing_service import (
    _DATA_CACHE,
    execute_pricing_computation,
    get_cached_base_data,
    get_cached_etl_data,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida enxuto: sem pré-aquecimento pesado no boot (Pricing é sob demanda / Cloud Scheduler)."""
    yield
    close_db_pool()


app = FastAPI(
    title="Fitoherb AI Suite API",
    description="Plataforma Integrada de Serviços de Inteligência Artificial para a Fitoherb Nordeste",
    version="1.3.0",
    lifespan=lifespan
)

# Compressão GZip para payloads JSON pesados e assets estáticos (minimum_size=500 bytes)
app.add_middleware(GZipMiddleware, minimum_size=500)

# Autenticação (ativa só em produção ou com AUTH_REQUIRED): sessão do hub, só ADMIN (ADR-012); Basic só com AUTH_MODE=basic
app.add_middleware(AuthASGIMiddleware)

# CORS só para a allowlist de CORS_ORIGINS (ADR-012, S-05). O SPA é servido na mesma origem e o `ng serve`
# usa proxy, então a lista vazia é o padrão. Configuração inválida derruba a inicialização.
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins_from_env(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["WWW-Authenticate"],
)

# Registro Modular de Roteadores (DDD)
app.include_router(pricing_router, prefix="/api/v1")
app.include_router(inventory_router, prefix="/api/v1")
# Analytics Comercial (ADR-002): carga preguiçosa na primeira requisição, sem pré-aquecimento no lifespan.
app.include_router(analytics_router, prefix="/api/v1")
register_analytics_error_handlers(app)
# Tendência de Vendas (ADR-003)
app.include_router(sales_trend_router, prefix="/api/v1")
# Financeiro Gerencial (ADR-009)
app.include_router(finance_router, prefix="/api/v1")
register_finance_error_handlers(app)
# Dashboard de Vendas (ADR-011): tela inicial; erros DSH-00X tratados pela classe de rota do módulo
app.include_router(dashboard_router, prefix="/api/v1")
# Área do Vendedor (/api/v1/seller/*): acesso ADMIN + GERENTE + VENDEDOR com isolamento anti-IDOR
app.include_router(seller_router, prefix="/api/v1")
# Dashboard Mensal de Vendedores (/api/v1/seller/monthly-dashboard/*): acesso ADMIN + GERENTE
app.include_router(seller_report_router, prefix="/api/v1")
# Diagnóstico de motivos da Tendência com IA (F7, ADR-009)
app.include_router(insights_router, prefix="/api/v1")
# Rota de maquina do Cloud Scheduler (OIDC, isenta da autenticacao so neste metodo e caminho): ADR-009 DA-06.
app.include_router(internal_router)
# Rota de maquina do Cloud Scheduler para pré-aquecimento dos snapshots L2 no GCS (OIDC)
app.include_router(warmup_router)


# Montagem do Frontend Angular compilado para Produção (P-033)
_dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist" / "frontend" / "browser"
if _dist_dir.exists():
    from starlette.exceptions import HTTPException as StarletteHTTPException
    from fastapi.responses import FileResponse, Response

    # Monta arquivos estáticos mantendo suporte a SPA
    app.mount("/static", StaticFiles(directory=str(_dist_dir)), name="static_assets")

    @app.exception_handler(404)
    async def custom_404_handler(request, exc):
        # Se for uma rota de API que não existe, retorna JSON 404
        if request.url.path.startswith("/api"):
            return Response(content='{"detail":"Not Found"}', status_code=404, media_type="application/json")
        # Para qualquer rota do frontend (ex: /pricing, /inventory), serve o index.html da SPA
        index_file = _dist_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return Response(content="Not Found", status_code=404)

    # Rota raiz e montagem de arquivos estáticos na raiz com html=True
    app.mount("/", StaticFiles(directory=str(_dist_dir), html=True), name="static")



__all__ = [
    "app",
    "get_cached_base_data",
    "get_cached_etl_data",
    "execute_pricing_computation",
    "_DATA_CACHE",
    "PricingRequest",
    "ProductPreview",
    "PricingSummary",
    "AutoTuneRequest",
    "OptimalParams",
]
