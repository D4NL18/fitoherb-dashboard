"""Exceções de domínio da Área do Vendedor."""
from __future__ import annotations


class SellerDomainError(Exception):
    """Erro base de domínio do módulo seller."""

    def __init__(self, message: str, code: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class InvalidPeriodError(SellerDomainError):
    """Parâmetro de mês ou filtro inválido (HTTP 400)."""

    def __init__(self, message: str = "Parâmetro de período inválido. Use o formato YYYY-MM.") -> None:
        super().__init__(message=message, code="SLR-001", status_code=400)


class SellerForbiddenError(SellerDomainError):
    """Tentativa de acesso fora da carteira do vendedor (HTTP 403, anti-IDOR)."""

    def __init__(self, message: str = "Acesso negado: recurso fora da carteira do vendedor.") -> None:
        super().__init__(message=message, code="SLR-003", status_code=403)


class SellerNotFoundError(SellerDomainError):
    """Vendedor não encontrado (HTTP 404)."""

    def __init__(self, message: str = "Vendedor não encontrado.") -> None:
        super().__init__(message=message, code="SLR-004", status_code=404)


class CustomerNotFoundError(SellerDomainError):
    """Cliente não encontrado na carteira (HTTP 404)."""

    def __init__(self, message: str = "Cliente não encontrado.") -> None:
        super().__init__(message=message, code="SLR-005", status_code=404)


class SellerDatabaseUnavailableError(SellerDomainError):
    """ERP indisponível em produção (fail-closed HTTP 503)."""

    def __init__(self, message: str = "Base de dados do ERP indisponível no momento. Tente novamente em instantes.") -> None:
        super().__init__(message=message, code="SLR-503", status_code=503)
