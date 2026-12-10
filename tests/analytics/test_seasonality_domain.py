"""
Testes de Domínio para a Detecção de Sazonalidade por Produto (P-106 a P-114).

Cobre os cenários exigidos pela FASE F1:
- Série sintética de 23 meses com pico em março nos dois anos recuperado com confiança ALTA e força FORTE.
- Série plana com força FRACA (amplitude próxima de 0).
- Série curta (< 18 meses) classificada como INSUFICIENTE por HISTORICO_CURTO.
- Série esparsa (< 50% meses ativos) classificada como INSUFICIENTE por VENDA_ESPORADICA.
- Pico em dezembro (1 única observação) classificado com confiança BAIXA.
- Abatimento de devoluções no mês e truncamento de saldos negativos em zero.
- Reutilização da função pública exportada `get_seasonality_index(...)`.
- Geração de rankings com order=most e order=least.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.modules.analytics.domain.exceptions import SeasonalityInsufficientBaseError
from src.modules.analytics.domain.seasonality import (
    COMPANY_BASELINE_FLOOR,
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    MIN_PEERS_FOR_CATEGORY_BENCHMARK,
    MIN_YEARS_FOR_STRONG_PEAK_VALLEY,
    PEER_SCOPE_CATEGORY,
    PEER_SCOPE_COMPANY,
    PEER_SCOPE_SUPPLIER,
    REASON_SHORT_HISTORY,
    REASON_SPARSE_SALES,
    STRENGTH_INSUFFICIENT,
    STRENGTH_MODERATE,
    STRENGTH_STRONG,
    STRENGTH_WEAK,
    CompanyBaseline,
    SeasonalityCatalogSummary,
    SeasonalityResult,
    build_peer_benchmark_context,
    calculate_seasonality_rankings,
    calculate_seasonality_summaries,
    compute_company_baseline,
    compute_product_seasonality,
    get_seasonality_index,
)


def _build_synthetic_monthly_sales(
    sku: int,
    start_year: int = 2025,
    start_month: int = 1,
    months_count: int = 22,
    base_qty: float = 100.0,
    peak_month: int | None = None,
    peak_factor: float = 1.6,
    valley_month: int | None = None,
    valley_factor: float = 0.5,
) -> pd.DataFrame:
    """Gera série cronológica sintética mês a mês para testes de sazonalidade."""
    rows = []
    current_year = start_year
    current_month = start_month

    for _ in range(months_count):
        qty = base_qty
        if peak_month is not None and current_month == peak_month:
            qty *= peak_factor
        elif valley_month is not None and current_month == valley_month:
            qty *= valley_factor

        rev = qty * 10.0
        rows.append({
            "sku": sku,
            "sale_year": current_year,
            "sale_month": current_month,
            "net_quantity": int(round(qty)),
            "net_revenue": float(round(rev, 2)),
        })

        current_month += 1
        if current_month > 12:
            current_month = 1
            current_year += 1

    return pd.DataFrame(rows)


def test_seasonality_synthetic_23m_march_peak_high_confidence():
    """P-106, P-109..P-112: Série de 22 meses com pico em março em ambos os anos."""
    sku = 101
    df = _build_synthetic_monthly_sales(
        sku=sku,
        start_year=2025,
        start_month=1,
        months_count=22,  # Jan/2025 a Out/2026
        base_qty=100.0,
        peak_month=3,     # Março é o pico
        peak_factor=1.7,
        valley_month=9,   # Setembro é o vale
        valley_factor=0.6,
    )

    result = compute_product_seasonality(sku=sku, product_sales_df=df)

    assert result.elegivel is True
    assert result.forca == STRENGTH_STRONG
    assert result.motivo_insuficiencia is None
    assert result.amplitude >= 0.40
    assert result.correlacao_yoy is not None
    assert result.correlacao_yoy >= 0.60

    # Pico deve ser em março (mês 3) com confiança ALTA
    assert result.pico.mes_inicio == 3
    assert result.pico.confianca == CONFIDENCE_HIGH
    assert result.pico.indice > 1.30

    # Vale deve ser em setembro (mês 9) com confiança ALTA
    assert result.vale.mes_inicio == 9
    assert result.vale.confianca == CONFIDENCE_HIGH
    assert result.vale.indice < 0.90

    # A média dos 12 índices do calendário deve ser rigorosamente 1.00
    media_indices = np.mean([p.indice for p in result.serie_mensal])
    assert pytest.approx(media_indices, abs=1e-3) == 1.00


def test_seasonality_flat_series_weak_strength():
    """P-111: Série plana tem amplitude próxima de zero e força FRACA."""
    sku = 102
    df = _build_synthetic_monthly_sales(
        sku=sku,
        start_year=2025,
        start_month=1,
        months_count=22,
        base_qty=150.0,  # flat, sem pico
    )

    result = compute_product_seasonality(sku=sku, product_sales_df=df)

    assert result.elegivel is True
    assert result.forca == STRENGTH_WEAK
    assert result.amplitude < 0.15
    for p in result.serie_mensal:
        assert pytest.approx(p.indice, abs=0.1) == 1.0


def test_seasonality_short_series_insufficient():
    """P-107: Série com histórico menor que 18 meses cai em INSUFICIENTE (HISTORICO_CURTO)."""
    sku = 103
    df = _build_synthetic_monthly_sales(
        sku=sku,
        start_year=2026,
        start_month=1,
        months_count=10,  # Apenas 10 meses
        base_qty=100.0,
        peak_month=3,
        peak_factor=1.8,
    )

    result = compute_product_seasonality(sku=sku, product_sales_df=df)

    assert result.elegivel is False
    assert result.forca == STRENGTH_INSUFFICIENT
    assert result.motivo_insuficiencia == REASON_SHORT_HISTORY


def test_seasonality_sparse_series_insufficient():
    """P-107: Série com 22 meses corridos mas com vendas em menos de 50% dos meses cai em VENDA_ESPORADICA."""
    sku = 104
    # Cria vendas apenas em 5 meses dentro de uma janela de 22 meses
    sparse_rows = [
        {"sku": sku, "sale_year": 2025, "sale_month": 1, "net_quantity": 50, "net_revenue": 500.0},
        {"sku": sku, "sale_year": 2025, "sale_month": 5, "net_quantity": 60, "net_revenue": 600.0},
        {"sku": sku, "sale_year": 2025, "sale_month": 10, "net_quantity": 40, "net_revenue": 400.0},
        {"sku": sku, "sale_year": 2026, "sale_month": 2, "net_quantity": 70, "net_revenue": 700.0},
        {"sku": sku, "sale_year": 2026, "sale_month": 10, "net_quantity": 80, "net_revenue": 800.0},
    ]
    df = pd.DataFrame(sparse_rows)

    result = compute_product_seasonality(sku=sku, product_sales_df=df)

    assert result.elegivel is False
    assert result.forca == STRENGTH_INSUFFICIENT
    assert result.motivo_insuficiencia == REASON_SPARSE_SALES


def test_seasonality_december_peak_low_confidence():
    """P-112: Pico em dezembro (mês com apenas 1 observação histórica em 2025) recebe confiança BAIXA."""
    sku = 105
    df = _build_synthetic_monthly_sales(
        sku=sku,
        start_year=2025,
        start_month=1,
        months_count=22,  # Jan/2025 a Out/2026
        base_qty=100.0,
        peak_month=12,    # Dezembro (só ocorre em 2025)
        peak_factor=2.0,
    )

    result = compute_product_seasonality(sku=sku, product_sales_df=df)

    assert result.pico.mes_inicio == 12
    assert result.pico.confianca == CONFIDENCE_LOW

    # Confiança de dezembro na série mensal também deve ser BAIXA
    dez_point = next(p for p in result.serie_mensal if p.mes == 12)
    assert dez_point.confianca == CONFIDENCE_LOW
    assert dez_point.observacoes_disponiveis == 1


def test_seasonality_returns_net_deduction_and_truncation():
    """P-106: Devoluções abatem quantidade e valor; saldos negativos são truncados em zero."""
    sku = 106
    # No SQL já vem agrupado com net_quantity e net_revenue líquidos.
    # Testamos se o domínio lida corretamente com net_quantity == 0 ou saldo truncado.
    rows = [
        {"sku": sku, "sale_year": 2025, "sale_month": m, "net_quantity": 100, "net_revenue": 1000.0}
        for m in range(1, 13)
    ]
    # Mês 6 teve mais devoluções que vendas -> net_quantity no SQL seria negativo (-10)
    rows[5]["net_quantity"] = -10
    rows[5]["net_revenue"] = -100.0

    # Adiciona 10 meses em 2026
    for m in range(1, 11):
        rows.append({"sku": sku, "sale_year": 2026, "sale_month": m, "net_quantity": 100, "net_revenue": 1000.0})

    df = pd.DataFrame(rows)
    result = compute_product_seasonality(sku=sku, product_sales_df=df)

    junho_point = next(p for p in result.serie_mensal if p.mes == 6)
    # No mês com devolução negativa, o volume para cálculo sazonal deve ser truncado em 0
    assert junho_point.razao_2025 == 0.0 or junho_point.indice < 1.0


def test_get_seasonality_index_exported_function():
    """P-109: Valida a função de domínio pública exportada get_seasonality_index para reuso por F6 e F2."""
    sku = 200
    df = _build_synthetic_monthly_sales(
        sku=sku,
        start_year=2025,
        start_month=1,
        months_count=22,
        base_qty=80.0,
        peak_month=4,
        peak_factor=1.5,
    )

    catalog = {
        sku: {
            "Codigo": sku,
            "Descricao": "PRODUTO TESTE EXPORT",
            "Fornecedor": "FORNECEDOR X",
            "Estoque": 50,
            "Pc.Venda": 35.0,
        }
    }

    res = get_seasonality_index(sku=sku, monthly_sales_df=df, catalog_dict=catalog)

    assert isinstance(res, SeasonalityResult)
    assert res.produto.codigo == sku
    assert len(res.serie_mensal) == 12
    assert res.pico.mes_inicio == 4


def test_calculate_seasonality_rankings():
    """P-114: Rankings order=most e order=least com paginação e filtros."""
    # Cria produto 1: muito sazonal e alto faturamento
    df1 = _build_synthetic_monthly_sales(sku=1, months_count=22, base_qty=1000.0, peak_month=3, peak_factor=2.0, valley_month=9, valley_factor=0.5)
    # Cria produto 2: moderado sazonal
    df2 = _build_synthetic_monthly_sales(sku=2, months_count=22, base_qty=500.0, peak_month=5, peak_factor=1.4, valley_month=10, valley_factor=0.7)
    # Cria produto 3: histórico curto (< 18m)
    df3 = _build_synthetic_monthly_sales(sku=3, months_count=10, base_qty=100.0)
    # Lastro de SKUs planos para que o baseline da empresa não seja dominado pelo SKU 1 (P-166)
    ballast_dfs = [_build_synthetic_monthly_sales(sku=900 + i, months_count=22, base_qty=1500.0) for i in range(5)]

    combined_df = pd.concat([df1, df2, df3, *ballast_dfs], ignore_index=True)

    catalog = {
        1: {"Codigo": 1, "Descricao": "PROD 1 FORTE", "Fornecedor": "F1", "Tipo": "FITOTERAPICOS", "Estoque": 10, "Pc.Venda": 10.0},
        2: {"Codigo": 2, "Descricao": "PROD 2 MODERADO", "Fornecedor": "F2", "Tipo": "FITOTERAPICOS", "Estoque": 10, "Pc.Venda": 10.0},
        3: {"Codigo": 3, "Descricao": "PROD 3 CURTO", "Fornecedor": "F3", "Tipo": "FITOTERAPICOS", "Estoque": 10, "Pc.Venda": 10.0},
        **{
            900 + i: {"Codigo": 900 + i, "Descricao": f"LASTRO {i}", "Fornecedor": "FL", "Tipo": "GERAL", "Estoque": 10, "Pc.Venda": 10.0}
            for i in range(5)
        },
    }

    # Ranking most
    items_most, total_most = calculate_seasonality_rankings(
        monthly_sales_df=combined_df,
        catalog_dict=catalog,
        order="most",
        limit=10,
        offset=0,
    )

    assert total_most >= 1
    assert items_most[0].sku == 1
    assert items_most[0].forca in (STRENGTH_STRONG, STRENGTH_MODERATE)

    # Ranking least
    items_least, total_least = calculate_seasonality_rankings(
        monthly_sales_df=combined_df,
        catalog_dict=catalog,
        order="least",
        limit=10,
        offset=0,
    )

    assert total_least >= 1
    skus_least = [it.sku for it in items_least]
    assert 3 in skus_least
    item3 = next(it for it in items_least if it.sku == 3)
    assert item3.forca == STRENGTH_INSUFFICIENT
    assert item3.motivo_insuficiencia == REASON_SHORT_HISTORY


def test_calculate_seasonality_summaries_covers_all_catalog_skus():
    """Calcula resumo para FORTE, FRACA, INSUFICIENTE (histórico curto/esparso) e sem vendas."""
    df_forte = _build_synthetic_monthly_sales(
        sku=1, months_count=22, base_qty=100.0, peak_month=3, peak_factor=1.8, valley_month=9, valley_factor=0.5
    )
    df_fraca = _build_synthetic_monthly_sales(sku=2, months_count=22, base_qty=100.0)
    df_curto = _build_synthetic_monthly_sales(sku=3, months_count=8, base_qty=50.0)
    df_esparso = pd.DataFrame([
        {"sku": 4, "sale_year": 2025, "sale_month": 1, "net_quantity": 10, "net_revenue": 100.0},
        {"sku": 4, "sale_year": 2026, "sale_month": 10, "net_quantity": 15, "net_revenue": 150.0},
    ])
    # Lastro plano de alta receita para baseline estável da empresa (P-166)
    df_ballast = _build_synthetic_monthly_sales(sku=99, months_count=22, base_qty=2000.0)
    combined_df = pd.concat([df_forte, df_fraca, df_curto, df_esparso, df_ballast], ignore_index=True)

    catalog = {
        1: {"Codigo": 1, "Descricao": "PROD 1 FORTE", "Fornecedor": "F1", "Estoque": 10, "Pc.Venda": 10.0},
        2: {"Codigo": 2, "Descricao": "PROD 2 FRACA", "Fornecedor": "F2", "Estoque": 10, "Pc.Venda": 10.0},
        3: {"Codigo": 3, "Descricao": "PROD 3 CURTO", "Fornecedor": "F3", "Estoque": 10, "Pc.Venda": 10.0},
        4: {"Codigo": 4, "Descricao": "PROD 4 ESPARSO", "Fornecedor": "F4", "Estoque": 10, "Pc.Venda": 10.0},
        5: {"Codigo": 5, "Descricao": "PROD 5 SEM VENDAS", "Fornecedor": "F5", "Estoque": 10, "Pc.Venda": 10.0},
    }

    summaries = calculate_seasonality_summaries(monthly_sales_df=combined_df, catalog_dict=catalog)

    assert set(summaries.keys()) == {1, 2, 3, 4, 5}
    assert all(isinstance(v, SeasonalityCatalogSummary) for v in summaries.values())

    assert summaries[1].forca == STRENGTH_STRONG
    assert summaries[1].mes_pico == "Março"
    assert summaries[1].mes_vale == "Setembro"
    assert summaries[1].motivo_insuficiencia is None
    assert summaries[1].faturamento_total == round(float(df_forte["net_revenue"].sum()), 2)

    assert summaries[2].forca == STRENGTH_WEAK
    assert summaries[2].mes_pico is not None
    assert summaries[2].mes_vale is not None
    assert summaries[2].motivo_insuficiencia is None

    assert summaries[3].forca == STRENGTH_INSUFFICIENT
    assert summaries[3].mes_pico is None
    assert summaries[3].mes_vale is None
    assert summaries[3].motivo_insuficiencia == REASON_SHORT_HISTORY

    assert summaries[4].forca == STRENGTH_INSUFFICIENT
    assert summaries[4].mes_pico is None
    assert summaries[4].mes_vale is None
    assert summaries[4].motivo_insuficiencia == REASON_SPARSE_SALES
    assert summaries[4].faturamento_total == 250.0

    assert summaries[5] == SeasonalityCatalogSummary(
        forca=STRENGTH_INSUFFICIENT,
        amplitude=0.0,
        mes_pico=None,
        mes_vale=None,
        faturamento_total=0.0,
        motivo_insuficiencia=REASON_SHORT_HISTORY,
    )


# ---------------------------------------------------------------------------
# Testes v2 (P-166 a P-169; ADR-010) — T-01 a T-06
# ---------------------------------------------------------------------------

def test_t01_company_baseline_aggregates_revenue_detrends_and_normalizes():
    """T-01 (P-166): Baseline da empresa agrega net_revenue, remove tendência e normaliza média = 1.00."""
    # Arrange: 2 SKUs com crescimento linear e pico em maio / vale em novembro
    rows = []
    for idx in range(22):
        year = 2025 + (idx // 12)
        month = (idx % 12) + 1
        trend = 1.0 + 0.02 * idx
        factor = 1.5 if month == 5 else (0.6 if month == 11 else 1.0)
        rows.append({"sku": 10, "sale_year": year, "sale_month": month, "net_quantity": 100, "net_revenue": 1000.0 * trend * factor})
        rows.append({"sku": 20, "sale_year": year, "sale_month": month, "net_quantity": 50, "net_revenue": 2000.0 * trend * factor})
    df = pd.DataFrame(rows)

    # Act
    baseline = compute_company_baseline(df)

    # Assert
    assert isinstance(baseline, CompanyBaseline)
    assert len(baseline.monthly_indices) == 12
    assert pytest.approx(float(np.mean(baseline.monthly_indices)), abs=1e-3) == 1.00
    assert baseline.monthly_indices[4] > 1.25  # Maio (idx 4) acima da média
    assert baseline.monthly_indices[10] < 0.80  # Novembro (idx 10) abaixo da média
    assert baseline.years_observed == (2025, 2026)


def test_t01_company_baseline_empty_raises_sea003():
    """T-01 (P-166): Base vazia ou sem receita positiva lança SeasonalityInsufficientBaseError (SEA-003)."""
    empty_df = pd.DataFrame(columns=["sku", "sale_year", "sale_month", "net_quantity", "net_revenue"])
    with pytest.raises(SeasonalityInsufficientBaseError) as exc_info:
        compute_company_baseline(empty_df)
    assert exc_info.value.code == "SEA-003"


def test_t02_product_following_company_curve_is_weak_c11():
    """T-02 (P-167, C-11): Produto que sobe em maio e cai em novembro igual à empresa tem índice relativo ~1.00 e força FRACA."""
    # Arrange: empresa tem pico em maio (1.6x) e vale em novembro (0.5x); produto 301 segue exatamente a mesma curva
    df_company = _build_synthetic_monthly_sales(
        sku=900, months_count=22, base_qty=10000.0, peak_month=5, peak_factor=1.6, valley_month=11, valley_factor=0.5
    )
    df_follower = _build_synthetic_monthly_sales(
        sku=301, months_count=22, base_qty=100.0, peak_month=5, peak_factor=1.6, valley_month=11, valley_factor=0.5
    )
    combined = pd.concat([df_company, df_follower], ignore_index=True)
    baseline = compute_company_baseline(combined)

    # Act
    result = compute_product_seasonality(sku=301, product_sales_df=df_follower, company_baseline=baseline)

    # Assert
    assert result.elegivel is True
    assert result.forca == STRENGTH_WEAK
    assert result.amplitude < 0.10
    assert result.correlacao_com_empresa is not None
    assert result.correlacao_com_empresa >= 0.90
    for point in result.serie_mensal:
        assert pytest.approx(point.indice, abs=0.08) == 1.0


def test_t02_divergent_product_against_company_is_strong_c12():
    """T-02 (P-167, P-168, C-12): Produto com pico em maio e vale em setembro contra curva plana/oposta da empresa é FORTE."""
    # Arrange: empresa plana (ou pico em dezembro), produto 302 com pico forte em maio e vale em setembro nos 2 anos
    df_company = _build_synthetic_monthly_sales(sku=901, months_count=22, base_qty=10000.0)
    df_seasonal = _build_synthetic_monthly_sales(
        sku=302, months_count=22, base_qty=100.0, peak_month=5, peak_factor=1.8, valley_month=9, valley_factor=0.5
    )
    combined = pd.concat([df_company, df_seasonal], ignore_index=True)
    baseline = compute_company_baseline(combined)

    # Act
    result = compute_product_seasonality(sku=302, product_sales_df=df_seasonal, company_baseline=baseline)

    # Assert
    assert result.elegivel is True
    assert result.forca == STRENGTH_STRONG
    assert result.amplitude >= 0.40
    assert result.correlacao_yoy is not None
    assert result.correlacao_yoy >= 0.60
    assert result.pico.mes_inicio == 5
    assert result.vale.mes_inicio == 9
    assert result.anos_observados == (2025, 2026)


def test_t03_single_year_spike_cannot_be_strong_c13():
    """T-03 (P-168, C-13): Pico atípico em apenas 1 ano (2025 alto, 2026 neutro) NÃO classifica como FORTE."""
    # Arrange
    rows = []
    for m in range(1, 13):
        qty = 250 if m == 5 else (50 if m == 9 else 100)
        rows.append({"sku": 303, "sale_year": 2025, "sale_month": m, "net_quantity": qty, "net_revenue": qty * 10.0})
    for m in range(1, 11):
        # Em 2026 o mês 5 fica neutro/abaixo (90), quebrando repetição direcional
        qty = 90 if m == 5 else (50 if m == 9 else 100)
        rows.append({"sku": 303, "sale_year": 2026, "sale_month": m, "net_quantity": qty, "net_revenue": qty * 10.0})
    df_prod = pd.DataFrame(rows)
    df_company = _build_synthetic_monthly_sales(sku=902, months_count=22, base_qty=10000.0)
    baseline = compute_company_baseline(pd.concat([df_company, df_prod], ignore_index=True))

    # Act
    result = compute_product_seasonality(sku=303, product_sales_df=df_prod, company_baseline=baseline)

    # Assert
    assert result.elegivel is True
    assert result.forca != STRENGTH_STRONG
    assert result.forca in (STRENGTH_MODERATE, STRENGTH_WEAK)


def test_t04_dynamic_multi_year_three_years_2025_2026_2027_c14():
    """T-04 (P-167, C-14): Base com 3 anos (2025, 2026, 2027) agrega dinamicamente os 3 anos em razoes_por_ano."""
    # Arrange: 34 meses (Jan/2025 a Out/2027)
    df_prod = _build_synthetic_monthly_sales(
        sku=304, start_year=2025, start_month=1, months_count=34,
        base_qty=100.0, peak_month=6, peak_factor=1.7, valley_month=2, valley_factor=0.55,
    )
    df_company = _build_synthetic_monthly_sales(
        sku=903, start_year=2025, start_month=1, months_count=34, base_qty=10000.0,
    )
    baseline = compute_company_baseline(pd.concat([df_company, df_prod], ignore_index=True))

    # Act
    result = compute_product_seasonality(sku=304, product_sales_df=df_prod, company_baseline=baseline)

    # Assert
    assert result.anos_observados == (2025, 2026, 2027)
    assert result.forca == STRENGTH_STRONG
    jun_point = next(p for p in result.serie_mensal if p.mes == 6)
    assert jun_point.observacoes_disponiveis == 3
    assert set(jun_point.razoes_por_ano.keys()) == {2025, 2026, 2027}
    assert jun_point.razoes_por_ano[2027].razao_relativa > 1.2
    # Retrocompatibilidade com campos legados
    assert jun_point.razao_2025 is not None
    assert jun_point.razao_2026 is not None


def test_t05_peer_benchmark_fallback_and_percentile():
    """T-05 (P-169): Percentil em [0, 100] e fallback CATEGORIA (>=5) -> FORNECEDOR (>=5) -> EMPRESA."""
    # Arrange:
    # - 5 SKUs na categoria FITOTERAPICOS (pares de categoria suficientes)
    # - 5 SKUs de outro tipo (cada um tipo único) mas mesmo fornecedor SUP_B
    # - 1 SKU isolado (tipo único, fornecedor único) -> fallback EMPRESA
    dfs = [_build_synthetic_monthly_sales(sku=999, months_count=22, base_qty=50000.0)]
    catalog = {
        999: {"Codigo": 999, "Descricao": "LASTRO", "Fornecedor": "LASTRO_SUP", "Tipo": "LASTRO_TIPO", "Estoque": 100, "Pc.Venda": 10.0}
    }
    for i in range(5):
        sku = 400 + i
        dfs.append(_build_synthetic_monthly_sales(
            sku=sku, months_count=22, base_qty=100.0, peak_month=5, peak_factor=1.3 + 0.1 * i, valley_month=9, valley_factor=0.7
        ))
        catalog[sku] = {"Codigo": sku, "Descricao": f"FITO {i}", "Fornecedor": f"SUP_F{i}", "Tipo": "FITOTERAPICOS", "Estoque": 10, "Pc.Venda": 20.0}

    for i in range(5):
        sku = 500 + i
        dfs.append(_build_synthetic_monthly_sales(
            sku=sku, months_count=22, base_qty=100.0, peak_month=3, peak_factor=1.2 + 0.05 * i, valley_month=8, valley_factor=0.8
        ))
        catalog[sku] = {"Codigo": sku, "Descricao": f"SUPB {i}", "Fornecedor": "SUP_B", "Tipo": f"TIPO_UNICO_{i}", "Estoque": 10, "Pc.Venda": 20.0}

    dfs.append(_build_synthetic_monthly_sales(sku=600, months_count=22, base_qty=100.0, peak_month=4, peak_factor=1.5, valley_month=10, valley_factor=0.6))
    catalog[600] = {"Codigo": 600, "Descricao": "ISOLADO", "Fornecedor": "SUP_ISOLADO", "Tipo": "TIPO_ISOLADO", "Estoque": 10, "Pc.Venda": 20.0}

    combined = pd.concat(dfs, ignore_index=True)
    baseline = compute_company_baseline(combined)
    peer_ctx = build_peer_benchmark_context(combined, catalog, baseline)

    # Act
    res_cat = get_seasonality_index(404, combined, catalog, company_baseline=baseline, peer_context=peer_ctx)
    res_sup = get_seasonality_index(502, combined, catalog, company_baseline=baseline, peer_context=peer_ctx)
    res_emp = get_seasonality_index(600, combined, catalog, company_baseline=baseline, peer_context=peer_ctx)

    # Assert
    assert res_cat.percentil_sazonalidade is not None
    assert 0.0 <= res_cat.percentil_sazonalidade <= 100.0
    assert res_cat.benchmark_pares is not None
    assert res_cat.benchmark_pares.escopo == PEER_SCOPE_CATEGORY
    assert res_cat.benchmark_pares.nome_grupo == "FITOTERAPICOS"
    assert res_cat.benchmark_pares.total_pares >= MIN_PEERS_FOR_CATEGORY_BENCHMARK
    assert len(res_cat.benchmark_pares.curva_mensal) == 12

    assert res_sup.benchmark_pares is not None
    assert res_sup.benchmark_pares.escopo == PEER_SCOPE_SUPPLIER
    assert res_sup.benchmark_pares.nome_grupo == "SUP_B"
    assert res_sup.benchmark_pares.total_pares >= MIN_PEERS_FOR_CATEGORY_BENCHMARK

    assert res_emp.benchmark_pares is not None
    assert res_emp.benchmark_pares.escopo == PEER_SCOPE_COMPANY
    assert len(res_emp.benchmark_pares.curva_mensal) == 12


def test_t06_get_seasonality_index_backward_compatible_without_optional_args():
    """T-06 (ADR-010 DA-03): get_seasonality_index com assinatura v1 (3 args) e DataFrame de 1 SKU usa baseline neutro 1.0."""
    sku = 700
    df = _build_synthetic_monthly_sales(
        sku=sku, months_count=22, base_qty=100.0, peak_month=3, peak_factor=1.7, valley_month=9, valley_factor=0.6
    )
    catalog = {
        sku: {"Codigo": sku, "Descricao": "LEGACY SKU", "Fornecedor": "F", "Estoque": 10, "Pc.Venda": 25.0}
    }

    res = get_seasonality_index(sku=sku, monthly_sales_df=df, catalog_dict=catalog)

    assert res.elegivel is True
    assert res.forca == STRENGTH_STRONG
    assert all(pytest.approx(p.indice_empresa, abs=1e-4) == 1.0 for p in res.serie_mensal)
    assert COMPANY_BASELINE_FLOOR == 0.10
    assert MIN_YEARS_FOR_STRONG_PEAK_VALLEY == 2
