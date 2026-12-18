"""Exceções de domínio do Dashboard Mensal de Vendedores (DSV-001..DSV-006)."""
from __future__ import annotations

from typing import Any, Dict, Optional


class ErroDashboard(Exception):
    """Base das exceções de domínio do Dashboard Mensal de Vendedores."""

    codigo: str = "DSV-000"
    status_http: int = 422

    def __init__(self, mensagem: str, meta: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.meta: Dict[str, Any] = meta or {}


class MesInvalido(ErroDashboard):
    """Mês fora do formato AAAA-MM, abaixo do mínimo ou no futuro."""

    codigo = "DSV-001"


class FornecedorInexistente(ErroDashboard):
    """Fornecedor foco sem venda nos últimos 12 meses; desconhecidos em meta.desconhecidos."""

    codigo = "DSV-002"


class BancoIndisponivel(ErroDashboard):
    """Falha ao conectar ou consultar o ERP. Mensagem fixa sem detalhes do driver."""

    codigo = "DSV-003"
    status_http = 502


class SemVendedores(ErroDashboard):
    """Nenhum vendedor com meta ou venda no mês de referência."""

    codigo = "DSV-004"
    status_http = 404


class FocoInvalido(ErroDashboard):
    """Lista de fornecedores foco vazia ou acima do teto técnico."""

    codigo = "DSV-005"


class CorpoInvalido(ErroDashboard):
    """Campo do corpo fora do contrato; nomes dos campos em meta.campos."""

    codigo = "DSV-006"
