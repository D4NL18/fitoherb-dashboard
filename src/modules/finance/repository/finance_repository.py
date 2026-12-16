"""
Repositório somente leitura do módulo Financeiro (SQL Server 2008 R2 — ERP Atrio).
Todas as queries são agregadas no SQL com CAST(... AS DECIMAL(18,2)) e validadas por `is_readonly_query()` (P-022/P-152).
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
import logging
from typing import Dict, List, Tuple

import pyodbc

from src.core.database import DatabaseSecurityError, get_db_connection, get_db_connection_string, is_readonly_query
from src.modules.finance.domain.account_mapping import MappingCatalog
from src.modules.finance.domain.balance_sheet import AgingBucketInput
from src.modules.finance.domain.cash_flow import (
    BankAccountBalance,
    CashMovementRecord,
    OpenTitleRecord,
)
from src.modules.finance.domain.exceptions import FinanceDatabaseUnavailableError
from src.modules.finance.domain.income_statement import MonthlyDreInput

logger = logging.getLogger(__name__)


def _to_decimal(value) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value))


def _month_bounds(start_month: str, end_month: str) -> Tuple[date, date]:
    s_year, s_mon = int(start_month[:4]), int(start_month[5:7])
    e_year, e_mon = int(end_month[:4]), int(end_month[5:7])
    start_dt = date(s_year, s_mon, 1)
    if e_mon == 12:
        end_exclusive = date(e_year + 1, 1, 1)
    else:
        end_exclusive = date(e_year, e_mon + 1, 1)
    return start_dt, end_exclusive


class FinanceRepository:
    """Executa consultas SELECT agregadas e parametrizadas no ERP Atrio."""

    def _query(self, sql: str, params: tuple = ()) -> List[tuple]:
        if not is_readonly_query(sql):
            raise DatabaseSecurityError("Acesso negado: apenas SELECT estrito é permitido.")
        try:
            conn = get_db_connection(timeout=30, conn_str=get_db_connection_string())
            try:
                cur = conn.cursor()
                cur.execute(sql, params)
                return cur.fetchall()
            except Exception:
                conn.mark_broken()
                raise
            finally:
                conn.close()
        except DatabaseSecurityError:
            raise
        except Exception as exc:
            logger.error("Erro ao consultar SQL Server no módulo Financeiro: %s", type(exc).__name__)
            raise FinanceDatabaseUnavailableError() from None

    def fetch_bank_accounts(self, company: int = 1) -> List[BankAccountBalance]:
        sql = """
        SELECT c.Id_cnt,
               ISNULL(c.Descricao_cnt, 'CONTA ' + CAST(c.Id_cnt AS NVARCHAR(20))) AS descricao,
               SUM(CAST(ISNULL(m.Valor_MCnt, 0) AS DECIMAL(18,2))) AS saldo,
               MAX(m.Data_MCnt) AS ult_mov
        FROM dbo.Contas c
        LEFT JOIN dbo.MovimentoConta m
               ON m.Empresa_Mcnt = c.Empresa_cnt AND m.Conta_MCnt = c.Id_cnt
        WHERE c.Empresa_cnt = ?
        GROUP BY c.Id_cnt, c.Descricao_cnt
        ORDER BY c.Id_cnt
        """
        rows = self._query(sql, (int(company),))
        return [
            BankAccountBalance(
                id=int(r[0]),
                descricao=str(r[1]).strip(),
                saldo=_to_decimal(r[2]),
                ultima_movimentacao=r[3].strftime("%Y-%m-%d") if r[3] is not None else None,
            )
            for r in rows
        ]

    def fetch_initial_balance_before(self, start_month: str, company: int = 1) -> Decimal:
        start_dt, _ = _month_bounds(start_month, start_month)
        sql = """
        SELECT SUM(CAST(ISNULL(Valor_MCnt, 0) AS DECIMAL(18,2)))
        FROM dbo.MovimentoConta
        WHERE Empresa_Mcnt = ? AND Data_MCnt < ?
        """
        rows = self._query(sql, (int(company), start_dt))
        return _to_decimal(rows[0][0]) if rows else Decimal("0.00")

    def fetch_cash_movements(
        self, start_month: str, end_month: str, company: int = 1
    ) -> List[CashMovementRecord]:
        start_dt, end_excl = _month_bounds(start_month, end_month)
        sql = """
        SELECT YEAR(m.Data_MCnt) AS ano,
               MONTH(m.Data_MCnt) AS mes,
               ISNULL(m.Historico_MCnt, 0) AS hist_id,
               ISNULL(h.descricao_hist, 'SEM HISTORICO') AS hist_desc,
               SUM(CAST(ISNULL(m.Valor_MCnt, 0) AS DECIMAL(18,2))) AS total
        FROM dbo.MovimentoConta m
        LEFT JOIN dbo.Historico h
               ON h.Empresa_Hist = m.Empresa_Mcnt AND h.ID_Hist = m.Historico_MCnt
        WHERE m.Empresa_Mcnt = ?
          AND m.Data_MCnt >= ?
          AND m.Data_MCnt < ?
        GROUP BY YEAR(m.Data_MCnt), MONTH(m.Data_MCnt), ISNULL(m.Historico_MCnt, 0), ISNULL(h.descricao_hist, 'SEM HISTORICO')
        """
        rows = self._query(sql, (int(company), start_dt, end_excl))
        return [
            CashMovementRecord(
                mes=f"{int(r[0]):04d}-{int(r[1]):02d}",
                historico_id=int(r[2]),
                descricao=str(r[3]).strip(),
                valor=_to_decimal(r[4]),
            )
            for r in rows
        ]

    def fetch_open_titles(
        self, reference_date: date, weeks: int, company: int = 1
    ) -> List[OpenTitleRecord]:
        horizon = reference_date + timedelta(days=weeks * 7 + 14)
        sql_cr = """
        SELECT venc, categoria, COUNT(*) AS qtd, SUM(valor) AS total
        FROM (
            SELECT CAST(Vencimento_Trc AS DATE) AS venc,
                   CASE
                     WHEN descontado_trc = 1 THEN 'Recebíveis Descontados'
                     WHEN txid_trc IS NOT NULL AND LTRIM(RTRIM(txid_trc)) <> '' THEN 'Cobrança PIX'
                     WHEN NumeroBol_Trc IS NOT NULL AND NumeroBol_Trc > 0 THEN 'Boleto Bancário'
                     ELSE 'Carteira / Outros Recebíveis'
                   END AS categoria,
                   CAST(ISNULL(Saldo_Trc, 0) AS DECIMAL(18,2)) AS valor
            FROM dbo.ContasReceber
            WHERE Empresa_Trc = ?
              AND Saldo_Trc > 0
              AND Vencimento_Trc >= ?
              AND Vencimento_Trc <= ?
        ) t
        GROUP BY venc, categoria
        """
        sql_cp = """
        SELECT venc, categoria, COUNT(*) AS qtd, SUM(valor) AS total
        FROM (
            SELECT CAST(p.Vencimento_tpg AS DATE) AS venc,
                   COALESCE(
                     NULLIF(LTRIM(RTRIM(h.descricao_hist)), ''),
                     NULLIF(LTRIM(RTRIM(c.descricao_ccus)), ''),
                     'Contas a Pagar (Sem Histórico)'
                   ) AS categoria,
                   CAST(ISNULL(p.Saldo_tpg, 0) AS DECIMAL(18,2)) AS valor
            FROM dbo.ContasPagar p
            LEFT JOIN dbo.Historico h
                   ON h.Empresa_Hist = p.Empresa_tpg AND h.ID_Hist = p.Historico_tpg
            LEFT JOIN dbo.CCusto c
                   ON c.Empresa_CCus = p.Empresa_tpg AND c.ID_CCus = p.Custo_tpg
            WHERE p.Empresa_tpg = ?
              AND p.Saldo_tpg > 0
              AND p.Vencimento_tpg >= ?
              AND p.Vencimento_tpg <= ?
        ) t
        GROUP BY venc, categoria
        """
        titles: List[OpenTitleRecord] = []
        for r in self._query(sql_cr, (int(company), reference_date, horizon)):
            if r[0] is not None:
                titles.append(
                    OpenTitleRecord(
                        vencimento=r[0],
                        valor=_to_decimal(r[3]),
                        tipo="RECEBER",
                        categoria=str(r[1]).strip(),
                        qtd_titulos=int(r[2]),
                    )
                )
        for r in self._query(sql_cp, (int(company), reference_date, horizon)):
            if r[0] is not None:
                titles.append(
                    OpenTitleRecord(
                        vencimento=r[0],
                        valor=-abs(_to_decimal(r[3])),
                        tipo="PAGAR",
                        categoria=str(r[1]).strip(),
                        qtd_titulos=int(r[2]),
                    )
                )
        return titles

    def fetch_week_titles(
        self, start_date: date, end_date: date, company: int = 1, limit: int = 100
    ) -> dict:
        """Retorna os títulos individuais em aberto de uma semana com contraparte (Cliente/Fornecedor) e detalhe."""
        top_n = max(1, min(int(limit), 250))
        sql_cp = f"""
        SELECT TOP {top_n}
               CAST(p.Vencimento_tpg AS DATE) AS vencimento,
               CAST(p.Numero_Tpg AS NVARCHAR(30)) + '/' + CAST(p.Seq_tpg AS NVARCHAR(10)) AS documento,
               COALESCE(
                 NULLIF(LTRIM(RTRIM(f.Nome_For)), ''),
                 NULLIF(LTRIM(RTRIM(p.RazaoBenef_tpg)), ''),
                 'Fornecedor #' + CAST(p.Fornecedor_tpg AS NVARCHAR(20))
               ) AS contraparte,
               COALESCE(
                 NULLIF(LTRIM(RTRIM(h.descricao_hist)), ''),
                 NULLIF(LTRIM(RTRIM(c.descricao_ccus)), ''),
                 'Contas a Pagar'
               ) AS categoria,
               ISNULL(LTRIM(RTRIM(p.Complemento_tpg)), '') AS complemento,
               CAST(ISNULL(p.Saldo_tpg, 0) AS DECIMAL(18,2)) AS valor
        FROM dbo.ContasPagar p
        LEFT JOIN dbo.Fornecedor f
               ON f.Empresa_For = p.Empresa_tpg AND f.ID_for = p.Fornecedor_tpg
        LEFT JOIN dbo.Historico h
               ON h.Empresa_Hist = p.Empresa_tpg AND h.ID_Hist = p.Historico_tpg
        LEFT JOIN dbo.CCusto c
               ON c.Empresa_CCus = p.Empresa_tpg AND c.ID_CCus = p.Custo_tpg
        WHERE p.Empresa_tpg = ?
          AND p.Saldo_tpg > 0
          AND CAST(p.Vencimento_tpg AS DATE) >= ?
          AND CAST(p.Vencimento_tpg AS DATE) <= ?
        ORDER BY p.Vencimento_tpg ASC, p.Saldo_tpg DESC
        """
        sql_cr = f"""
        SELECT TOP {top_n}
               CAST(r.Vencimento_Trc AS DATE) AS vencimento,
               CAST(r.Numero_Trc AS NVARCHAR(30)) + '/' + CAST(r.Seq_Trc AS NVARCHAR(10)) AS documento,
               COALESCE(
                 NULLIF(LTRIM(RTRIM(cl.Nome_cli)), ''),
                 'Cliente #' + CAST(ISNULL(r.Cliente_Trc, 0) AS NVARCHAR(20))
               ) AS contraparte,
               ISNULL(LTRIM(RTRIM(cl.Cidade_cli)), '') + CASE WHEN cl.UF_cli IS NOT NULL AND LTRIM(RTRIM(cl.UF_cli)) <> '' THEN '/' + LTRIM(RTRIM(cl.UF_cli)) ELSE '' END AS origem,
               ISNULL(LTRIM(RTRIM(r.Obs_Trc)), '') AS complemento,
               CAST(ISNULL(r.Saldo_Trc, 0) AS DECIMAL(18,2)) AS valor
        FROM dbo.ContasReceber r
        LEFT JOIN dbo.Clientes cl
               ON cl.Empresa_Cli = r.Empresa_Trc AND cl.id_cli = r.Cliente_Trc
        WHERE r.Empresa_Trc = ?
          AND r.Saldo_Trc > 0
          AND CAST(r.Vencimento_Trc AS DATE) >= ?
          AND CAST(r.Vencimento_Trc AS DATE) <= ?
        ORDER BY r.Vencimento_Trc ASC, r.Saldo_Trc DESC
        """
        saidas = [
            {
                "vencimento": r[0].isoformat() if r[0] is not None else "",
                "documento": str(r[1]).strip(),
                "contraparte": str(r[2]).strip(),
                "categoria": str(r[3]).strip(),
                "complemento": str(r[4]).strip(),
                "valor": -abs(_to_decimal(r[5])),
            }
            for r in self._query(sql_cp, (int(company), start_date, end_date))
        ]
        entradas = [
            {
                "vencimento": r[0].isoformat() if r[0] is not None else "",
                "documento": str(r[1]).strip(),
                "contraparte": str(r[2]).strip(),
                "categoria": str(r[3]).strip() or "Recebimento de Cliente",
                "complemento": str(r[4]).strip(),
                "valor": abs(_to_decimal(r[5])),
            }
            for r in self._query(sql_cr, (int(company), start_date, end_date))
        ]
        return {"entradas": entradas, "saidas": saidas}

    def fetch_account_movements(
        self,
        month: str,
        company: int = 1,
        account_id: int | None = None,
        limit: int = 200,
    ) -> List[dict]:
        """Retorna o extrato real de movimentações bancárias (dbo.MovimentoConta) do mês."""
        start_dt, end_excl = _month_bounds(month, month)
        top_n = max(1, min(int(limit), 500))
        account_filter = "AND m.Conta_MCnt = ?" if account_id is not None else ""
        sql = f"""
        SELECT TOP {top_n}
               CAST(m.Data_MCnt AS DATE) AS data_mov,
               m.Conta_MCnt AS conta_id,
               ISNULL(LTRIM(RTRIM(ct.Descricao_cnt)), 'CONTA ' + CAST(m.Conta_MCnt AS NVARCHAR(20))) AS conta,
               ISNULL(m.Historico_MCnt, 0) AS hist_id,
               ISNULL(LTRIM(RTRIM(h.descricao_hist)), 'SEM HISTORICO') AS historico,
               ISNULL(LTRIM(RTRIM(cc.descricao_ccus)), '') AS ccusto,
               ISNULL(LTRIM(RTRIM(m.Documento_MCnt)), '') AS documento,
               ISNULL(LTRIM(RTRIM(m.Complemento_MCnt)), '') AS complemento,
               CAST(ISNULL(m.Valor_MCnt, 0) AS DECIMAL(18,2)) AS valor
        FROM dbo.MovimentoConta m
        LEFT JOIN dbo.Contas ct
               ON ct.Empresa_cnt = m.Empresa_Mcnt AND ct.Id_cnt = m.Conta_MCnt
        LEFT JOIN dbo.Historico h
               ON h.Empresa_Hist = m.Empresa_Mcnt AND h.ID_Hist = m.Historico_MCnt
        LEFT JOIN dbo.CCusto cc
               ON cc.Empresa_CCus = m.Empresa_Mcnt AND cc.ID_CCus = m.Custo_MCnt
        WHERE m.Empresa_Mcnt = ?
          AND m.Data_MCnt >= ?
          AND m.Data_MCnt < ?
          {account_filter}
        ORDER BY m.Data_MCnt DESC, ABS(m.Valor_MCnt) DESC
        """
        params: tuple = (int(company), start_dt, end_excl, int(account_id)) if account_id is not None else (int(company), start_dt, end_excl)
        return [
            {
                "data": r[0].isoformat() if r[0] is not None else "",
                "contaId": int(r[1]),
                "conta": str(r[2]).strip(),
                "historicoId": int(r[3]),
                "historico": str(r[4]).strip(),
                "ccusto": str(r[5]).strip(),
                "documento": str(r[6]).strip(),
                "complemento": str(r[7]).strip(),
                "valor": _to_decimal(r[8]),
            }
            for r in self._query(sql, params)
        ]

    def fetch_dre_inputs(
        self,
        start_month: str,
        end_month: str,
        catalog: MappingCatalog,
        company: int = 1,
    ) -> List[MonthlyDreInput]:
        # Busca 12 meses antes de start_month para permitir comparativos MoM e YoY
        s_year, s_mon = int(start_month[:4]), int(start_month[5:7])
        ext_start = f"{s_year - 1:04d}-{s_mon:02d}"
        start_dt, end_excl = _month_bounds(ext_start, end_month)

        sql_sales = """
        SELECT YEAR([Data]) AS ano, MONTH([Data]) AS mes,
               SUM(CASE WHEN [Operação] NOT LIKE 'DEVOLU%' THEN CAST([Valor Venda] AS DECIMAL(18,2)) ELSE 0 END) AS bruto,
               SUM(CASE WHEN [Operação] LIKE 'DEVOLU%' THEN CAST([Valor Venda] AS DECIMAL(18,2)) ELSE 0 END) AS devolucoes
        FROM Externo01.Vendas
        WHERE [Data] >= ? AND [Data] < ?
        GROUP BY YEAR([Data]), MONTH([Data])
        """
        sql_cmv_tax = """
        SELECT YEAR(Data_Mov) AS ano, MONTH(Data_Mov) AS mes,
               SUM(CAST(ISNULL(Icm_Mov, 0) + ISNULL(CustoPis_Mov, ISNULL(ValorPis_Mov, 0)) + ISNULL(CustoCofins_Mov, ISNULL(ValorCofins_Mov, 0)) + ISNULL(IPI_Mov, 0) AS DECIMAL(18,2))) AS impostos,
               SUM(CAST(ISNULL(Quantidade_Mov, 0) AS DECIMAL(18,4)) * CAST(ISNULL(CustoPro_Mov, 0) AS DECIMAL(18,4))) AS cmv_bruto,
               SUM(CASE
                     WHEN ISNULL(Icm_Mov, 0) > ISNULL(CustoIcm_Mov, 0)
                     THEN CAST(ISNULL(Icm_Mov, 0) - ISNULL(CustoIcm_Mov, 0) AS DECIMAL(18,2))
                     ELSE 0
                   END) AS credito_icm
        FROM dbo.Movimentacao
        WHERE Empresa_Mov = ?
          AND Operacao_Mov = 1
          AND Status_Mov = '0'
          AND Data_Mov >= ?
          AND Data_Mov < ?
        GROUP BY YEAR(Data_Mov), MONTH(Data_Mov)
        """
        sql_cp = """
        SELECT YEAR(Emissao_tpg) AS ano, MONTH(Emissao_tpg) AS mes,
               ISNULL(Historico_tpg, 0) AS hist_id,
               ISNULL(Custo_tpg, 0) AS ccusto_id,
               SUM(CAST(ISNULL(Valor_tpg, 0) AS DECIMAL(18,2))) AS total
        FROM dbo.ContasPagar
        WHERE Empresa_tpg = ?
          AND Emissao_tpg >= ?
          AND Emissao_tpg < ?
        GROUP BY YEAR(Emissao_tpg), MONTH(Emissao_tpg), ISNULL(Historico_tpg, 0), ISNULL(Custo_tpg, 0)
        """

        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="finance-dre") as pool:
            f_sales = pool.submit(self._query, sql_sales, (start_dt, end_excl))
            f_cmv_tax = pool.submit(self._query, sql_cmv_tax, (int(company), start_dt, end_excl))
            f_cp = pool.submit(self._query, sql_cp, (int(company), start_dt, end_excl))
            sales_rows = f_sales.result()
            cmv_tax_rows = f_cmv_tax.result()
            cp_rows = f_cp.result()

        sales_map: Dict[str, Tuple[Decimal, Decimal]] = {}
        for r in sales_rows:
            mes = f"{int(r[0]):04d}-{int(r[1]):02d}"
            sales_map[mes] = (_to_decimal(r[2]), _to_decimal(r[3]))

        cmv_tax_map: Dict[str, Tuple[Decimal, Decimal, Decimal]] = {}
        for r in cmv_tax_rows:
            mes = f"{int(r[0]):04d}-{int(r[1]):02d}"
            imp = -abs(_to_decimal(r[2]))
            cmv_bruto = abs(_to_decimal(r[3]))
            credito_icm = max(Decimal("0.00"), _to_decimal(r[4]))
            cmv_liquido = -max(Decimal("0.00"), cmv_bruto - credito_icm)
            cmv_tax_map[mes] = (imp, cmv_liquido, -cmv_bruto)

        exp_buckets: Dict[str, Dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: Decimal("0.00")))
        for r in cp_rows:
            mes = f"{int(r[0]):04d}-{int(r[1]):02d}"
            hist_id, ccusto_id, val = int(r[2]), int(r[3]), abs(_to_decimal(r[4]))
            rule = catalog.resolve("HISTORICO", hist_id) or catalog.resolve("CCUSTO", ccusto_id)
            linha = rule.linha_dre if rule else "nao_classificadas"
            if linha in ("cmv_compras", "impostos", "impostos_lucro", "recebimentos"):
                continue
            exp_buckets[mes][linha] -= val

        all_months = sorted(set(sales_map.keys()) | set(cmv_tax_map.keys()) | set(exp_buckets.keys()))
        results: List[MonthlyDreInput] = []
        for mes in all_months:
            bruto, devol = sales_map.get(mes, (Decimal("0.00"), Decimal("0.00")))
            imp, cmv_liq, cmv_bruto = cmv_tax_map.get(mes, (Decimal("0.00"), Decimal("0.00"), Decimal("0.00")))
            eb = exp_buckets[mes]
            results.append(
                MonthlyDreInput(
                    mes=mes,
                    receita_bruta=bruto,
                    devolucoes=devol,
                    impostos_sobre_vendas=imp,
                    cmv=cmv_liq,
                    cmv_bruto_nota=cmv_bruto,
                    desp_comerciais=eb["comerciais"],
                    desp_logisticas=eb["logisticas"],
                    desp_administrativas=eb["administrativas"],
                    desp_pessoal=eb["pessoal"],
                    desp_nao_classificadas=eb["nao_classificadas"],
                    resultado_financeiro=eb["resultado_financeiro"],
                )
            )
        return results

    def fetch_balance_sheet_raw(self, reference_date: date, company: int = 1) -> dict:
        sql_aging = """
        SELECT faixa, SUM(valor) AS total
        FROM (
            SELECT
              CASE
                WHEN Vencimento_Trc >= CAST(? AS DATE) THEN '0_A_VENCER'
                WHEN DATEDIFF(day, Vencimento_Trc, ?) BETWEEN 1 AND 30 THEN '1_1_30D'
                WHEN DATEDIFF(day, Vencimento_Trc, ?) BETWEEN 31 AND 90 THEN '2_31_90D'
                WHEN DATEDIFF(day, Vencimento_Trc, ?) BETWEEN 91 AND 180 THEN '3_91_180D'
                ELSE '4_MAIS_180D'
              END AS faixa,
              CAST(ISNULL(Saldo_Trc, 0) AS DECIMAL(18,2)) AS valor
            FROM dbo.ContasReceber
            WHERE Empresa_Trc = ? AND Saldo_Trc > 0
        ) t
        GROUP BY faixa
        """
        labels = {
            "0_A_VENCER": "A vencer",
            "1_1_30D": "1 a 30 dias",
            "2_31_90D": "31 a 90 dias",
            "3_91_180D": "91 a 180 dias",
            "4_MAIS_180D": "Acima de 180 dias",
        }
        sql_stock = """
        SELECT SUM(CASE WHEN ISNULL(estoque_pro, 0) > 0
                        THEN CAST(estoque_pro AS DECIMAL(18,2)) * CAST(ISNULL(CustoMedio_Pro, 0) AS DECIMAL(18,4))
                        ELSE 0 END)
        FROM dbo.Produtos
        WHERE Empresa_Pro = ? AND inativo_pro = 0
        """
        sql_cp = """
        SELECT SUM(CAST(ISNULL(Saldo_tpg, 0) AS DECIMAL(18,2)))
        FROM dbo.ContasPagar
        WHERE Empresa_tpg = ? AND Saldo_tpg > 0
        """
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="finance-bp") as pool:
            f_accounts = pool.submit(self.fetch_bank_accounts, company)
            f_aging = pool.submit(
                self._query,
                sql_aging,
                (reference_date, reference_date, reference_date, reference_date, int(company)),
            )
            f_stock = pool.submit(self._query, sql_stock, (int(company),))
            f_cp = pool.submit(self._query, sql_cp, (int(company),))
            accounts = f_accounts.result()
            aging_rows = f_aging.result()
            stock_rows = f_stock.result()
            cp_rows = f_cp.result()

        caixa = sum((a.saldo for a in accounts), Decimal("0.00"))
        aging_map = {str(r[0]): _to_decimal(r[1]) for r in aging_rows}
        aging = [
            AgingBucketInput(codigo=code, faixa=lbl, valor_bruto=aging_map.get(code, Decimal("0.00")))
            for code, lbl in labels.items()
        ]
        estoques = _to_decimal(stock_rows[0][0]) if stock_rows else Decimal("0.00")
        fornecedores = _to_decimal(cp_rows[0][0]) if cp_rows else Decimal("0.00")

        return {
            "caixa_e_bancos": caixa,
            "aging_recebiveis": aging,
            "estoques": estoques,
            "tributos_a_recuperar": Decimal("0.00"),
            "fornecedores": fornecedores,
            "obrigacoes_fiscais": Decimal("0.00"),
        }

    def fetch_working_capital_90d(self, reference_date: date, company: int = 1) -> dict:
        start_dt = reference_date - timedelta(days=90)
        sql_rec = """
        SELECT SUM(CAST([Valor Venda] AS DECIMAL(18,2)))
        FROM Externo01.Vendas
        WHERE [Data] >= ? AND [Data] <= ?
        """
        sql_cmv = """
        SELECT SUM(CAST(ISNULL(Quantidade_Mov, 0) AS DECIMAL(18,4)) * CAST(ISNULL(CustoPro_Mov, 0) AS DECIMAL(18,4)))
        FROM dbo.Movimentacao
        WHERE Empresa_Mov = ? AND Operacao_Mov = 1 AND Status_Mov = '0' AND Data_Mov >= ? AND Data_Mov <= ?
        """
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="finance-wc") as pool:
            f_rec = pool.submit(self._query, sql_rec, (start_dt, reference_date))
            f_cmv = pool.submit(self._query, sql_cmv, (int(company), start_dt, reference_date))
            rec_rows = f_rec.result()
            cmv_rows = f_cmv.result()
        return {
            "receita_90d": _to_decimal(rec_rows[0][0]) if rec_rows else Decimal("0.00"),
            "cmv_90d": _to_decimal(cmv_rows[0][0]) if cmv_rows else Decimal("0.00"),
        }
