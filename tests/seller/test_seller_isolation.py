"""
Isolamento da Área do Vendedor (prioridade máxima): o vendedor só vê dados da própria carteira.
Nunca outros vendedores nem totais da empresa, nem por consulta, nem por estatística derivada.
"""
import re

from src.modules.seller.repository import seller_repository as repo

# Consultas que, por desenho, NÃO dependem de vendedor (catálogo de produtos/preços; sem dado de venda por vendedor)
CONSULTAS_SEM_VENDEDOR = {"active_catalog", "seller_info", "seller_goal", "list_active_sellers", "all_sellers_goal"}
# Consultas consolidadas de visão gerencial (ALL), acessíveis apenas a ADMIN/GERENTE (nunca VENDEDOR)
CONSULTAS_GLOBAIS_GERENCIA = {
    "all_sellers_month_invoiced",
    "all_sellers_portfolio_count",
    "all_sellers_supplier_positivation",
    "all_sellers_product_positivation",
    "all_sellers_customers",
    "all_sellers_sku_purchases",
    "all_sellers_churn_order_dates",
    "all_sellers_customer_recent_purchases",
    "all_sellers_cooccurrence_baskets",
}
# Consulta de listagem de vendedores: só ADMIN/GERENTE a alcança (SELLER recebe 403 em /seller/list)
SO_ADMIN = {"list_active_sellers"}


def _sql_com_vendedor(sql: str) -> bool:
    return bool(re.search(r"\[Cod Vendedor\]", sql) and re.search(r"=\s*\?", sql))


def test_toda_consulta_de_venda_e_filtrada_pelo_codigo_do_vendedor():
    sem_filtro = []
    for nome, sql in repo.ALL_SELLER_QUERIES.items():
        if nome in CONSULTAS_SEM_VENDEDOR or nome in CONSULTAS_GLOBAIS_GERENCIA:
            continue
        if "Externo01.Vendas" in sql and not _sql_com_vendedor(sql):
            sem_filtro.append(nome)
    assert sem_filtro == [], f"consultas de venda sem filtro de vendedor: {sem_filtro}"


def test_todas_as_consultas_seller_sao_readonly():
    from src.core.database import is_readonly_query

    inseguras = [nome for nome, sql in repo.ALL_SELLER_QUERIES.items() if not is_readonly_query(sql)]
    assert inseguras == [], f"consultas não-SELECT detectadas: {inseguras}"


def test_venda_cruzada_e_calculada_so_com_as_notas_do_vendedor():
    sql = repo.ALL_SELLER_QUERIES["cooccurrence_baskets"]
    assert "[Cod Vendedor]" in sql and "= ?" in sql
    assert "customer_ownership" not in repo.ALL_SELLER_QUERIES  # nada que revele a carteira de outro vendedor


def test_regras_de_venda_cruzada_variam_por_vendedor_no_cache():
    chamadas = []

    class Fake(repo.SellerRepository):
        def __init__(self):  # sem ERP
            self._cache = {}

        def _cached(self, key, loader):
            chamadas.append(key)
            return []

    r = Fake()
    from datetime import date
    r.get_cooccurrence_rules("11", date(2026, 12, 14))
    r.get_cooccurrence_rules(" 5 ", date(2026, 12, 14))
    assert chamadas[0] != chamadas[1]
    assert chamadas[1][1] == "5"
