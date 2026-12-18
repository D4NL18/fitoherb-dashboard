"""Schemas Pydantic v2 do Dashboard Mensal de Vendedores (envelope `{ data, meta }`)."""
from __future__ import annotations

from typing import Any, Dict, Generic, List, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ReportMeta(BaseModel):
    month: str
    data_source: Optional[Literal["ERP", "SIMULATED"]] = None
    generated_at: str


class ReportEnvelope(BaseModel, Generic[T]):
    data: T
    meta: ReportMeta


# ------------------------------------------------------------------ /suppliers
class SupplierItem(BaseModel):
    codigo: int
    nome: str
    venda_12m: float


class SupplierListData(BaseModel):
    month: str
    suppliers: List[SupplierItem]


# ------------------------------------------------------------------ /calendar
class HolidayItem(BaseModel):
    data: str
    nome: str
    ambito: str


class CalendarData(BaseModel):
    month: str
    dias_uteis: List[str]
    feriados: List[HolidayItem]


# ------------------------------------------------------------------ /generate
class NewClientsGoalInput(BaseModel):
    mes_inicial: int = Field(..., ge=1, le=12)
    quantidade: int = Field(..., ge=0)


class ReportParametersInput(BaseModel):
    janela_carteira_dias: Optional[int] = Field(default=120, ge=1)
    janela_reativacao_dias: Optional[int] = Field(default=120, ge=1)
    meta_positivacao: Optional[float] = Field(default=0.70, gt=0.0, le=1.0)
    corte_pareto: Optional[float] = Field(default=0.85, gt=0.0, le=1.0)


class GenerateReportRequest(BaseModel):
    month: str = Field(..., description="Mês de referência no formato YYYY-MM")
    focus_suppliers: List[str] = Field(default_factory=list, max_length=500)
    business_days: Optional[List[str]] = None
    new_clients_goal: Optional[NewClientsGoalInput] = None
    parameters: Optional[ReportParametersInput] = None
    aliases: Optional[Dict[str, str]] = None


class ParetoItemSchema(BaseModel):
    fornecedor_cod: int
    fornecedor: str
    venda: float
    pct: float
    acumulado: float


class ParetoSchema(BaseModel):
    corte: float
    n_fornecedores: int
    n_para_corte: Optional[int] = None
    itens: List[ParetoItemSchema]


class FocusSupplierSchema(BaseModel):
    fornecedor: str
    positivacao: Optional[int] = None
    unidades: Optional[float] = None
    itens_por_pedido: Optional[float] = None


class RamoMetricsSchema(BaseModel):
    ramo: str
    positivados: int
    faturamento: float
    carteira_ativa: int


class MonthlySeriesSchema(BaseModel):
    ano_anterior: List[Optional[float]]
    ano_atual: List[Optional[float]]


class SellerReportItemSchema(BaseModel):
    cod: int
    nome: str
    has_individual_dashboard: bool
    faturamento: Optional[float] = None
    faturamento_ano_anterior: Optional[float] = None
    meta: Optional[float] = None
    pct_meta: Optional[float] = None
    crescimento_yoy: Optional[float] = None
    projecao: Optional[float] = None
    projecao_acima_da_meta: Optional[bool] = None
    positivados: int
    ticket_medio: Optional[float] = None
    carteira_ativa: int
    pct_positivacao: Optional[float] = None
    novos: int
    novos_no_periodo_meta: int
    meta_novos_acumulada: Optional[int] = None
    novos_faltantes: Optional[int] = None
    reativados: int
    pareto: ParetoSchema
    foco: List[FocusSupplierSchema]
    ramos: List[RamoMetricsSchema]
    serie_mensal: MonthlySeriesSchema


class TeamSummarySchema(BaseModel):
    nome: str
    faturamento: Optional[float] = None
    faturamento_ano_anterior: Optional[float] = None
    venda_direta: float
    venda_direta_ano_anterior: float
    meta: Optional[float] = None
    pct_meta: Optional[float] = None
    crescimento_yoy: Optional[float] = None
    projecao: Optional[float] = None
    projecao_acima_da_meta: Optional[bool] = None
    positivados: int
    ticket_medio: Optional[float] = None
    carteira_ativa: int
    pct_positivacao: Optional[float] = None
    novos: int
    novos_no_periodo_meta: int
    meta_novos_acumulada: Optional[int] = None
    novos_faltantes: Optional[int] = None
    reativados: int
    ramos: List[RamoMetricsSchema]
    serie_mensal: MonthlySeriesSchema


class ReportParametersOutput(BaseModel):
    janela_carteira_dias: int
    janela_reativacao_dias: int
    meta_positivacao: float
    meta_positivacao_alta: float
    corte_pareto: float
    faixas_velocimetro: List[int]
    focus_suppliers: List[str]
    new_clients_goal: Optional[Dict[str, Any]] = None


class GenerateReportData(BaseModel):
    month: str
    reference_date: str
    is_closed_month: bool
    business_days_total: int
    business_days_elapsed: int
    parameters: ReportParametersOutput
    team_summary: TeamSummarySchema
    sellers: List[SellerReportItemSchema]
    warnings: List[str]
