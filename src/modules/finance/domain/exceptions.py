"""Exceções semânticas do módulo Financeiro (FIN-001 a FIN-006)."""


class FinanceError(Exception):
    code: str = "FIN-006"
    status_code: int = 500
    default_message: str = "Erro interno ao processar demonstrações financeiras."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class FinanceInvalidPeriodError(FinanceError):
    code = "FIN-001"
    status_code = 400
    default_message = "Período inválido. Verifique o formato (YYYY-MM), ordem (from <= to) e limite máximo de 24 meses."


class FinanceInvalidParamError(FinanceError):
    code = "FIN-002"
    status_code = 400
    default_message = "Parâmetro inválido para consulta financeira."


class FinanceInvalidApprovalError(FinanceError):
    code = "FIN-003"
    status_code = 400
    default_message = "Classificação inválida. Informe grupos e linhas pertencentes ao plano gerencial."


class FinanceAiUnavailableError(FinanceError):
    code = "FIN-004"
    status_code = 503
    default_message = "Serviço de classificação por IA (gemini-4-hydrogen) indisponível no momento."


class FinanceDatabaseUnavailableError(FinanceError):
    code = "FIN-005"
    status_code = 503
    default_message = "Banco de dados do ERP indisponível no momento."
