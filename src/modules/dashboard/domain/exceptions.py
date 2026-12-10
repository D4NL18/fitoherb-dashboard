"""Exceções de domínio do Dashboard de Vendas com códigos DSH-001..DSH-006 (contrato dashboard-vendas.md)."""
from typing import Sequence, Tuple


class DashboardDomainError(Exception):
    """Base das exceções do módulo; mensagens fixas, sem eco de valores recebidos."""

    code: str = "DSH-001"
    status_code: int = 400
    default_message: str = "Parâmetros inválidos."

    def __init__(self, fields: Sequence[str] = (), message: str | None = None) -> None:
        self.message = message or self.default_message
        self.fields: Tuple[str, ...] = tuple(fields)
        super().__init__(self.message)


class InvalidParametersError(DashboardDomainError):
    """DSH-001: period/date/limit/q/metric inválidos; data futura ou anterior a 2025-01-07."""

    code = "DSH-001"
    status_code = 400
    default_message = "Parâmetros de consulta inválidos."


class InvalidGoalError(DashboardDomainError):
    """DSH-002: meta fora dos limites (valor <= 0, > 100 mi, mês fora da janela)."""

    code = "DSH-002"
    status_code = 400
    default_message = "Meta inválida: informe valor entre R$ 0,01 e R$ 100 milhões em um mês dentro da janela permitida."


class GoalVersionConflictError(DashboardDomainError):
    """DSH-003: a meta foi alterada por outra pessoa (expectedVersion divergente)."""

    code = "DSH-003"
    status_code = 409
    default_message = "A meta foi alterada por outra pessoa. Recarregue e tente novamente."


class DatabaseUnavailableError(DashboardDomainError):
    """DSH-004: banco do ERP indisponível."""

    code = "DSH-004"
    status_code = 503
    default_message = "Banco de dados do ERP indisponível no momento."


class GoalStoreUnavailableError(DashboardDomainError):
    """DSH-005: falha ao ler/gravar as metas (GCS)."""

    code = "DSH-005"
    status_code = 503
    default_message = "Não foi possível ler ou gravar as metas no momento."


class QueryTimeoutError(DashboardDomainError):
    """DSH-006: consulta excedeu o tempo limite."""

    code = "DSH-006"
    status_code = 504
    default_message = "A consulta demorou mais que o permitido. Tente um período menor."
