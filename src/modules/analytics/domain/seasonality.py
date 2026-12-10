"""
Motor determinístico de Detecção de Sazonalidade por Produto v2 (P-106 a P-114, P-166 a P-169; ADR-005, ADR-010).

Cálculo puro em memória, sem I/O e sem dependências pesadas externas (sem statsmodels / sem prophet).
Evolução v2:
- Baseline sazonal geral da empresa (`compute_company_baseline`, P-166) sobre faturamento líquido.
- Índice sazonal relativo à empresa multi-ano dinâmico (2, 3+ anos, sem hardcode 2025/2026, P-167).
- Classificação revisada de força exigindo repetição direcional multi-ano no pico e vale (P-168).
- Benchmark comparativo com o catálogo e pares (`CATEGORIA >= 5 -> FORNECEDOR >= 5 -> EMPRESA`, P-169).
- Preserva 100% retrocompatibilidade de `get_seasonality_index(...)` para F6 e F2 (ADR-010 DA-03).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import math
import numpy as np
import pandas as pd

from src.modules.analytics.domain.exceptions import (
    SeasonalityInsufficientBaseError,
    SeasonalityProductNotFoundError,
)

# Constantes de Negócio v1 (P-106 a P-114)
MIN_MONTHS_FOR_SEASONALITY = 18
MIN_ACTIVE_MONTHS_RATIO = 0.50
MIN_YOY_CORRELATION = 0.60
MODERATE_YOY_CORRELATION = 0.35
MODERATE_FALLBACK_YOY_CORRELATION = 0.25
STRONG_SEASONALITY_AMPLITUDE = 0.40
MODERATE_SEASONALITY_AMPLITUDE = 0.20
MAX_DIVERGENCE_RATIO = 0.35
PEAK_VALLEY_THRESHOLD_RATIO = 0.90
MIN_REVENUE_SHARE = 0.0005
DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200
AUTOCOMPLETE_LIMIT = 20

# Constantes de Negócio v2 (P-166 a P-172)
COMPANY_BASELINE_FLOOR = 0.10
MIN_YEARS_FOR_STRONG_PEAK_VALLEY = 2
MIN_PEERS_FOR_CATEGORY_BENCHMARK = 5
MIN_COMMON_MONTHS_FOR_YOY = 5
LLM_CACHE_TTL_HOURS = 24
LLM_REANALYZE_COOLDOWN_SECONDS = 60
LLM_REQUEST_TIMEOUT_SECONDS = 30

# Tolerâncias numéricas
_ZERO_TOLERANCE = 1e-6
_TREND_FLOOR_MIN = 1e-3
_TREND_FLOOR_MEAN_RATIO = 0.10
_MONTHS_IN_YEAR = 12
_NEUTRAL_INDEX = 1.0

# Enums / Níveis
STRENGTH_STRONG = "FORTE"
STRENGTH_MODERATE = "MODERADA"
STRENGTH_WEAK = "FRACA"
STRENGTH_INSUFFICIENT = "INSUFICIENTE"

CONFIDENCE_HIGH = "ALTA"
CONFIDENCE_MEDIUM = "MEDIA"
CONFIDENCE_LOW = "BAIXA"

REASON_SHORT_HISTORY = "HISTORICO_CURTO"
REASON_SPARSE_SALES = "VENDA_ESPORADICA"

PEER_SCOPE_CATEGORY = "CATEGORIA"
PEER_SCOPE_SUPPLIER = "FORNECEDOR"
PEER_SCOPE_COMPANY = "EMPRESA"
PEER_COMPANY_GROUP_NAME = "Empresa (Geral)"

MONTH_NAMES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]
MONTH_ABBR_PT = [
    "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
    "Jul", "Ago", "Set", "Out", "Nov", "Dez",
]


@dataclass(frozen=True)
class CompanyBaseline:
    """Curva sazonal agregada da empresa sobre faturamento líquido (P-166)."""

    ratios_by_year_month: Dict[Tuple[int, int], float]
    monthly_indices: Tuple[float, ...]
    years_observed: Tuple[int, ...]


@dataclass(frozen=True)
class YearlyRatioPoint:
    """Decomposição anual de um mês do calendário (P-167)."""

    razao_produto: float
    razao_empresa: float
    razao_relativa: float


@dataclass(frozen=True)
class PeerBenchmarkResult:
    """Curva mediana e amplitude de referência dos pares do catálogo (P-169)."""

    escopo: str
    nome_grupo: Optional[str]
    total_pares: int
    amplitude_mediana: float
    curva_mensal: Tuple[float, ...]


@dataclass(frozen=True)
class PeerBenchmarkContext:
    """Contexto pré-computado de amplitudes e curvas dos SKUs elegíveis do catálogo (P-169)."""

    eligible_amplitudes: Dict[int, float]
    eligible_curves: Dict[int, Tuple[float, ...]]
    catalog_dict: Dict[int, Dict[str, Any]]


@dataclass(frozen=True)
class SeasonalityProductInfo:
    codigo: int
    descricao: str
    fornecedor: str
    estoque: float
    preco_venda: float
    tipo: str = ""


@dataclass(frozen=True)
class SeasonalityPeakValley:
    mes_inicio: int
    mes_fim: int
    nome_periodo: str
    indice: float
    confianca: str


@dataclass(frozen=True)
class MonthlySeasonalityPoint:
    mes: int
    nome_mes: str
    indice: float
    confianca: str
    observacoes_disponiveis: int
    razao_2025: Optional[float]
    razao_2026: Optional[float]
    volume_liquido_historico: int
    receita_liquida_historica: float
    indice_bruto_produto: float = _NEUTRAL_INDEX
    indice_empresa: float = _NEUTRAL_INDEX
    razoes_por_ano: Dict[int, YearlyRatioPoint] = field(default_factory=dict)


@dataclass(frozen=True)
class SeasonalityResult:
    produto: SeasonalityProductInfo
    elegivel: bool
    forca: str
    motivo_insuficiencia: Optional[str]
    amplitude: float
    correlacao_yoy: Optional[float]
    pico: SeasonalityPeakValley
    vale: SeasonalityPeakValley
    serie_mensal: Tuple[MonthlySeasonalityPoint, ...]
    correlacao_com_empresa: Optional[float] = None
    percentil_sazonalidade: Optional[float] = None
    anos_observados: Tuple[int, ...] = ()
    benchmark_pares: Optional[PeerBenchmarkResult] = None


@dataclass(frozen=True)
class SeasonalityRankingItem:
    sku: int
    descricao: str
    fornecedor: str
    forca: str
    amplitude: float
    mes_pico: str
    mes_vale: str
    faturamento_total: float
    motivo_insuficiencia: Optional[str]


@dataclass(frozen=True)
class SeasonalityCatalogSummary:
    """Resumo de sazonalidade por SKU para integração na listagem do catálogo."""

    forca: str
    amplitude: float
    mes_pico: Optional[str]
    mes_vale: Optional[str]
    faturamento_total: float
    motivo_insuficiencia: Optional[str]


def _format_period_name(start_m: int, end_m: int) -> str:
    """Formata período de meses (ex: 'Março' ou 'Mai–Jul' ou 'Nov–Jan')."""
    if start_m == end_m:
        return MONTH_NAMES_PT[start_m - 1]
    return f"{MONTH_ABBR_PT[start_m - 1]}–{MONTH_ABBR_PT[end_m - 1]}"


def _group_circular_adjacent_months(
    indices: Sequence[float],
    center_month: int,
    threshold: float,
    is_upper: bool = True,
) -> Tuple[int, int]:
    """
    Agrupa meses adjacentes circularmente (dez-jan) que satisfazem o limiar do pico ou vale.
    Retorna (mes_inicio, mes_fim).
    """
    n = _MONTHS_IN_YEAR
    c_idx = center_month - 1
    selected = {c_idx}

    curr = (c_idx - 1) % n
    while curr not in selected:
        val = indices[curr]
        condition = (val >= threshold) if is_upper else (val <= threshold)
        if condition:
            selected.add(curr)
            curr = (curr - 1) % n
        else:
            break

    curr = (c_idx + 1) % n
    while curr not in selected:
        val = indices[curr]
        condition = (val >= threshold) if is_upper else (val <= threshold)
        if condition:
            selected.add(curr)
            curr = (curr + 1) % n
        else:
            break

    sorted_indices = sorted(selected)
    if 0 in selected and (n - 1) in selected:
        left_block = []
        i = 0
        while i in selected:
            left_block.append(i)
            i += 1
        right_block = []
        j = n - 1
        while j in selected:
            right_block.append(j)
            j -= 1
        return right_block[-1] + 1, left_block[-1] + 1
    return sorted_indices[0] + 1, sorted_indices[-1] + 1


def _remove_linear_trend(y: np.ndarray) -> np.ndarray:
    """
    Remove tendência linear de longo prazo por regressão simples: y_detrend = y / y_hat.
    Regra P-108.
    """
    n = len(y)
    if n <= 1:
        return np.ones_like(y, dtype=float)

    t = np.arange(n, dtype=float)
    t_mean = float(t.mean())
    y_mean = float(y.mean())
    denom = float(np.sum((t - t_mean) ** 2))
    if math.isclose(denom, 0.0, abs_tol=1e-12):
        return np.ones_like(y, dtype=float)

    slope = float(np.sum((t - t_mean) * (y - y_mean))) / denom
    intercept = y_mean - slope * t_mean
    y_hat = intercept + slope * t

    piso = max(_TREND_FLOOR_MIN, y_mean * _TREND_FLOOR_MEAN_RATIO)
    y_hat_safe = np.maximum(y_hat, piso)
    return y / y_hat_safe


def _normalize_twelve_indices(raw_values: Sequence[float]) -> List[float]:
    """Normaliza 12 índices mensais para que a média aritmética seja exatamente 1.00."""
    mean_val = float(np.mean(raw_values))
    if mean_val <= _ZERO_TOLERANCE:
        return [_NEUTRAL_INDEX] * _MONTHS_IN_YEAR
    return [round(float(v) / mean_val, 4) for v in raw_values]


def _pearson_correlation(u: Sequence[float], v: Sequence[float]) -> float:
    """Correlação de Pearson com proteção para séries planas (std == 0 -> 0.0)."""
    arr_u = np.asarray(u, dtype=float)
    arr_v = np.asarray(v, dtype=float)
    if len(arr_u) < 2 or len(arr_v) < 2:
        return 0.0
    if float(arr_u.std()) <= _ZERO_TOLERANCE or float(arr_v.std()) <= _ZERO_TOLERANCE:
        return 0.0
    r_val = float(np.corrcoef(arr_u, arr_v)[0, 1])
    if np.isnan(r_val):
        return 0.0
    return round(max(-1.0, min(1.0, r_val)), 4)


def _neutral_company_baseline(years: Sequence[int]) -> CompanyBaseline:
    """Baseline neutro 1.0 para chamadas isoladas de 1 SKU (ADR-010 DA-03)."""
    sorted_years = tuple(sorted(set(int(y) for y in years)))
    ratios = {(y, m): _NEUTRAL_INDEX for y in sorted_years for m in range(1, _MONTHS_IN_YEAR + 1)}
    return CompanyBaseline(
        ratios_by_year_month=ratios,
        monthly_indices=(_NEUTRAL_INDEX,) * _MONTHS_IN_YEAR,
        years_observed=sorted_years,
    )


def compute_company_baseline(monthly_sales_df: pd.DataFrame) -> CompanyBaseline:
    """
    Calcula o baseline sazonal geral da distribuidora sobre o faturamento líquido mensal (P-166).

    Agrega `net_revenue` de todos os SKUs por `(sale_year, sale_month)`, remove tendência linear
    (P-108), calcula razões anuais R_empresa_{a, m} e normaliza a curva média de 12 meses para 1.00.

    Raises:
        SeasonalityInsufficientBaseError: `SEA-003` quando a base agregada está vazia ou sem receita.
    """
    if monthly_sales_df is None or monthly_sales_df.empty:
        raise SeasonalityInsufficientBaseError()

    agg = (
        monthly_sales_df.groupby(["sale_year", "sale_month"], as_index=False)["net_revenue"]
        .sum()
        .sort_values(by=["sale_year", "sale_month"])
        .reset_index(drop=True)
    )
    if agg.empty:
        raise SeasonalityInsufficientBaseError()

    first_year, first_month = int(agg.iloc[0]["sale_year"]), int(agg.iloc[0]["sale_month"])
    last_year, last_month = int(agg.iloc[-1]["sale_year"]), int(agg.iloc[-1]["sale_month"])

    revenue_map = {
        (int(r["sale_year"]), int(r["sale_month"])): max(0.0, float(r["net_revenue"]))
        for _, r in agg.iterrows()
    }

    continuous: List[Dict[str, Any]] = []
    cy, cm = first_year, first_month
    while (cy < last_year) or (cy == last_year and cm <= last_month):
        continuous.append({"year": cy, "month": cm, "revenue": revenue_map.get((cy, cm), 0.0)})
        cm += 1
        if cm > _MONTHS_IN_YEAR:
            cm = 1
            cy += 1

    raw_rev = np.array([item["revenue"] for item in continuous], dtype=float)
    if raw_rev.sum() <= _ZERO_TOLERANCE:
        raise SeasonalityInsufficientBaseError()

    detrended = _remove_linear_trend(raw_rev) if len(raw_rev) > 1 else np.ones_like(raw_rev, dtype=float)
    records_by_year: Dict[int, List[Tuple[int, float]]] = {}
    for idx, item in enumerate(continuous):
        records_by_year.setdefault(item["year"], []).append((item["month"], float(detrended[idx])))

    ratios_by_year_month: Dict[Tuple[int, int], float] = {}
    ratios_by_month: Dict[int, List[float]] = {m: [] for m in range(1, _MONTHS_IN_YEAR + 1)}

    for year, pairs in records_by_year.items():
        mean_y = float(np.mean([val for _, val in pairs])) if pairs else _NEUTRAL_INDEX
        if mean_y <= _ZERO_TOLERANCE:
            mean_y = _NEUTRAL_INDEX
        for month, val in pairs:
            ratio = val / mean_y
            ratios_by_year_month[(year, month)] = ratio
            ratios_by_month[month].append(ratio)

    raw_monthly = [
        float(np.mean(ratios_by_month[m])) if ratios_by_month[m] else _NEUTRAL_INDEX
        for m in range(1, _MONTHS_IN_YEAR + 1)
    ]
    normalized_monthly = tuple(_normalize_twelve_indices(raw_monthly))
    years_observed = tuple(sorted(records_by_year.keys()))

    return CompanyBaseline(
        ratios_by_year_month=ratios_by_year_month,
        monthly_indices=normalized_monthly,
        years_observed=years_observed,
    )


def _compute_multi_year_correlation(
    rel_ratios_by_month: Dict[int, Dict[int, float]],
    years_observed: Sequence[int],
) -> Optional[float]:
    """
    Calcula a correlação multi-ano relativa como média das correlações de Pearson
    entre todos os pares de anos com >= MIN_COMMON_MONTHS_FOR_YOY meses em comum (P-168).
    """
    if len(years_observed) < 2:
        return None

    pair_correlations: List[float] = []
    for i in range(len(years_observed)):
        for j in range(i + 1, len(years_observed)):
            y1, y2 = years_observed[i], years_observed[j]
            common_months = [
                m for m in range(1, _MONTHS_IN_YEAR + 1)
                if y1 in rel_ratios_by_month[m] and y2 in rel_ratios_by_month[m]
            ]
            if len(common_months) >= MIN_COMMON_MONTHS_FOR_YOY:
                u = [rel_ratios_by_month[m][y1] for m in common_months]
                v = [rel_ratios_by_month[m][y2] for m in common_months]
                pair_correlations.append(_pearson_correlation(u, v))

    if not pair_correlations:
        return None
    return round(float(np.mean(pair_correlations)), 4)


def _compute_month_confidence(ratios_for_month: Sequence[float]) -> str:
    """Classifica confiança de um mês com suporte a 1, 2 ou N anos (P-112)."""
    obs = len(ratios_for_month)
    if obs <= 1:
        return CONFIDENCE_LOW
    max_v = max(max(ratios_for_month), _ZERO_TOLERANCE)
    min_v = min(ratios_for_month)
    rel_div = abs(max_v - min_v) / max_v
    return CONFIDENCE_HIGH if rel_div <= MAX_DIVERGENCE_RATIO else CONFIDENCE_MEDIUM


def _classify_strength_v2(
    elegivel: bool,
    amplitude: float,
    correlacao_yoy: Optional[float],
    peak_month: int,
    valley_month: int,
    rel_ratios_by_month: Dict[int, Dict[int, float]],
) -> str:
    """
    Classificação revisada de força sazonal sobre a série relativa à empresa,
    exigindo repetição direcional multi-ano para FORTE (P-168).
    """
    if not elegivel:
        return STRENGTH_INSUFFICIENT

    corr = correlacao_yoy if correlacao_yoy is not None else 0.0
    peak_ratios = list(rel_ratios_by_month[peak_month].values())
    valley_ratios = list(rel_ratios_by_month[valley_month].values())

    has_strong_peak_repeat = (
        len(peak_ratios) >= MIN_YEARS_FOR_STRONG_PEAK_VALLEY
        and all(r > _NEUTRAL_INDEX for r in peak_ratios)
    )
    has_strong_valley_repeat = (
        len(valley_ratios) >= MIN_YEARS_FOR_STRONG_PEAK_VALLEY
        and all(r < _NEUTRAL_INDEX for r in valley_ratios)
    )

    if (
        amplitude >= STRONG_SEASONALITY_AMPLITUDE
        and corr >= MIN_YOY_CORRELATION
        and has_strong_peak_repeat
        and has_strong_valley_repeat
    ):
        return STRENGTH_STRONG

    if (corr >= MODERATE_YOY_CORRELATION and amplitude >= MODERATE_SEASONALITY_AMPLITUDE) or (
        amplitude >= STRONG_SEASONALITY_AMPLITUDE and corr >= MODERATE_FALLBACK_YOY_CORRELATION
    ):
        return STRENGTH_MODERATE

    return STRENGTH_WEAK


def _resolve_peer_benchmark(
    prod_info: SeasonalityProductInfo,
    elegivel: bool,
    amplitude: float,
    company_baseline: CompanyBaseline,
    peer_context: Optional[PeerBenchmarkContext],
) -> Tuple[Optional[float], PeerBenchmarkResult]:
    """
    Calcula percentil no catálogo e curva mediana dos pares com fallback
    CATEGORIA (>= 5) -> FORNECEDOR (>= 5) -> EMPRESA (P-169).
    """
    if peer_context is None or not peer_context.eligible_amplitudes:
        fallback = PeerBenchmarkResult(
            escopo=PEER_SCOPE_COMPANY,
            nome_grupo=PEER_COMPANY_GROUP_NAME,
            total_pares=0,
            amplitude_mediana=0.0,
            curva_mensal=company_baseline.monthly_indices,
        )
        return None, fallback

    all_amps = list(peer_context.eligible_amplitudes.values())
    percentil: Optional[float] = None
    if elegivel and all_amps:
        count_le = sum(1 for a in all_amps if a <= amplitude + _ZERO_TOLERANCE)
        percentil = round((count_le / len(all_amps)) * 100.0, 1)

    target_tipo = prod_info.tipo.strip().casefold()
    target_forn = prod_info.fornecedor.strip().casefold()

    def _collect_peers(match_field: str, target_val: str) -> List[int]:
        if not target_val:
            return []
        peers: List[int] = []
        for peer_sku in peer_context.eligible_amplitudes:
            cat = peer_context.catalog_dict.get(peer_sku, {})
            val = str(cat.get(match_field, "") or "").strip().casefold()
            if val == target_val:
                peers.append(peer_sku)
        return peers

    def _build_group_benchmark(escopo: str, nome_grupo: str, peer_skus: Sequence[int]) -> PeerBenchmarkResult:
        amps = [peer_context.eligible_amplitudes[s] for s in peer_skus]
        curves = np.array([peer_context.eligible_curves[s] for s in peer_skus], dtype=float)
        median_curve = [float(np.median(curves[:, m])) for m in range(_MONTHS_IN_YEAR)]
        return PeerBenchmarkResult(
            escopo=escopo,
            nome_grupo=nome_grupo,
            total_pares=len(peer_skus),
            amplitude_mediana=round(float(np.median(amps)), 4),
            curva_mensal=tuple(_normalize_twelve_indices(median_curve)),
        )

    cat_peers = _collect_peers("Tipo", target_tipo)
    if len(cat_peers) >= MIN_PEERS_FOR_CATEGORY_BENCHMARK:
        return percentil, _build_group_benchmark(PEER_SCOPE_CATEGORY, prod_info.tipo.strip(), cat_peers)

    sup_peers = _collect_peers("Fornecedor", target_forn)
    if len(sup_peers) >= MIN_PEERS_FOR_CATEGORY_BENCHMARK:
        return percentil, _build_group_benchmark(PEER_SCOPE_SUPPLIER, prod_info.fornecedor.strip(), sup_peers)

    company_bench = PeerBenchmarkResult(
        escopo=PEER_SCOPE_COMPANY,
        nome_grupo=PEER_COMPANY_GROUP_NAME,
        total_pares=len(all_amps),
        amplitude_mediana=round(float(np.median(all_amps)), 4) if all_amps else 0.0,
        curva_mensal=company_baseline.monthly_indices,
    )
    return percentil, company_bench


def compute_product_seasonality(
    sku: int,
    product_sales_df: pd.DataFrame,
    catalog_info: Optional[Dict[str, Any]] = None,
    company_baseline: Optional[CompanyBaseline] = None,
    peer_context: Optional[PeerBenchmarkContext] = None,
) -> SeasonalityResult:
    """
    Computa o diagnóstico determinístico completo de sazonalidade de um produto (v2).
    Regras P-106 a P-113 e P-166 a P-169.
    """
    if catalog_info is None:
        catalog_info = {
            "Codigo": sku,
            "Descricao": f"PRODUTO {sku}",
            "Fornecedor": "FORNECEDOR PADRAO",
            "Tipo": "",
            "Estoque": 0.0,
            "Pc.Venda": 0.0,
        }

    prod_info = SeasonalityProductInfo(
        codigo=int(catalog_info.get("Codigo", catalog_info.get("codigo", sku))),
        descricao=str(catalog_info.get("Descricao", catalog_info.get("descricao", f"PRODUTO {sku}"))),
        fornecedor=str(catalog_info.get("Fornecedor", catalog_info.get("fornecedor", ""))),
        tipo=str(catalog_info.get("Tipo", catalog_info.get("tipo", "")) or "").strip(),
        estoque=float(catalog_info.get("Estoque", catalog_info.get("estoque", 0.0))),
        preco_venda=float(catalog_info.get("Pc.Venda", catalog_info.get("preco_venda", 0.0))),
    )

    if product_sales_df is None or product_sales_df.empty:
        raise SeasonalityProductNotFoundError()

    df = product_sales_df[product_sales_df["sku"] == sku].copy()
    if df.empty:
        raise SeasonalityProductNotFoundError()

    df = df.sort_values(by=["sale_year", "sale_month"]).reset_index(drop=True)

    first_year, first_month = int(df.iloc[0]["sale_year"]), int(df.iloc[0]["sale_month"])
    last_year, last_month = int(df.iloc[-1]["sale_year"]), int(df.iloc[-1]["sale_month"])

    continuous_records: List[Dict[str, Any]] = []
    cy, cm = first_year, first_month
    sales_map = {
        (int(r["sale_year"]), int(r["sale_month"])): (
            max(0, int(r["net_quantity"])),
            max(0.0, float(r["net_revenue"])),
        )
        for _, r in df.iterrows()
    }

    while (cy < last_year) or (cy == last_year and cm <= last_month):
        qty, rev = sales_map.get((cy, cm), (0, 0.0))
        continuous_records.append({"year": cy, "month": cm, "quantity": qty, "revenue": rev})
        cm += 1
        if cm > _MONTHS_IN_YEAR:
            cm = 1
            cy += 1

    total_months = len(continuous_records)
    active_months = sum(1 for r in continuous_records if r["quantity"] > 0)
    active_ratio = (active_months / total_months) if total_months > 0 else 0.0

    # Diagnóstico de Elegibilidade (P-107)
    elegivel = True
    motivo_insuficiencia: Optional[str] = None
    if total_months < MIN_MONTHS_FOR_SEASONALITY:
        elegivel = False
        motivo_insuficiencia = REASON_SHORT_HISTORY
    elif active_ratio < MIN_ACTIVE_MONTHS_RATIO:
        elegivel = False
        motivo_insuficiencia = REASON_SPARSE_SALES

    # Remoção de tendência linear (P-108)
    raw_qty = np.array([r["quantity"] for r in continuous_records], dtype=float)
    if len(raw_qty) > 1 and raw_qty.sum() > 0:
        detrended_qty = _remove_linear_trend(raw_qty)
    else:
        detrended_qty = np.ones_like(raw_qty, dtype=float)

    records_by_year: Dict[int, List[Dict[str, Any]]] = {}
    for i, r in enumerate(continuous_records):
        r["detrended_qty"] = float(detrended_qty[i])
        records_by_year.setdefault(r["year"], []).append(r)

    years_observed = tuple(sorted(records_by_year.keys()))

    # Resolve baseline da empresa (ADR-010 DA-01 / DA-03)
    effective_baseline = company_baseline
    if effective_baseline is None:
        if int(product_sales_df["sku"].nunique()) > 1:
            effective_baseline = compute_company_baseline(product_sales_df)
        else:
            effective_baseline = _neutral_company_baseline(years_observed)

    # Razões anuais do produto e relativas à empresa (P-109, P-167)
    prod_ratios_by_month: Dict[int, Dict[int, float]] = {m: {} for m in range(1, _MONTHS_IN_YEAR + 1)}
    rel_ratios_by_month: Dict[int, Dict[int, float]] = {m: {} for m in range(1, _MONTHS_IN_YEAR + 1)}
    yearly_points_by_month: Dict[int, Dict[int, YearlyRatioPoint]] = {m: {} for m in range(1, _MONTHS_IN_YEAR + 1)}
    historical_volume_by_month: Dict[int, int] = dict.fromkeys(range(1, _MONTHS_IN_YEAR + 1), 0)
    historical_revenue_by_month: Dict[int, float] = dict.fromkeys(range(1, _MONTHS_IN_YEAR + 1), 0.0)

    for year in years_observed:
        y_records = records_by_year[year]
        y_detrended = np.array([item["detrended_qty"] for item in y_records], dtype=float)
        mean_y = float(y_detrended.mean()) if len(y_detrended) > 0 else _NEUTRAL_INDEX
        if mean_y <= _ZERO_TOLERANCE:
            mean_y = _NEUTRAL_INDEX

        for item in y_records:
            m = item["month"]
            r_prod = item["detrended_qty"] / mean_y
            r_emp = effective_baseline.ratios_by_year_month.get(
                (year, m),
                effective_baseline.monthly_indices[m - 1],
            )
            r_rel = r_prod / max(r_emp, COMPANY_BASELINE_FLOOR)

            prod_ratios_by_month[m][year] = r_prod
            rel_ratios_by_month[m][year] = r_rel
            yearly_points_by_month[m][year] = YearlyRatioPoint(
                razao_produto=round(r_prod, 4),
                razao_empresa=round(r_emp, 4),
                razao_relativa=round(r_rel, 4),
            )
            historical_volume_by_month[m] += item["quantity"]
            historical_revenue_by_month[m] += item["revenue"]

    raw_prod_indices: List[float] = []
    raw_rel_indices: List[float] = []
    month_confidences: List[str] = []
    observations_count: List[int] = []
    ratios_2025: List[Optional[float]] = []
    ratios_2026: List[Optional[float]] = []

    for m in range(1, _MONTHS_IN_YEAR + 1):
        rel_dict = rel_ratios_by_month[m]
        prod_dict = prod_ratios_by_month[m]
        obs = len(rel_dict)
        observations_count.append(obs)

        r25 = rel_dict.get(2025)
        r26 = rel_dict.get(2026)
        ratios_2025.append(round(r25, 4) if r25 is not None else None)
        ratios_2026.append(round(r26, 4) if r26 is not None else None)

        if obs == 0:
            raw_prod_indices.append(_NEUTRAL_INDEX)
            raw_rel_indices.append(_NEUTRAL_INDEX)
            month_confidences.append(CONFIDENCE_LOW)
        else:
            raw_prod_indices.append(float(np.mean(list(prod_dict.values()))))
            raw_rel_indices.append(float(np.mean(list(rel_dict.values()))))
            month_confidences.append(_compute_month_confidence(list(rel_dict.values())))

    normalized_prod_indices = _normalize_twelve_indices(raw_prod_indices)
    normalized_rel_indices = _normalize_twelve_indices(raw_rel_indices)

    correlacao_yoy = _compute_multi_year_correlation(rel_ratios_by_month, years_observed)
    correlacao_com_empresa = _pearson_correlation(normalized_prod_indices, effective_baseline.monthly_indices)

    max_idx = max(normalized_rel_indices)
    min_idx = min(normalized_rel_indices)
    amplitude = round(max_idx - min_idx, 4)

    pico_m = int(np.argmax(normalized_rel_indices)) + 1
    vale_m = int(np.argmin(normalized_rel_indices)) + 1

    forca = _classify_strength_v2(
        elegivel=elegivel,
        amplitude=amplitude,
        correlacao_yoy=correlacao_yoy,
        peak_month=pico_m,
        valley_month=vale_m,
        rel_ratios_by_month=rel_ratios_by_month,
    )

    pico_val = normalized_rel_indices[pico_m - 1]
    pico_thresh = pico_val * PEAK_VALLEY_THRESHOLD_RATIO
    pico_start, pico_end = _group_circular_adjacent_months(
        normalized_rel_indices, pico_m, pico_thresh, is_upper=True
    )
    pico_obj = SeasonalityPeakValley(
        mes_inicio=pico_start,
        mes_fim=pico_end,
        nome_periodo=_format_period_name(pico_start, pico_end),
        indice=pico_val,
        confianca=month_confidences[pico_m - 1],
    )

    vale_val = normalized_rel_indices[vale_m - 1]
    vale_thresh = vale_val + (_NEUTRAL_INDEX - vale_val) * (_NEUTRAL_INDEX - PEAK_VALLEY_THRESHOLD_RATIO)
    vale_start, vale_end = _group_circular_adjacent_months(
        normalized_rel_indices, vale_m, vale_thresh, is_upper=False
    )
    vale_obj = SeasonalityPeakValley(
        mes_inicio=vale_start,
        mes_fim=vale_end,
        nome_periodo=_format_period_name(vale_start, vale_end),
        indice=vale_val,
        confianca=month_confidences[vale_m - 1],
    )

    percentil_sazonalidade, benchmark_pares = _resolve_peer_benchmark(
        prod_info=prod_info,
        elegivel=elegivel,
        amplitude=amplitude,
        company_baseline=effective_baseline,
        peer_context=peer_context,
    )

    monthly_points = tuple(
        MonthlySeasonalityPoint(
            mes=m,
            nome_mes=MONTH_NAMES_PT[m - 1],
            indice=normalized_rel_indices[m - 1],
            indice_bruto_produto=normalized_prod_indices[m - 1],
            indice_empresa=effective_baseline.monthly_indices[m - 1],
            confianca=month_confidences[m - 1],
            observacoes_disponiveis=observations_count[m - 1],
            razao_2025=ratios_2025[m - 1],
            razao_2026=ratios_2026[m - 1],
            razoes_por_ano=yearly_points_by_month[m],
            volume_liquido_historico=historical_volume_by_month[m],
            receita_liquida_historica=round(historical_revenue_by_month[m], 2),
        )
        for m in range(1, _MONTHS_IN_YEAR + 1)
    )

    return SeasonalityResult(
        produto=prod_info,
        elegivel=elegivel,
        forca=forca,
        motivo_insuficiencia=motivo_insuficiencia,
        amplitude=amplitude,
        correlacao_yoy=correlacao_yoy,
        correlacao_com_empresa=correlacao_com_empresa,
        percentil_sazonalidade=percentil_sazonalidade,
        anos_observados=years_observed,
        benchmark_pares=benchmark_pares,
        pico=pico_obj,
        vale=vale_obj,
        serie_mensal=monthly_points,
    )


def build_peer_benchmark_context(
    monthly_sales_df: pd.DataFrame,
    catalog_dict: Dict[int, Dict[str, Any]],
    company_baseline: CompanyBaseline,
) -> PeerBenchmarkContext:
    """
    Constrói o contexto de amplitudes e curvas mensais dos SKUs elegíveis do catálogo
    para cálculo de percentil e curva mediana de pares (P-169).
    """
    if monthly_sales_df is None or monthly_sales_df.empty:
        return PeerBenchmarkContext(eligible_amplitudes={}, eligible_curves={}, catalog_dict=catalog_dict)

    grouped = {int(sku): group for sku, group in monthly_sales_df.groupby("sku")}
    eligible_amplitudes: Dict[int, float] = {}
    eligible_curves: Dict[int, Tuple[float, ...]] = {}

    for sku, cat in catalog_dict.items():
        prod_sales = grouped.get(sku)
        if prod_sales is None or prod_sales.empty:
            continue
        try:
            res = compute_product_seasonality(
                sku=sku,
                product_sales_df=prod_sales,
                catalog_info=cat,
                company_baseline=company_baseline,
            )
        except SeasonalityProductNotFoundError:
            continue
        if res.elegivel:
            eligible_amplitudes[sku] = res.amplitude
            eligible_curves[sku] = tuple(p.indice for p in res.serie_mensal)

    return PeerBenchmarkContext(
        eligible_amplitudes=eligible_amplitudes,
        eligible_curves=eligible_curves,
        catalog_dict=catalog_dict,
    )


def get_seasonality_index(
    sku: int,
    monthly_sales_df: pd.DataFrame,
    catalog_dict: Dict[int, Dict[str, Any]],
    company_baseline: Optional[CompanyBaseline] = None,
    peer_context: Optional[PeerBenchmarkContext] = None,
) -> SeasonalityResult:
    """
    Função pública de domínio EXPORTADA para consumo desacoplado por F6 e F2 (ADR-005 DA-05, ADR-010 DA-03).
    """
    cat_item = catalog_dict.get(sku)
    if cat_item is None:
        raise SeasonalityProductNotFoundError()
    return compute_product_seasonality(
        sku=sku,
        product_sales_df=monthly_sales_df,
        catalog_info=cat_item,
        company_baseline=company_baseline,
        peer_context=peer_context,
    )


def calculate_seasonality_rankings(
    monthly_sales_df: pd.DataFrame,
    catalog_dict: Dict[int, Dict[str, Any]],
    order: str = "most",
    limit: int = DEFAULT_PAGE_LIMIT,
    offset: int = 0,
    company_baseline: Optional[CompanyBaseline] = None,
) -> Tuple[List[SeasonalityRankingItem], int]:
    """
    Gera lista de rankings (order='most' ou 'least') paginada sobre a sazonalidade relativa à empresa (P-114, P-166..P-168).
    """
    if monthly_sales_df is None or monthly_sales_df.empty:
        return [], 0

    effective_baseline = company_baseline or compute_company_baseline(monthly_sales_df)
    total_revenue_company = float(monthly_sales_df["net_revenue"].sum())
    min_rev_threshold = total_revenue_company * MIN_REVENUE_SHARE

    items_most: List[SeasonalityRankingItem] = []
    items_least: List[SeasonalityRankingItem] = []

    grouped = {int(sku): group for sku, group in monthly_sales_df.groupby("sku")}

    for sku, cat in catalog_dict.items():
        prod_sales = grouped.get(sku)
        if prod_sales is None or prod_sales.empty:
            items_least.append(
                SeasonalityRankingItem(
                    sku=sku,
                    descricao=str(cat.get("Descricao", "")),
                    fornecedor=str(cat.get("Fornecedor", "")),
                    forca=STRENGTH_INSUFFICIENT,
                    amplitude=0.0,
                    mes_pico="-",
                    mes_vale="-",
                    faturamento_total=0.0,
                    motivo_insuficiencia=REASON_SHORT_HISTORY,
                )
            )
            continue

        try:
            res = compute_product_seasonality(
                sku=sku,
                product_sales_df=prod_sales,
                catalog_info=cat,
                company_baseline=effective_baseline,
            )
        except SeasonalityProductNotFoundError:
            continue

        total_sku_revenue = float(prod_sales["net_revenue"].sum())

        if res.elegivel and res.forca in (STRENGTH_STRONG, STRENGTH_MODERATE):
            if total_sku_revenue >= min_rev_threshold:
                items_most.append(
                    SeasonalityRankingItem(
                        sku=sku,
                        descricao=res.produto.descricao,
                        fornecedor=res.produto.fornecedor,
                        forca=res.forca,
                        amplitude=res.amplitude,
                        mes_pico=res.pico.nome_periodo,
                        mes_vale=res.vale.nome_periodo,
                        faturamento_total=round(total_sku_revenue, 2),
                        motivo_insuficiencia=None,
                    )
                )
        elif res.forca == STRENGTH_INSUFFICIENT:
            items_least.append(
                SeasonalityRankingItem(
                    sku=sku,
                    descricao=res.produto.descricao,
                    fornecedor=res.produto.fornecedor,
                    forca=res.forca,
                    amplitude=res.amplitude,
                    mes_pico="-",
                    mes_vale="-",
                    faturamento_total=round(total_sku_revenue, 2),
                    motivo_insuficiencia=res.motivo_insuficiencia,
                )
            )

    if order == "most":
        items_most.sort(key=lambda it: (it.amplitude, it.faturamento_total), reverse=True)
        return items_most[offset : offset + limit], len(items_most)

    items_least.sort(key=lambda it: it.faturamento_total, reverse=True)
    return items_least[offset : offset + limit], len(items_least)


def _insufficient_catalog_summary(
    reason: Optional[str] = REASON_SHORT_HISTORY,
    amplitude: float = 0.0,
    revenue: float = 0.0,
) -> SeasonalityCatalogSummary:
    return SeasonalityCatalogSummary(
        forca=STRENGTH_INSUFFICIENT,
        amplitude=amplitude,
        mes_pico=None,
        mes_vale=None,
        faturamento_total=round(revenue, 2),
        motivo_insuficiencia=reason,
    )


def calculate_seasonality_summaries(
    monthly_sales_df: pd.DataFrame,
    catalog_dict: Dict[int, Dict[str, Any]],
    company_baseline: Optional[CompanyBaseline] = None,
) -> Dict[int, SeasonalityCatalogSummary]:
    """
    Calcula o resumo de sazonalidade relativa à empresa para TODOS os SKUs do catálogo
    (inclusive FRACA, MODERADA, FORTE e INSUFICIENTE).
    """
    has_sales = monthly_sales_df is not None and not monthly_sales_df.empty
    grouped = {int(sku): group for sku, group in monthly_sales_df.groupby("sku")} if has_sales else {}
    effective_baseline: Optional[CompanyBaseline] = company_baseline
    if effective_baseline is None and has_sales:
        try:
            effective_baseline = compute_company_baseline(monthly_sales_df)
        except SeasonalityInsufficientBaseError:
            effective_baseline = None

    summaries: Dict[int, SeasonalityCatalogSummary] = {}

    for sku, cat in catalog_dict.items():
        prod_sales = grouped.get(sku)
        if prod_sales is None or prod_sales.empty:
            summaries[sku] = _insufficient_catalog_summary()
            continue

        try:
            res = compute_product_seasonality(
                sku=sku,
                product_sales_df=prod_sales,
                catalog_info=cat,
                company_baseline=effective_baseline,
            )
        except SeasonalityProductNotFoundError:
            summaries[sku] = _insufficient_catalog_summary()
            continue

        total_sku_revenue = float(prod_sales["net_revenue"].sum())

        if not res.elegivel:
            summaries[sku] = _insufficient_catalog_summary(
                reason=res.motivo_insuficiencia,
                amplitude=res.amplitude,
                revenue=total_sku_revenue,
            )
        else:
            summaries[sku] = SeasonalityCatalogSummary(
                forca=res.forca,
                amplitude=res.amplitude,
                mes_pico=res.pico.nome_periodo,
                mes_vale=res.vale.nome_periodo,
                faturamento_total=round(total_sku_revenue, 2),
                motivo_insuficiencia=None,
            )

    return summaries
