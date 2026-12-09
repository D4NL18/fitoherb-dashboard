"""Schemas Pydantic v2 da API do módulo Financeiro (envelope data/meta)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class _CamelSchema(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class FinanceMeta(_CamelSchema):
    version: str = "1.0.0"
    gerencial: bool = True
    aviso: str = "Gerencial — não contábil"
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    company: int = 1


class FinanceEnvelope(_CamelSchema):
    data: Any
    meta: FinanceMeta = Field(default_factory=FinanceMeta)


class SuggestEntryPayload(_CamelSchema):
    fonte: str = Field(min_length=1, max_length=20)
    codigo: int
    descricao: str = Field(min_length=1, max_length=200)
    tipo_movimento: str = Field(default="SAIDA", max_length=15)


class SuggestClassificationsRequest(_CamelSchema):
    chaves: List[SuggestEntryPayload] = Field(min_length=1, max_length=150)


class ApprovalEntryPayload(_CamelSchema):
    fonte: str
    codigo: int
    grupo_dfc: str
    linha_dre: str
    grupo_balanco: Optional[str] = "nao_classificado"


class ApproveClassificationsRequest(_CamelSchema):
    aprovacoes: List[ApprovalEntryPayload] = Field(min_length=1, max_length=100)
