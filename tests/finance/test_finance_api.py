"""Testes de contrato da API REST do módulo Financeiro (/api/v1/finance/*)."""
from datetime import date
from decimal import Decimal
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.modules.finance.api.router import finance_router, get_finance_service
from src.modules.finance.api.error_handlers import register_finance_error_handlers
from src.modules.finance.domain.account_mapping import ClassificationRule, MappingCatalog
from src.modules.finance.domain.balance_sheet import AgingBucketInput
from src.modules.finance.domain.cash_flow import (
    BankAccountBalance,
    CashMovementRecord,
    OpenTitleRecord,
)
from src.modules.finance.domain.income_statement import MonthlyDreInput
from src.modules.finance.service.classification_ai_client import (
    AiClassificationResult,
    AiSuggestionItem,
)
from src.modules.finance.service.finance_service import FinanceService


class _FakeFinanceRepository:
    def fetch_bank_accounts(self, company: int = 1):
        return [BankAccountBalance(id=1, descricao="CAIXA", saldo=Decimal("500000.00"), ultima_movimentacao="2026-12-09")]

    def fetch_initial_balance_before(self, start_month: str, company: int = 1) -> Decimal:
        return Decimal("450000.00")

    def fetch_cash_movements(self, start_month: str, end_month: str, company: int = 1):
        return [
            CashMovementRecord(mes="2026-11", historico_id=10, descricao="RECEBIMENTO", valor=Decimal("100000.00")),
            CashMovementRecord(mes="2026-11", historico_id=20112, descricao="DIVERSOS", valor=Decimal("-50000.00")),
        ]

    def fetch_open_titles(self, reference_date: date, weeks: int, company: int = 1):
        return [
            OpenTitleRecord(vencimento=date(2026, 12, 10), valor=Decimal("150000.00"), tipo="RECEBER"),
            OpenTitleRecord(vencimento=date(2026, 12, 11), valor=Decimal("-120000.00"), tipo="PAGAR"),
        ]

    def fetch_dre_inputs(self, start_month: str, end_month: str, catalog: MappingCatalog, company: int = 1):
        return [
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
            )
        ]

    def fetch_balance_sheet_raw(self, reference_date: date, company: int = 1):
        return {
            "caixa_e_bancos": Decimal("500000.00"),
            "aging_recebiveis": [AgingBucketInput("0_A_VENCER", "A vencer", Decimal("700000.00"))],
            "estoques": Decimal("600000.00"),
            "tributos_a_recuperar": Decimal("0.00"),
            "fornecedores": Decimal("900000.00"),
            "obrigacoes_fiscais": Decimal("0.00"),
        }

    def fetch_working_capital_90d(self, reference_date: date, company: int = 1):
        return {
            "receita_90d": Decimal("1800000.00"),
            "cmv_90d": Decimal("900000.00"),
        }


class _FakeMappingStore:
    def __init__(self):
        self.saved = []

    def load_catalog(self) -> MappingCatalog:
        return MappingCatalog.from_layers(
            {
                "HISTORICO:10": ClassificationRule("HISTORICO", 10, "FCO", "recebimentos", "caixa", "YAML"),
            },
            {},
        )

    def save_approvals(self, rules):
        self.saved.extend(rules)
        return "local"


class _FakeAiClient:
    async def suggest_classifications(self, entries):
        return AiClassificationResult(
            modelo="gemini-4-hydrogen",
            sugestoes=[
                AiSuggestionItem(
                    chave=f"{e.fonte}:{e.codigo}",
                    fonte=e.fonte,
                    codigo=e.codigo,
                    descricao_sanitizada=e.descricao,
                    demonstracao="DRE",
                    grupo_dfc="FCO",
                    linha_dre="administrativas",
                    grupo_balanco="passivo_circulante_outros",
                    confianca="MEDIA",
                    justificativa="Despesa administrativa genérica.",
                    status="PENDENTE_APROVACAO",
                )
                for e in entries
            ],
        )


def _build_client():
    app = FastAPI()
    app.include_router(finance_router, prefix="/api/v1")
    register_finance_error_handlers(app)
    service = FinanceService(
        repository=_FakeFinanceRepository(),
        mapping_store=_FakeMappingStore(),
        ai_client=_FakeAiClient(),
    )
    app.dependency_overrides[get_finance_service] = lambda: service
    return TestClient(app)


def test_cash_flow_and_projection_contract():
    client = _build_client()
    r = client.get("/api/v1/finance/cash-flow?from=2026-11&to=2026-11")
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["gerencial"] is True
    assert "Gerencial" in body["meta"]["aviso"]
    assert body["data"]["meses"][0]["mes"] == "2026-11"

    r_proj = client.get("/api/v1/finance/cash-flow/projection?weeks=13&scenario=nominal")
    assert r_proj.status_code == 200
    assert len(r_proj.json()["data"]["semanas"]) == 13


def test_income_statement_balance_sheet_working_capital_and_reconciliation():
    client = _build_client()
    r_dre = client.get("/api/v1/finance/income-statement?from=2026-11&to=2026-11&regime=presumido")
    assert r_dre.status_code == 200
    assert r_dre.json()["data"]["meses"][0]["ebitda"] == 105000.0

    r_bp = client.get("/api/v1/finance/balance-sheet")
    assert r_bp.status_code == 200
    assert r_bp.json()["data"]["equacaoFechada"] is True
    assert r_bp.json()["data"]["ativo"]["naoCirculante"]["imobilizado"] is None

    r_wc = client.get("/api/v1/finance/working-capital")
    assert r_wc.status_code == 200
    assert "cicloFinanceiroDias" in r_wc.json()["data"]

    r_rec = client.get("/api/v1/finance/reconciliation?from=2026-11&to=2026-11")
    assert r_rec.status_code == 200
    assert len(r_rec.json()["data"]["chavesPendentes"]) == 1
    assert r_rec.json()["data"]["chavesPendentes"][0]["codigo"] == 20112


def test_ai_suggest_and_approve_endpoints_and_validation_errors():
    client = _build_client()
    r_sug = client.post(
        "/api/v1/finance/classifications/suggest",
        json={"chaves": [{"fonte": "HISTORICO", "codigo": 20112, "descricao": "DIVERSOS", "tipoMovimento": "SAIDA"}]},
    )
    assert r_sug.status_code == 200
    assert r_sug.json()["data"]["modelo"] == "gemini-4-hydrogen"

    r_app = client.post(
        "/api/v1/finance/classifications/approve",
        json={
            "aprovacoes": [
                {
                    "fonte": "HISTORICO",
                    "codigo": 20112,
                    "grupoDfc": "FCO",
                    "linhaDre": "administrativas",
                    "grupoBalanco": "passivo_circulante_outros",
                }
            ]
        },
    )
    assert r_app.status_code == 200
    assert r_app.json()["data"]["salvas"] == 1

    # FIN-001: período inválido (from > to)
    r_err = client.get("/api/v1/finance/cash-flow?from=2026-12&to=2026-01")
    assert r_err.status_code == 400
    assert r_err.json()["error"]["code"] == "FIN-001"

    # FIN-002: regime inválido
    r_err2 = client.get("/api/v1/finance/income-statement?from=2026-11&to=2026-11&regime=invalido")
    assert r_err2.status_code == 400
    assert r_err2.json()["error"]["code"] == "FIN-002"
