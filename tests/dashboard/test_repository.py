"""Testes do repositório sem banco: SQL somente leitura/parametrizado, mapeamento de erros (DSH-004/006) e de registros."""
import re
from datetime import date, datetime
from decimal import Decimal

import pyodbc
import pytest

from src.core.database import is_readonly_query
from src.modules.dashboard.domain.exceptions import DatabaseUnavailableError, QueryTimeoutError
from src.modules.dashboard.repository import dashboard_repository as repo_module
from src.modules.dashboard.repository.dashboard_repository import ALL_QUERIES, DashboardRepository


DIMENSION_LOOKUPS = {"dict_sellers", "dict_customers", "dict_products"}  # cadastros (nomes), filtrados por empresa
ORDER_LISTS = {"open_orders"}  # drill-down operacional: lista os pedidos em fluxo do dia (sem agregação), sempre com empresa e dia


@pytest.mark.parametrize("name", sorted(ALL_QUERIES))
def test_toda_sql_e_somente_leitura_agregada_e_parametrizada(name):
    sql = ALL_QUERIES[name]
    assert is_readonly_query(sql)
    assert "SELECT *" not in sql.upper() and ".*" not in sql
    if name in DIMENSION_LOOKUPS:
        assert sql.count("?") == 1 and re.search(r"Empresa_(Vnd|Cli|Pro) = \?", sql)
    elif name in ORDER_LISTS:
        assert sql.count("?") == 3 and "Empresa_CabPed = ?" in sql and "Data_CabPed >= ?" in sql
    else:
        assert sql.count("?") >= 2, "datas e empresa devem ir como parâmetros vinculados"
        assert re.search(r"GROUP BY|SUM\(|COUNT\(", sql), "consulta deve ser agregada (sem linhas brutas)"
    assert "%s" not in sql and "{" not in sql and "}" not in sql  # nenhuma interpolação residual


def test_sql_compativel_com_sql_server_2008_r2():
    banned = ("DATEFROMPARTS", "EOMONTH", "IIF(", "OFFSET", "FETCH NEXT", "FORMAT(", "CONCAT(", "TRY_CONVERT", "STRING_AGG")
    for name, sql in ALL_QUERIES.items():
        for token in banned:
            assert token not in sql.upper(), f"{name} usa {token}, indisponível no SQL Server 2008 R2"


def test_cmv_e_icms_st_apenas_em_cfops_de_venda_com_empresa_parametrizada():
    for name in ("daily_cost", "invoiced_movements"):
        sql = ALL_QUERIES[name]
        assert "Empresa_Mov = ?" in sql
        assert "CAST(m.CFOP_Mov AS varchar(10)) IN ('5102', '6102', '5403', '6403', '5405', '5101', '6101', '5401', '6401', '5106', '6106')" in sql
        assert "Quantidade_Mov" in sql and "CustoPro_Mov" in sql


def test_pedidos_filtram_empresa_e_status_do_fluxo_e_excluem_cancelados():
    for name in ("order_composition", "seller_discount", "orders_by_hour"):
        sql = ALL_QUERIES[name]
        assert "c.Empresa_CabPed = ?" in sql
        assert "IN ('0', '1', '2', '3', '4', '5')" in sql
        assert "'C'" not in sql and "'R'" not in sql and "'A'" not in sql
    assert "Empresa_Pro = i.Empresa_Iped" in ALL_QUERIES["order_composition"]  # junção por chave completa


def test_pedidos_consideram_so_operacoes_de_venda():
    """Orçamento (op. 2), bonificação (3/42) e perdas não entram em pedidos em aberto, a faturar e composição."""
    for name in ("order_composition", "seller_discount", "orders_by_hour", "orders_by_status"):
        sql = ALL_QUERIES[name]
        assert "dbo.operacoes o" in sql
        assert "o.id_opr = c.Operacao_CabPed" in sql and "o.vendas_opr = 1" in sql
        assert "o.empresa_opr = c.Empresa_CabPed" in sql


def test_vendas_usam_filtro_de_operacao_com_devolucao_por_prefixo():
    sql = ALL_QUERIES["daily_sales"]
    assert "'VENDA'" in sql and "LIKE 'DEVOLU%'" in sql
    assert "Opera\u00e7\u00e3o" in sql


def test_metas_erp_filtram_por_empresa_e_mes():
    assert "g.Empresa_met = ?" in ALL_QUERIES["erp_goals"] and "g.Mesano_Met >= ?" in ALL_QUERIES["erp_goals"]


class _FakeCursor:
    def __init__(self, rows=None, error=None):
        self.rows, self.error, self.executed = rows or [], error, None

    def execute(self, sql, params):
        self.executed = (sql, params)
        if self.error:
            raise self.error
        return self

    def fetchall(self):
        return self.rows


class _FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.timeout = None
        self.closed = False

    def cursor(self):
        return self._cursor

    def close(self):
        self.closed = True


def _patch_connect(monkeypatch, cursor):
    conn = _FakeConnection(cursor)
    monkeypatch.setattr(repo_module, "get_db_connection_string", lambda: "fake")
    monkeypatch.setattr(repo_module.pyodbc, "connect", lambda *a, **k: conn)
    return conn


def test_daily_sales_mapeia_registros_usa_intervalo_semiaberto_e_define_timeout(monkeypatch):
    cursor = _FakeCursor([(datetime(2026, 12, 9), Decimal("243000.00"), 129, 790)])
    conn = _patch_connect(monkeypatch, cursor)
    rows = DashboardRepository().daily_sales(date(2026, 12, 1), date(2026, 12, 9))
    assert rows[0].day == date(2026, 12, 9) and rows[0].revenue == 243000.0 and rows[0].invoices == 129 and rows[0].sku_lines == 790
    assert cursor.executed[1] == (date(2026, 12, 1), date(2026, 12, 10))
    assert conn.timeout == 25 and conn.closed


def test_erro_de_timeout_vira_dsh_006(monkeypatch):
    _patch_connect(monkeypatch, _FakeCursor(error=pyodbc.Error("HYT00", "Query timeout expired segredo")))
    with pytest.raises(QueryTimeoutError) as err:
        DashboardRepository().distinct_customers(date(2026, 12, 1), date(2026, 12, 9))
    assert err.value.code == "DSH-006" and "segredo" not in err.value.message


def test_erro_de_conexao_vira_dsh_004_sem_vazar_mensagem(monkeypatch):
    _patch_connect(monkeypatch, _FakeCursor(error=pyodbc.OperationalError("08001", "servidor 10.0.0.9 inacessível")))
    with pytest.raises(DatabaseUnavailableError) as err:
        DashboardRepository().cities(date(2026, 12, 1), date(2026, 12, 9))
    assert err.value.code == "DSH-004" and "10.0.0.9" not in err.value.message


def test_variavel_de_ambiente_ausente_vira_dsh_004(monkeypatch):
    def missing():
        raise ValueError("DB_HOST não configurado")

    monkeypatch.setattr(repo_module, "get_db_connection_string", missing)
    with pytest.raises(DatabaseUnavailableError):
        DashboardRepository().seller_ranking(date(2026, 12, 1), date(2026, 12, 9))


def test_movimentacao_vazia_devolve_zeros(monkeypatch):
    _patch_connect(monkeypatch, _FakeCursor([]))
    totals = DashboardRepository().invoiced_movements(date(2026, 12, 9))
    assert totals.cmv == 0.0 and totals.value == 0.0


def test_erp_goals_calcula_fim_exclusivo_do_ultimo_mes(monkeypatch):
    cursor = _FakeCursor([(datetime(2026, 12, 1), 3300000.0)])
    _patch_connect(monkeypatch, cursor)
    goals = DashboardRepository().erp_goals(date(2025, 12, 1), date(2026, 12, 1))
    assert cursor.executed[1] == (1, date(2025, 12, 1), date(2027, 1, 1))
    assert goals[0].month == date(2026, 12, 1) and goals[0].value == 3300000.0


def test_vendedor_usa_nome_curto_com_rtrim_no_ranking_no_desconto_e_no_dicionario():
    assert "RTRIM(v.[Vendedor])" in ALL_QUERIES["seller_ranking"]
    for name in ("seller_discount", "dict_sellers"):
        sql = ALL_QUERIES[name]
        assert "RTRIM(s.nomemapa_vnd)" in sql and "RTRIM(s.nome_Vnd)" in sql  # nome completo só como fallback
        assert "MAX(ISNULL(s.nome_Vnd" not in sql


def test_grao_do_snapshot_nao_agrupa_por_texto_e_cobre_todas_as_dimensoes():
    sql = ALL_QUERIES["sales_grain"]
    group_by = sql.split("GROUP BY", 1)[1]
    for text_column in ("[Cliente]", "[Produto]", "[Fornecedor]", "[Cidade]", "[Vendedor]"):
        assert text_column not in group_by
    for code_column in ("[Numero Nota]", "[Cod Cliente]", "[Cod Vendedor]", "[Cod Produto]"):
        assert code_column in group_by
    assert "v.[Data] >= ? AND v.[Data] < ?" in sql
