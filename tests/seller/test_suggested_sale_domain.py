"""Testes unitários puros do motor de Venda Sugerida, Churn do Vendedor e segurança SQL."""
from datetime import date, timedelta

import pytest

from src.core.database import is_readonly_query
from src.modules.seller.domain.churn import (
    AT_RISK_RATIO_THRESHOLD,
    CHURN_STATUS_AT_RISK,
    CHURN_STATUS_INACTIVE,
    INACTIVE_MIN_DAYS,
    INACTIVE_RATIO_THRESHOLD,
    SellerCustomerHistory,
    evaluate_seller_churn,
)
from src.modules.seller.domain.suggested_sale import (
    CatalogProduct,
    CoOccurrenceRule,
    CustomerSkuPurchase,
    URGENCY_CRITICAL,
    URGENCY_SOON,
    build_cross_sell_items,
    build_replenishment_items,
    build_suggested_sale_plan,
    RECENT_WINDOW_DAYS,
    compute_sku_cadence_days,
    compute_weighted_avg_qty,
)
from src.modules.seller.repository.seller_repository import ALL_SELLER_QUERIES

REF = date(2026, 12, 11)


def _purchase(sku: str, days_ago: int, qty: float, price: float = 50.0, name: str = "PROD", supplier: str = "FORN"):
    return CustomerSkuPurchase(
        sku=sku,
        name=name,
        supplier=supplier,
        purchase_date=REF - timedelta(days=days_ago),
        quantity=qty,
        unit_price=price,
    )


def test_cadence_mediana_e_piso_minimo_7_dias():
    # Intervalos: 20, 30, 40 -> mediana = 30
    dates = [REF - timedelta(days=90), REF - timedelta(days=70), REF - timedelta(days=40), REF]
    assert compute_sku_cadence_days(dates) == 30

    # Intervalos curtos: 2, 3 -> piso mínimo 7 dias
    short_dates = [REF - timedelta(days=5), REF - timedelta(days=3), REF]
    assert compute_sku_cadence_days(short_dates) == 7


def test_cadence_compra_unica_usa_cadencia_geral_ou_30_dias():
    single = [REF - timedelta(days=10)]
    assert compute_sku_cadence_days(single, customer_general_cadence=21) == 21
    assert compute_sku_cadence_days(single, customer_general_cadence=None) == 30


def test_media_ponderada_da_mais_peso_as_3_compras_mais_recentes():
    # Compras antigas = 2, 3 mais recentes = 10 -> média ponderada deve ficar bem acima da aritmética (6.8)
    weighted = compute_weighted_avg_qty([2, 2, 10, 10, 10])
    assert weighted > 8.0
    assert weighted == pytest.approx(8.3, abs=0.1)


def test_replenishment_calcula_ruptura_negativa_e_classifica_urgencias_em_ordem():
    purchases = [
        # SKU CRITICO: cadência 30d, última compra há 34d -> days_to_stockout = -4, coverage = 0%
        _purchase("SKU-CRIT", 124, 10, 45.9, "WHEY"),
        _purchase("SKU-CRIT", 94, 12, 45.9, "WHEY"),
        _purchase("SKU-CRIT", 64, 10, 45.9, "WHEY"),
        _purchase("SKU-CRIT", 34, 12, 45.9, "WHEY"),
        # SKU REPOR_EM_BREVE: cadência 30d, última compra há 24d -> days_to_stockout = 6, coverage = 20%
        _purchase("SKU-SOON", 84, 10, 30.0, "CREATINA"),
        _purchase("SKU-SOON", 54, 10, 30.0, "CREATINA"),
        _purchase("SKU-SOON", 24, 10, 30.0, "CREATINA"),
        # SKU REGULAR: cadência 30d, última compra há 10d -> days_to_stockout = 20, coverage = 66.7%, 3 compras
        _purchase("SKU-REG", 70, 8, 25.0, "COLAGENO"),
        _purchase("SKU-REG", 40, 8, 25.0, "COLAGENO"),
        _purchase("SKU-REG", 10, 8, 25.0, "COLAGENO"),
    ]

    items = build_replenishment_items(purchases, reference_date=REF)
    # SKU-REG ainda está dentro do prazo (estoque estimado em 66%) e SKU-OCA idem: só entram os que estão no prazo de recompra.
    assert [i.sku for i in items] == ["SKU-CRIT", "SKU-SOON"]

    crit = items[0]
    assert crit.urgency == URGENCY_CRITICAL
    assert crit.avg_cadence_days == 30
    assert crit.days_since_last_purchase == 34
    assert crit.estimated_stock == 0.0
    assert crit.stock_coverage_pct == 0.0
    assert crit.days_to_stockout == -4
    assert crit.suggested_qty >= 1
    assert "ruptura" in crit.reason.lower()

    soon = items[1]
    assert soon.urgency == URGENCY_SOON
    assert soon.days_to_stockout == 6
    assert soon.stock_coverage_pct == 20.0
    assert soon.suggested_qty == 10

    # SKU OCASIONAL: 1 compra há 5 dias, cadência padrão 30d -> ainda não venceu o prazo, não é sugerido
    assert build_replenishment_items([_purchase("SKU-OCA", 5, 4, 20.0, "CHA")], reference_date=REF) == []


def test_so_entra_na_reposicao_o_que_foi_comprado_na_janela_recente():
    # Comprava a cada ~25 dias, mas a última compra foi há ~2 anos: parou de comprar, não é falta de estoque.
    antigas = [_purchase("OLD", d, 2) for d in (760, 735, 710, 685)]
    # Ritmo de ~25 dias e última compra há 40 dias: prazo vencido, entra.
    vencidas = [_purchase("OK", d, 2) for d in (115, 90, 65, 40)]
    catalogo = {
        "OLD": CatalogProduct("OLD", "ANTIGO", "F", 10.0, 5),
        "OK": CatalogProduct("OK", "ATUAL", "F", 10.0, 5),
    }
    itens = build_replenishment_items(antigas + vencidas, REF, catalogo)
    assert [i.sku for i in itens] == ["OK"]
    assert all(i.days_since_last_purchase <= RECENT_WINDOW_DAYS for i in itens)


def test_item_comprado_na_janela_mas_ainda_dentro_do_prazo_nao_e_sugerido():
    # Ritmo de ~30 dias e comprado há 5 dias: ainda tem estoque, não deve ser sugerido.
    recentes = [_purchase("FRESCO", d, 4) for d in (125, 95, 65, 35, 5)]
    catalogo = {"FRESCO": CatalogProduct("FRESCO", "F", "F", 10.0, 5)}
    assert build_replenishment_items(recentes, REF, catalogo) == []


def test_reposicao_considera_apenas_produtos_ativos_do_catalogo():
    compras = [_purchase("ATIVO", d, 2) for d in (115, 90, 65, 40)] + [
        _purchase("INATIVO", d, 2) for d in (115, 90, 65, 40)
    ]
    catalogo = {"ATIVO": CatalogProduct("ATIVO", "A", "F", 10.0, 5)}
    itens = build_replenishment_items(compras, REF, catalogo)
    assert [i.sku for i in itens] == ["ATIVO"]


def test_cross_sell_filtra_comprados_180d_e_sem_estoque():
    purchases = [
        _purchase("A", 20, 10, 100.0, "WHEY"),
        _purchase("RECENT", 90, 5, 40.0, "JA COMPROU"),
        _purchase("OLD_200D", 200, 5, 35.0, "DORMENTE"),
    ]
    catalog = {
        "A": CatalogProduct("A", "WHEY", "PROBIOTICA", 100.0, 50.0),
        "RECENT": CatalogProduct("RECENT", "JA COMPROU", "PROBIOTICA", 40.0, 30.0),
        "OLD_200D": CatalogProduct("OLD_200D", "DORMENTE", "VITAFOR", 35.0, 20.0),
        "NEW_OK": CatalogProduct("NEW_OK", "GLUTAMINA", "VITAFOR", 65.0, 15.0),
        "NO_STOCK": CatalogProduct("NO_STOCK", "SEM ESTOQUE", "VITAFOR", 50.0, 0.0),
    }
    rules = [
        CoOccurrenceRule("A", "RECENT", 0.95, 3.0, 0.8),     # descartado (comprado há 90d <= 180d)
        CoOccurrenceRule("A", "NO_STOCK", 0.92, 2.8, 0.75),  # descartado (estoque 0)
        CoOccurrenceRule("A", "NEW_OK", 0.85, 2.5, 0.65),    # entra (1º)
        CoOccurrenceRule("A", "OLD_200D", 0.72, 2.0, 0.55),  # entra (comprado há >180d)
    ]

    items = build_cross_sell_items(purchases, rules, catalog, reference_date=REF)
    assert [i.sku for i in items] == ["NEW_OK", "OLD_200D"]
    assert items[0].related_to_sku == "A"
    assert "WHEY" in items[0].reason


def test_build_suggested_sale_plan_summary_agrega_contadores_e_total():
    purchases = [
        _purchase("C1", 60, 10, 50.0, "P1"),
        _purchase("C1", 30, 10, 50.0, "P1"),  # days_since=30, cadence=30 -> days_to_stockout=0 (CRITICO)
    ]
    plan = build_suggested_sale_plan(purchases, rules=[], catalog={}, reference_date=REF)
    assert plan.summary.critical_count == 1
    assert plan.summary.soon_count == 0
    assert plan.summary.regular_count == 0
    assert plan.summary.estimated_order_total == 500.0


def _history_with_cadence(code: str, name: str, days_since: int, cadence_days: int, revenue_12m: float = 20000.0):
    return SellerCustomerHistory(
        code=code,
        name=name,
        city="Salvador",
        uf="BA",
        order_dates=(
            REF - timedelta(days=days_since),
            REF - timedelta(days=days_since + cadence_days),
            REF - timedelta(days=days_since + 2 * cadence_days),
        ),
        revenue_12m=revenue_12m,
    )


def test_evaluate_seller_churn_separa_saudavel_risco_e_inativo():
    histories = [
        # < 1.5x da média (cadência 30d, 44d sem comprar = 1.47x) -> saudável
        _history_with_cadence("S1", "Saudavel Abaixo 1.5x", days_since=44, cadence_days=30, revenue_12m=30000.0),
        # >= 60d mas < 1.5x da média (cadência 50d, 65d sem comprar = 1.3x) -> saudável
        _history_with_cadence("S2", "Saudavel Cadencia Longa", days_since=65, cadence_days=50, revenue_12m=25000.0),
        # >= 1.5x e < 2.0x (cadência 30d, 45d sem comprar = 1.5x) -> AT_RISK
        _history_with_cadence("R1", "Em Risco 1.5x", days_since=45, cadence_days=30, revenue_12m=20000.0),
        # >= 2.0x mas < 60d (cadência 20d, 59d sem comprar = 2.95x) -> AT_RISK (não vira churn antes de 60d)
        _history_with_cadence("R2", "Em Risco Acima 2x Antes 60d", days_since=59, cadence_days=20, revenue_12m=18000.0),
        # >= 2.0x e >= 60d (cadência 30d, 60d sem comprar = 2.0x) -> INACTIVE (churn no limite exato)
        _history_with_cadence("I1", "Inativo Limite 60d 2x", days_since=60, cadence_days=30, revenue_12m=15000.0),
        # >= 2.0x e >= 60d (cadência 30d, 130d sem comprar = 4.33x) -> INACTIVE
        _history_with_cadence("I2", "Inativo Antigo", days_since=130, cadence_days=30, revenue_12m=12000.0),
    ]
    results = evaluate_seller_churn(histories, reference_date=REF)
    by_code = {r.code: r for r in results}

    assert INACTIVE_MIN_DAYS == 60
    assert INACTIVE_RATIO_THRESHOLD == 2.0
    assert AT_RISK_RATIO_THRESHOLD == 1.5

    assert "S1" not in by_code
    assert "S2" not in by_code

    assert by_code["R1"].status == CHURN_STATUS_AT_RISK
    assert 45 <= by_code["R1"].risk_score < 80

    assert by_code["R2"].status == CHURN_STATUS_AT_RISK
    assert 45 <= by_code["R2"].risk_score < 80
    assert by_code["R2"].risk_score >= by_code["R1"].risk_score

    assert by_code["I1"].status == CHURN_STATUS_INACTIVE
    assert 80 <= by_code["I1"].risk_score <= 100

    assert by_code["I2"].status == CHURN_STATUS_INACTIVE
    assert 80 <= by_code["I2"].risk_score <= 100
    assert by_code["I2"].risk_score >= by_code["I1"].risk_score
    assert by_code["I1"].risk_score > by_code["R2"].risk_score


def test_evaluate_seller_churn_limite_60_dias_e_2x_media():
    histories = [
        # Média 40d, 75d sem comprar -> 1.875x (>= 60d, mas < 2.0x) -> AT_RISK
        _history_with_cadence("R_60D", "Risco Acima 60d", days_since=75, cadence_days=40),
        # Média 40d, 80d sem comprar -> 2.0x (>= 60d e >= 2.0x) -> INACTIVE
        _history_with_cadence("I_80D", "Churn 2x 80d", days_since=80, cadence_days=40),
    ]
    results = evaluate_seller_churn(histories, reference_date=REF)
    by_code = {r.code: r for r in results}

    assert by_code["R_60D"].status == CHURN_STATUS_AT_RISK
    assert by_code["I_80D"].status == CHURN_STATUS_INACTIVE


def test_todas_queries_do_seller_repository_sao_estritamente_readonly():
    for name, sql in ALL_SELLER_QUERIES.items():
        assert is_readonly_query(sql), f"Query '{name}' violou política somente leitura!"
