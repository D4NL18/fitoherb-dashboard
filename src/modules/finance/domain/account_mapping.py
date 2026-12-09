"""De-para de classificação gerencial e sanitização Zero-PII (P-153, P-165, ADR-009 D2/D9)."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, Literal, Optional

FonteClassificacao = Literal["HISTORICO", "CCUSTO"]
GrupoDfcLiteral = Literal["FCO", "FCI", "FCF", "NAO_CLASSIFICADO"]
LinhaDreLiteral = Literal[
    "recebimentos",
    "cmv_compras",
    "comerciais",
    "logisticas",
    "administrativas",
    "pessoal",
    "resultado_financeiro",
    "impostos",
    "impostos_lucro",
    "nao_classificadas",
]
GrupoBalancoLiteral = Literal[
    "caixa",
    "contas_a_receber",
    "estoques",
    "tributos_a_recuperar",
    "fornecedores",
    "obrigacoes_fiscais",
    "passivo_circulante_outros",
    "nao_classificado",
]

VALID_FONTES = {"HISTORICO", "CCUSTO"}
VALID_GRUPOS_DFC = {"FCO", "FCI", "FCF", "NAO_CLASSIFICADO"}
VALID_LINHAS_DRE = {
    "recebimentos",
    "cmv_compras",
    "comerciais",
    "logisticas",
    "administrativas",
    "pessoal",
    "resultado_financeiro",
    "impostos",
    "impostos_lucro",
    "nao_classificadas",
}
VALID_GRUPOS_BALANCO = {
    "caixa",
    "contas_a_receber",
    "estoques",
    "tributos_a_recuperar",
    "fornecedores",
    "obrigacoes_fiscais",
    "passivo_circulante_outros",
    "nao_classificado",
}

_CNPJ_RE = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
_CPF_RE = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?:\+?55\s*)?(?:\(\d{2}\)\s*|\b\d{2}\s*)?\d{4,5}-\d{4}\b")
_WHITESPACE_RE = re.compile(r"\s+")

MAX_ERP_DESC_LEN = 120


def sanitize_erp_description(text: Optional[str]) -> str:
    """Remove padrões de PII (CPF, CNPJ, e-mail, telefone) e limita o tamanho antes de enviar ao LLM."""
    if not text:
        return "SEM DESCRICAO"
    cleaned = _CNPJ_RE.sub("[DOC]", str(text))
    cleaned = _CPF_RE.sub("[DOC]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL]", cleaned)
    cleaned = _PHONE_RE.sub("[TEL]", cleaned)
    cleaned = cleaned.replace("<", " ").replace(">", " ")
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if len(cleaned) > MAX_ERP_DESC_LEN:
        cleaned = cleaned[:MAX_ERP_DESC_LEN].rstrip()
    return cleaned or "SEM DESCRICAO"


def build_mapping_key(fonte: str, codigo: int) -> str:
    return f"{fonte.upper()}:{int(codigo)}"


@dataclass(frozen=True)
class ClassificationRule:
    fonte: str
    codigo: int
    grupo_dfc: str
    linha_dre: str
    grupo_balanco: str = "nao_classificado"
    origem: str = "YAML"

    @property
    def key(self) -> str:
        return build_mapping_key(self.fonte, self.codigo)


class MappingCatalog:
    """Catálogo imutável de regras de de-para (camada base Git + overlay GCS)."""

    def __init__(self, rules: Dict[str, ClassificationRule]) -> None:
        self._rules = dict(rules)

    @classmethod
    def from_layers(
        cls,
        base: Dict[str, ClassificationRule],
        overlay: Dict[str, ClassificationRule],
    ) -> "MappingCatalog":
        merged = dict(base)
        merged.update(overlay)
        return cls(merged)

    def resolve(self, fonte: str, codigo: int) -> Optional[ClassificationRule]:
        return self._rules.get(build_mapping_key(fonte, codigo))

    def all_rules(self) -> Dict[str, ClassificationRule]:
        return dict(self._rules)
