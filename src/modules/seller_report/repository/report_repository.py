"""Acesso ao ERP SQL Server 2008 R2 para o Dashboard Mensal de Vendedores (R1..R9).

Somente SELECT estrito (validado via `is_readonly_query`), parâmetros sempre via `?`,
reutilizando o pool de conexões de `src/core/database.py`.
Privacidade (P-444): nenhuma coluna de nome/CNPJ/contato de cliente; cliente é só o código inteiro.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence

from src.core.database import DatabaseSecurityError, get_db_connection, is_readonly_query
from src.modules.seller_report.domain.exceptions import BancoIndisponivel

logger = logging.getLogger(__name__)
MENSAGEM_BANCO = "Não foi possível consultar o banco do ERP. Tente de novo em alguns minutos."

FORNECEDOR_EXCLUIDO = 131
EMPRESA_PADRAO = 1

SQL_JOIN_OPERACOES = (
    "JOIN (SELECT DISTINCT o.id_opr, CASE WHEN o.descricao_opr = 'VENDA' THEN 1 ELSE 0 END AS eh_venda "
    "FROM dbo.operacoes o WHERE o.descricao_opr = 'VENDA' OR o.descricao_opr LIKE 'DEVOLU%(R)') op "
    "ON op.id_opr = m.Operacao_Mov "
)
JOIN_PEDIDO = "JOIN dbo.CabPedidos c ON c.Empresa_CabPed = m.Empresa_Mov AND c.ID_CabPed = m.Pedido_Mov "
JOIN_PRODUTO_FORNECEDOR = (
    "JOIN dbo.Produtos p ON p.Empresa_Pro = m.Empresa_Mov AND p.Id_Pro = m.Produto_Mov "
    "LEFT JOIN dbo.Fornecedor f ON f.Empresa_For = p.Empresa_Pro AND f.ID_for = p.fornec_pro "
)
NOME_FORNECEDOR = "ISNULL(NULLIF(LTRIM(RTRIM(f.Abrev_For)), ''), f.Nome_For)"
ANO_MES = "YEAR(m.Data_Mov) * 100 + MONTH(m.Data_Mov)"

# R1: faturamento líquido por vendedor e mês. [?] = ini, fim
SQL_FATURAMENTO_MENSAL = (
    f"SELECT m.Vendedor_Mov AS cod, {ANO_MES} AS ym, SUM(m.Valor_Mov) AS liquida "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + "WHERE m.Data_Mov >= ? AND m.Data_Mov < ? "
    f"GROUP BY m.Vendedor_Mov, {ANO_MES}"
)

# R2: venda líquida por vendedor x mês x cliente (positivado = liquida > 0). [?] = ini, fim
SQL_VENDAS_CLIENTE_MES = (
    f"SELECT m.Vendedor_Mov AS cod, {ANO_MES} AS ym, c.Cliente_CabPed AS cliente, SUM(m.Valor_Mov) AS liquida "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + JOIN_PEDIDO
    + "WHERE m.Data_Mov >= ? AND m.Data_Mov < ? "
    f"GROUP BY m.Vendedor_Mov, {ANO_MES}, c.Cliente_CabPed"
)

# R3: dias de compra (líquido do dia > 0) por vendedor x cliente. [?] = ini, fim
SQL_COMPRAS_CLIENTE_DIA = (
    "SELECT m.Vendedor_Mov AS cod, c.Cliente_CabPed AS cliente, m.Data_Mov AS dia "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + JOIN_PEDIDO
    + "WHERE m.Data_Mov >= ? AND m.Data_Mov < ? "
    "GROUP BY m.Vendedor_Mov, c.Cliente_CabPed, m.Data_Mov HAVING SUM(m.Valor_Mov) > 0"
)

# R4: primeira venda do cliente com cada vendedor (história toda). [?] = fim (exclusivo)
SQL_PRIMEIRA_COMPRA = (
    "SELECT c.Cliente_CabPed AS cliente, m.Vendedor_Mov AS cod, MIN(m.Data_Mov) AS primeira "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + JOIN_PEDIDO
    + "WHERE op.eh_venda = 1 AND m.Data_Mov < ? "
    "GROUP BY c.Cliente_CabPed, m.Vendedor_Mov"
)

# R5: ramo de cada cliente (nenhum dado pessoal). [?] = empresa
SQL_RAMO_CLIENTES = "SELECT cl.id_cli AS cliente, cl.ramo_cli AS ramo FROM dbo.Clientes cl WHERE cl.Empresa_Cli = ?"

# R6: por vendedor x fornecedor no mês (Pareto, positivação, unidades). [?] = ini, fim, fornecedor excluído
SQL_FORNECEDORES_MES = (
    f"SELECT m.Vendedor_Mov AS cod, p.fornec_pro AS fornecedor_cod, {NOME_FORNECEDOR} AS fornecedor, "
    "SUM(m.Valor_Mov) AS venda, SUM(m.Quantidade_Mov) AS unidades, COUNT(DISTINCT c.Cliente_CabPed) AS positivacao "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + JOIN_PEDIDO
    + JOIN_PRODUTO_FORNECEDOR
    + "WHERE m.Data_Mov >= ? AND m.Data_Mov < ? AND p.fornec_pro <> ? "
    "GROUP BY m.Vendedor_Mov, p.fornec_pro, f.Abrev_For, f.Nome_For"
)

# R7: fornecedores com venda nos últimos 12 meses. [?] = ini, fim, fornecedor excluído
SQL_FORNECEDORES_12_MESES = (
    f"SELECT p.fornec_pro AS fornecedor_cod, {NOME_FORNECEDOR} AS fornecedor, SUM(m.Valor_Mov) AS venda "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + JOIN_PRODUTO_FORNECEDOR
    + "WHERE m.Data_Mov >= ? AND m.Data_Mov < ? AND p.fornec_pro <> ? "
    "GROUP BY p.fornec_pro, f.Abrev_For, f.Nome_For HAVING SUM(m.Valor_Mov) > 0"
)

# R8: meta de valor por vendedor x mês. [?] = ini, fim
SQL_METAS = (
    "SELECT mm.Vendedor_met AS cod, YEAR(mm.Mesano_Met) * 100 + MONTH(mm.Mesano_Met) AS ym, "
    "mm.valor_Met AS meta "
    "FROM dbo.MetaMes mm WHERE mm.Mesano_Met >= ? AND mm.Mesano_Met < ?"
)

# R9: cadastro de vendedores (nome, meta de novos, status)
SQL_VENDEDORES = (
    "SELECT vd.Id_Vnd AS cod, vd.nomemapa_vnd AS nome, vd.MetaNewCli_Vnd AS meta_novos, vd.status_vnd AS status "
    "FROM dbo.Vendedores vd"
)

# Movimentos sem pedido no mês (descartados dos indicadores de cliente; vira observação)
SQL_MOVIMENTOS_SEM_PEDIDO = (
    "SELECT COUNT(*) AS quantidade "
    "FROM dbo.Movimentacao m "
    + SQL_JOIN_OPERACOES
    + "LEFT JOIN dbo.CabPedidos c ON c.Empresa_CabPed = m.Empresa_Mov AND c.ID_CabPed = m.Pedido_Mov "
    "WHERE m.Data_Mov >= ? AND m.Data_Mov < ? AND c.ID_CabPed IS NULL"
)


def conectar():
    """Abre conexão somente leitura do pool de `src/core/database.py`."""
    try:
        return get_db_connection(timeout=30)
    except Exception as erro:
        logger.error("Falha ao conectar no ERP (seller_report): %s", type(erro).__name__)
        raise BancoIndisponivel(MENSAGEM_BANCO) from erro


def _data_sql(valor: date) -> str:
    """Formato 'AAAAMMDD' compatível com SQL Server 2008 R2 sem ambiguidade de locale."""
    if not isinstance(valor, date):
        raise TypeError("data inválida")
    return valor.strftime("%Y%m%d")


def _consultar(conexao: Any, sql: str, parametros: Sequence[Any] = ()) -> list:
    """Valida query estrita SELECT e executa com parâmetros `?`."""
    if not is_readonly_query(sql):
        raise DatabaseSecurityError("Acesso negado: Apenas queries SELECT estritas são autorizadas.")
    try:
        cursor = conexao.cursor()
        cursor.execute(sql, *parametros)
        return cursor.fetchall()
    except DatabaseSecurityError:
        raise
    except Exception as erro:
        if hasattr(conexao, "mark_broken"):
            conexao.mark_broken()
        logger.error("Falha ao consultar o ERP (seller_report): %s", type(erro).__name__)
        raise BancoIndisponivel(MENSAGEM_BANCO) from erro


def _inteiro(valor: Any) -> int:
    return int(valor or 0)


def _decimal_para_float(valor: Any) -> float:
    return float(valor or 0)


def _dia(valor: Any) -> date:
    return valor.date() if isinstance(valor, datetime) else valor


def _texto(valor: Any) -> str:
    return str(valor or "").strip()


def faturamento_mensal(conexao: Any, ini: date, fim: date) -> List[Dict[str, Any]]:
    """R1: venda líquida por vendedor e mês em [ini, fim)."""
    linhas = _consultar(conexao, SQL_FATURAMENTO_MENSAL, (_data_sql(ini), _data_sql(fim)))
    return [
        {"cod": _inteiro(cod), "ym": _inteiro(ym), "liquida": _decimal_para_float(liquida)}
        for cod, ym, liquida in linhas
    ]


def vendas_cliente_mes(conexao: Any, ini: date, fim: date) -> List[Dict[str, Any]]:
    """R2: venda líquida por vendedor x mês x código de cliente em [ini, fim)."""
    linhas = _consultar(conexao, SQL_VENDAS_CLIENTE_MES, (_data_sql(ini), _data_sql(fim)))
    return [
        {
            "cod": _inteiro(cod),
            "ym": _inteiro(ym),
            "cliente": _inteiro(cliente),
            "liquida": _decimal_para_float(liquida),
        }
        for cod, ym, cliente, liquida in linhas
    ]


def compras_cliente_dia(conexao: Any, ini: date, fim: date) -> List[Dict[str, Any]]:
    """R3: dias em que o cliente comprou (líquido do dia > 0) de cada vendedor em [ini, fim)."""
    linhas = _consultar(conexao, SQL_COMPRAS_CLIENTE_DIA, (_data_sql(ini), _data_sql(fim)))
    return [
        {"cod": _inteiro(cod), "cliente": _inteiro(cliente), "dia": _dia(dia)}
        for cod, cliente, dia in linhas
    ]


def primeira_compra(conexao: Any, fim: date) -> List[Dict[str, Any]]:
    """R4: primeira venda de cada cliente com cada vendedor até `fim` (exclusivo)."""
    linhas = _consultar(conexao, SQL_PRIMEIRA_COMPRA, (_data_sql(fim),))
    return [
        {"cliente": _inteiro(cliente), "cod": _inteiro(cod), "primeira": _dia(primeira)}
        for cliente, cod, primeira in linhas
    ]


def ramo_clientes(conexao: Any, empresa: int = EMPRESA_PADRAO) -> List[Dict[str, Optional[int]]]:
    """R5: ramo de cada cliente (None = sem ramo)."""
    linhas = _consultar(conexao, SQL_RAMO_CLIENTES, (int(empresa),))
    return [{"cliente": _inteiro(cliente), "ramo": None if ramo is None else int(ramo)} for cliente, ramo in linhas]


def fornecedores_mes(conexao: Any, ini: date, fim: date) -> List[Dict[str, Any]]:
    """R6: por vendedor x fornecedor em [ini, fim): venda, unidades e positivação."""
    linhas = _consultar(conexao, SQL_FORNECEDORES_MES, (_data_sql(ini), _data_sql(fim), FORNECEDOR_EXCLUIDO))
    return [
        {
            "cod": _inteiro(cod),
            "fornecedor_cod": _inteiro(codigo_fornecedor),
            "fornecedor": _texto(nome) or f"FORNECEDOR {_inteiro(codigo_fornecedor)}",
            "venda": _decimal_para_float(venda),
            "unidades": _decimal_para_float(unidades),
            "positivacao": _inteiro(positivacao),
        }
        for cod, codigo_fornecedor, nome, venda, unidades, positivacao in linhas
    ]


def fornecedores_12_meses(conexao: Any, ini: date, fim: date) -> List[Dict[str, Any]]:
    """R7: fornecedores com venda líquida > 0 em [ini, fim)."""
    linhas = _consultar(conexao, SQL_FORNECEDORES_12_MESES, (_data_sql(ini), _data_sql(fim), FORNECEDOR_EXCLUIDO))
    return [
        {
            "fornecedor_cod": _inteiro(codigo_fornecedor),
            "fornecedor": _texto(nome) or f"FORNECEDOR {_inteiro(codigo_fornecedor)}",
            "venda": _decimal_para_float(venda),
        }
        for codigo_fornecedor, nome, venda in linhas
    ]


def metas(conexao: Any, ini: date, fim: date) -> List[Dict[str, Any]]:
    """R8: meta de valor por vendedor x mês em [ini, fim)."""
    linhas = _consultar(conexao, SQL_METAS, (_data_sql(ini), _data_sql(fim)))
    return [
        {"cod": _inteiro(cod), "ym": _inteiro(ym), "meta": _decimal_para_float(meta)}
        for cod, ym, meta in linhas
    ]


def vendedores(conexao: Any) -> List[Dict[str, Any]]:
    """R9: cadastro de vendedores."""
    linhas = _consultar(conexao, SQL_VENDEDORES)
    return [
        {
            "cod": _inteiro(cod),
            "nome": _texto(nome) or f"VENDEDOR {_inteiro(cod)}",
            "meta_novos": _inteiro(meta_novos),
            "status": _texto(status),
        }
        for cod, nome, meta_novos, status in linhas
    ]


def movimentos_sem_pedido(conexao: Any, ini: date, fim: date) -> int:
    """Quantidade de movimentos no período sem CabPedidos correspondente."""
    linhas = _consultar(conexao, SQL_MOVIMENTOS_SEM_PEDIDO, (_data_sql(ini), _data_sql(fim)))
    return _inteiro(linhas[0][0]) if linhas else 0
