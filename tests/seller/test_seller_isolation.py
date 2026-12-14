"""
Isolamento da Área do Vendedor (prioridade máxima): o vendedor só vê dados da própria carteira.
Nunca outros vendedores nem totais da empresa, nem por consulta, nem por estatística derivada.
"""
import re

from src.modules.seller.repository import seller_repository as repo

# Consultas que, por desenho, NÃO dependem de vendedor (catálogo de produtos/preços; sem dado de venda por vendedor)
CONSULTAS_SEM_VENDEDOR = {"active_catalog", "seller_info", "seller_goal", "list_active_sellers"}
# Consulta de listagem de vendedores: só o ADMIN a alcança (SELLER recebe 403 em /seller/list)
SO_ADMIN = {"list_active_sellers"}


def _sql_com_vendedor(sql: str) -> bool:
    return bool(re.search(r"\[Cod Vendedor\]", sql) and re.search(r"=\s*\?", sql))


def test_toda_consulta_de_venda_e_filtrada_pelo_codigo_do_vendedor():
    sem_filtro = []
    for nome, sql in repo.ALL_SELLER_QUERIES.items():
        if nome in CONSULTAS_SEM_VENDEDOR:
            continue
        if "Externo01.Vendas" in sql and not _sql_com_vendedor(sql):
            sem_filtro.append(nome)
    assert sem_filtro == [], f"consultas de venda sem filtro de vendedor: {sem_filtro}"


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
