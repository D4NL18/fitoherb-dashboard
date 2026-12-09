"""Testes TDD do domínio financeiro puro (P-150..P-165; ADR-009)."""
from datetime import date
from decimal import Decimal
import pytest

from src.modules.finance.domain.account_mapping import (
    ClassificationRule,
    MappingCatalog,
    sanitize_erp_description,
)
from src.modules.finance.domain.balance_sheet import (
    AgingBucketInput,
    BalanceSheetInput,
    compute_balance_sheet,
)
from src.modules.finance.domain.cash_flow import (
    BankAccountBalance,
    CashMovementRecord,
    OpenTitleRecord,
    compute_direct_cash_flow,
    compute_cash_flow_projection,
)
from src.modules.finance.domain.income_statement import (
    MonthlyDreInput,
    compute_income_statement,
)
from src.modules.finance.domain.reconciliation import (
    compute_dfc_dre_reconciliation,
)
from src.modules.finance.domain.working_capital import (
    WorkingCapitalInput,
    compute_working_capital,
)


class TestDecimalPrecisionAndSanitization:
    def test_sanitize_erp_description_strips_pii_and_truncates(self):
        raw = "PAGTO CPF 123.456.789-00 CNPJ 12.345.678/0001-99 email teste@fitoherb.com.br fone (85) 99999-1234 " + ("X" * 200)
        cleaned = sanitize_erp_description(raw)
        assert "123.456.789-00" not in cleaned
        assert "12.345.678/0001-99" not in cleaned
        assert "teste@fitoherb.com.br" not in cleaned
        assert "99999-1234" not in cleaned
        assert len(cleaned) <= 120

    def test_mapping_overlay_overrides_base_rule(self):
        base = {
            "HISTORICO:20112": ClassificationRule(
                fonte="HISTORICO", codigo=20112, grupo_dfc="NAO_CLASSIFICADO", linha_dre="nao_classificadas", origem="YAML"
            )
        }
        overlay = {
            "HISTORICO:20112": ClassificationRule(
                fonte="HISTORICO", codigo=20112, grupo_dfc="FCO", linha_dre="administrativas", origem="GCS_APROVADO"
            )
        }
        catalog = MappingCatalog.from_layers(base, overlay)
        rule = catalog.resolve("HISTORICO", 20112)
        assert rule is not None
        assert rule.grupo_dfc == "FCO"
        assert rule.linha_dre == "administrativas"
        assert rule.origem == "GCS_APROVADO"


class TestDirectCashFlowAndProjection:
    def test_direct_cash_flow_decimal_precision_and_balance_property(self):
        # 1000 lançamentos de R$ 0,01 onde float acumularia erro binário
        catalog = MappingCatalog.from_layers(
            {
                "HISTORICO:10": ClassificationRule("HISTORICO", 10, "FCO", "recebimentos", origem="YAML"),
                "HISTORICO:20901": ClassificationRule("HISTORICO", 20901, "FCO", "fornecedores", origem="YAML"),
                "HISTORICO:342": ClassificationRule("HISTORICO", 342, "FCI", "investimentos", origem="YAML"),
            },
            {},
        )
        movements = [
            CashMovementRecord(mes="2026-11", historico_id=10, descricao="RECEBIMENTO", valor=Decimal("0.01"))
            for _ in range(1000)
        ] + [
            CashMovementRecord(mes="2026-11", historico_id=20901, descricao="COMPRA", valor=Decimal("-4.50")),
            CashMovementRecord(mes="2026-11", historico_id=342, descricao="INVEST", valor=Decimal("-1.50")),
            CashMovementRecord(mes="2026-11", historico_id=99999, descricao="SEM MAPA", valor=Decimal("-0.50")),
        ]
        accounts = [BankAccountBalance(id=1, descricao="CAIXA", saldo=Decimal("103.50"), ultima_movimentacao="2026-11-30")]

        result = compute_direct_cash_flow(
            movements=movements,
            accounts=accounts,
            initial_balance=Decimal("100.00"),
            catalog=catalog,
            tolerance=Decimal("1.00"),
        )

        assert len(result.meses) == 1
        m = result.meses[0]
        assert m.saldo_inicial == Decimal("100.00")
        assert m.fco == Decimal("5.50")  # 10.00 - 4.50
        assert m.fci == Decimal("-1.50")
        assert m.fcf == Decimal("0.00")
        assert m.nao_classificado == Decimal("-0.50")
        assert m.variacao_liquida == Decimal("3.50")
        assert m.saldo_final == Decimal("103.50")
        assert m.saldo_inicial + m.variacao_liquida == m.saldo_final
        assert result.controle_reconciliacao.fechou is True
        assert result.controle_reconciliacao.diferenca == Decimal("0.00")
        # 0.50 / (10.00 + 4.50 + 1.50 + 0.50 = 16.50) = 3.03% > 2% -> alerta True
        assert m.alerta_nao_classificado is True

    def test_cash_flow_projection_nominal_vs_conservador_detects_negative_week(self):
        ref = date(2026, 12, 7)
        titles = [
            OpenTitleRecord(vencimento=date(2026, 12, 9), valor=Decimal("1000.00"), tipo="RECEBER"),
            OpenTitleRecord(vencimento=date(2026, 12, 10), valor=Decimal("-1500.00"), tipo="PAGAR"),
        ]
        nominal = compute_cash_flow_projection(
            initial_balance=Decimal("400.00"),
            titles=titles,
            reference_date=ref,
            weeks=4,
            scenario="nominal",
        )
        assert nominal.semanas[0].entradas_previstas == Decimal("1000.00")
        assert nominal.semanas[0].saidas_previstas == Decimal("-1500.00")
        assert nominal.semanas[0].saldo_acumulado == Decimal("-100.00")
        assert nominal.semanas[0].alerta_negativo is True
        assert len(nominal.semanas_negativas) >= 1
        assert sum((l.valor for l in nominal.semanas[0].linhas if l.tipo == "ENTRADA"), Decimal("0.00")) == Decimal("1000.00")
        assert sum((l.valor for l in nominal.semanas[0].linhas if l.tipo == "SAIDA"), Decimal("0.00")) == Decimal("-1500.00")
        assert len(nominal.semanas[0].dias) == 2

        conservador = compute_cash_flow_projection(
            initial_balance=Decimal("400.00"),
            titles=titles,
            reference_date=ref,
            weeks=4,
            scenario="conservador",
            delay_days=7,
            haircut_pct=Decimal("10.00"),
        )
        # No conservador, recebível atrasa 7 dias (vai para semana 2) e sofre haircut de 10% (900.00)
        assert conservador.semanas[0].entradas_previstas == Decimal("0.00")
        assert conservador.semanas[0].saldo_acumulado == Decimal("-1100.00")
        assert conservador.semanas[1].entradas_previstas == Decimal("900.00")


class TestIncomeStatement:
    def test_dre_full_cascade_margins_and_mom_yoy(self):
        inputs = [
            MonthlyDreInput(
                mes="2025-11",
                receita_bruta=Decimal("900000.00"),
                devolucoes=Decimal("-10000.00"),
                impostos_sobre_vendas=Decimal("-130000.00"),
                cmv=Decimal("-450000.00"),
                desp_comerciais=Decimal("-30000.00"),
                desp_logisticas=Decimal("-40000.00"),
                desp_administrativas=Decimal("-50000.00"),
                desp_pessoal=Decimal("-70000.00"),
                desp_nao_classificadas=Decimal("0.00"),
                resultado_financeiro=Decimal("-5000.00"),
            ),
            MonthlyDreInput(
                mes="2026-10",
                receita_bruta=Decimal("950000.00"),
                devolucoes=Decimal("-10000.00"),
                impostos_sobre_vendas=Decimal("-140000.00"),
                cmv=Decimal("-480000.00"),
                desp_comerciais=Decimal("-35000.00"),
                desp_logisticas=Decimal("-45000.00"),
                desp_administrativas=Decimal("-55000.00"),
                desp_pessoal=Decimal("-75000.00"),
                desp_nao_classificadas=Decimal("-1000.00"),
                resultado_financeiro=Decimal("-4000.00"),
            ),
            MonthlyDreInput(
                mes="2026-11",
                receita_bruta=Decimal("1000000.00"),
                devolucoes=Decimal("-10000.00"),
                impostos_sobre_vendas=Decimal("-150000.00"),
                cmv=Decimal("-500000.00"),
                desp_comerciais=Decimal("-40000.00"),
                desp_logisticas=Decimal("-50000.00"),
                desp_administrativas=Decimal("-60000.00"),
                desp_pessoal=Decimal("-80000.00"),
                desp_nao_classificadas=Decimal("-5000.00"),
                resultado_financeiro=Decimal("-5000.00"),
            ),
        ]
        dre = compute_income_statement(inputs, regime="presumido", visible_months=["2026-10", "2026-11"])
        nov = dre.meses[-1]
        assert nov.mes == "2026-11"
        assert nov.receita_liquida == Decimal("840000.00")
        assert nov.lucro_bruto == Decimal("340000.00")
        assert nov.margem_bruta_pct == Decimal("40.48")
        assert nov.despesas_operacionais.total == Decimal("-235000.00")
        assert nov.ebitda == Decimal("105000.00")
        assert nov.depreciacao_amortizacao == Decimal("0.00")
        assert nov.ebit == Decimal("105000.00")
        assert nov.lair == Decimal("100000.00")
        # Presumido: 3.39% (2.17% IRPJ + 1.22% CSLL) sobre ROL = 28476.00 (negativo)
        assert nov.irpj_csll_estimado == Decimal("-28476.00")
        assert nov.lucro_liquido == Decimal("71524.00")
        # MoM: (840000 - 800000) / 800000 = +5.00%
        assert nov.variacao_mom_receita_pct == Decimal("5.00")
        # YoY: (840000 - 760000) / 760000 = +10.53%
        assert nov.variacao_yoy_receita_pct == Decimal("10.53")


class TestBalanceSheetWorkingCapitalAndReconciliation:
    def test_balance_sheet_pdd_and_residual_pl_closes_equation(self):
        inp = BalanceSheetInput(
            data_referencia=date(2026, 12, 9),
            caixa_e_bancos=Decimal("500000.00"),
            aging_recebiveis=[
                AgingBucketInput("0_A_VENCER", "A vencer", Decimal("700000.00")),
                AgingBucketInput("1_1_30D", "1 a 30 dias", Decimal("100000.00")),
                AgingBucketInput("4_MAIS_180D", "Acima de 180 dias", Decimal("50000.00")),
            ],
            estoques=Decimal("600000.00"),
            tributos_a_recuperar=Decimal("0.00"),
            fornecedores=Decimal("900000.00"),
            obrigacoes_fiscais=Decimal("0.00"),
        )
        bp = compute_balance_sheet(inp)
        # PDD: 0% de 700k (0) + 1% de 100k (1000) + 100% de 50k (50000) = -51000.00
        assert bp.ativo_circulante.pdd_estimada == Decimal("-51000.00")
        assert bp.ativo_circulante.contas_a_receber_liquido == Decimal("799000.00")
        assert bp.total_ativo == Decimal("1899000.00")
        assert bp.total_passivo == Decimal("900000.00")
        assert bp.pl_residuo == Decimal("999000.00")
        assert bp.equacao_fechada is True
        assert bp.imobilizado is None
        assert bp.emprestimos is None
        assert bp.capital_social is None

    def test_working_capital_cycle_and_ncg(self):
        wc = compute_working_capital(
            WorkingCapitalInput(
                contas_a_receber_liquido=Decimal("600000.00"),
                estoques=Decimal("450000.00"),
                fornecedores=Decimal("300000.00"),
                receita_90d=Decimal("1800000.00"),
                cmv_90d=Decimal("900000.00"),
                window_days=90,
            )
        )
        assert wc.pmr_dias == Decimal("30.00")
        assert wc.pme_dias == Decimal("45.00")
        assert wc.pmp_dias == Decimal("30.00")
        assert wc.ciclo_operacional_dias == Decimal("75.00")
        assert wc.ciclo_financeiro_dias == Decimal("45.00")
        assert wc.ncg == Decimal("750000.00")

    def test_dfc_dre_reconciliation_exposes_difference(self):
        rec = compute_dfc_dre_reconciliation(
            mes="2026-11",
            fco_direto=Decimal("120000.00"),
            ebitda=Decimal("105000.00"),
            delta_ncg=Decimal("-10000.00"),
        )
        # EBITDA - delta_ncg = 105000 - (-10000) = 115000; dif = 120000 - 115000 = 5000
        assert rec.fco_indireto_estimado == Decimal("115000.00")
        assert rec.diferenca_reconciliacao == Decimal("5000.00")
