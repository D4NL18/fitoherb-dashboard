"""
Cliente assíncrono para investigação qualitativa de sazonalidade via LLM (P-170 a P-172; ADR-010 DA-04).

Usa exclusivamente `httpx.AsyncClient` (zero novas dependências pesadas no container Cloud Run).
- Provedor padrão: Google Gemini (`gemini-4-hydrogen`) com Google Search Grounding e header `x-goog-api-key`.
- Provedor opcional: OpenAI (`LLM_PROVIDER=openai`).
- Validação estrita de saída via Pydantic v2 e tradução de qualquer falha para `SeasonalityAiUnavailableError` (`SEA-004`).
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any, List, Literal, Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic.alias_generators import to_camel

from src.modules.analytics.domain.exceptions import SeasonalityAiUnavailableError
from src.modules.analytics.domain.seasonality import LLM_REQUEST_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)

DEFAULT_LLM_PROVIDER = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_ENABLE_SEARCH = True

LLM_TEMPERATURE = 0.1
LLM_MAX_OUTPUT_TOKENS = 4096
LLM_GEMINI_THINKING_BUDGET = 512
MAX_AI_SOURCES = 8

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

AiFactorCategoryLiteral = Literal["CLIMA", "EVENTOS_CALENDARIO", "POLITICA_ECONOMIA", "MERCADO_PRODUTO"]
AiHypothesisConfidenceLiteral = Literal["ALTA", "MEDIA", "BAIXA"]

_CODE_FENCE = "```"
_ALLOWED_URL_PREFIXES = ("http://", "https://")


class _AiCamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class AiProductProfilePayload(_AiCamelModel):
    resumo: str = Field(min_length=1)
    principio_ativo_ou_composicao: str = Field(min_length=1)
    finalidade: str = Field(min_length=1)
    perfil_consumo: str = Field(min_length=1)


class AiExplanatoryFactorPayload(_AiCamelModel):
    categoria: AiFactorCategoryLiteral
    titulo: str = Field(min_length=1)
    descricao: str = Field(min_length=1)
    meses_impactados: List[int] = Field(default_factory=list)
    confianca_hipoteses: AiHypothesisConfidenceLiteral = "MEDIA"


class AiSourceItem(_AiCamelModel):
    titulo: str = Field(min_length=1)
    url: str = Field(min_length=1)


class SeasonalityAiPayloadSchema(_AiCamelModel):
    perfil_produto: AiProductProfilePayload
    resumo_sazonal: str = Field(min_length=1)
    fatores_explicativos: List[AiExplanatoryFactorPayload] = Field(default_factory=list)
    recomendacoes: List[str] = Field(default_factory=list)
    aviso_metodologico: str = Field(min_length=1)


@dataclass(frozen=True)
class AiClientResult:
    payload: SeasonalityAiPayloadSchema
    fontes: List[AiSourceItem]
    modelo: str


def _parse_bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_timeout_env() -> float:
    raw = os.getenv("LLM_REQUEST_TIMEOUT_SECONDS")
    if not raw:
        return float(LLM_REQUEST_TIMEOUT_SECONDS)
    try:
        val = float(raw)
        return val if val > 0 else float(LLM_REQUEST_TIMEOUT_SECONDS)
    except ValueError:
        return float(LLM_REQUEST_TIMEOUT_SECONDS)


def _strip_markdown_fences(raw_text: str) -> str:
    """Remove cercas markdown ```json ... ``` e eventuais textos fora do objeto JSON."""
    cleaned = raw_text.strip()
    # Sem regex (evita backtracking super-linear): corta a cerca de abertura (com "json" opcional) e a de fechamento.
    if cleaned.startswith(_CODE_FENCE) and cleaned.endswith(_CODE_FENCE) and len(cleaned) >= 2 * len(_CODE_FENCE):
        inner = cleaned[len(_CODE_FENCE) : -len(_CODE_FENCE)]
        if inner[:4].lower() == "json":
            inner = inner[4:]
        cleaned = inner.strip()
    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            return cleaned[start : end + 1].strip()
    return cleaned


def _extract_grounding_sources(candidate: dict[str, Any]) -> List[AiSourceItem]:
    """Extrai fontes web deduplicadas (máx. MAX_AI_SOURCES) de `groundingMetadata.groundingChunks`."""
    grounding = candidate.get("groundingMetadata") or {}
    chunks = grounding.get("groundingChunks") or []
    sources: List[AiSourceItem] = []
    seen_urls: set[str] = set()

    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        web = chunk.get("web")
        if not isinstance(web, dict):
            continue
        uri = str(web.get("uri") or "").strip()
        if not uri or not uri.startswith(_ALLOWED_URL_PREFIXES) or uri in seen_urls:
            continue
        title = str(web.get("title") or uri).strip()
        seen_urls.add(uri)
        sources.append(AiSourceItem(titulo=title, url=uri))
        if len(sources) >= MAX_AI_SOURCES:
            break

    return sources


class SeasonalityAiClient:
    """Adapter HTTP assíncrono para provedores LLM (Gemini default + OpenAI opcional)."""

    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        self._transport = transport

    async def generate_insights(self, system_prompt: str, user_prompt: str) -> AiClientResult:
        provider = os.getenv("LLM_PROVIDER", DEFAULT_LLM_PROVIDER).strip().lower()
        timeout_seconds = _parse_timeout_env()

        if provider == "gemini":
            return await self._call_gemini(system_prompt, user_prompt, timeout_seconds)
        if provider == "openai":
            return await self._call_openai(system_prompt, user_prompt, timeout_seconds)

        logger.warning("Provedor LLM não suportado configurado.")
        raise SeasonalityAiUnavailableError()

    async def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> AiClientResult:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            logger.warning("GEMINI_API_KEY ausente ao solicitar investigação de sazonalidade.")
            raise SeasonalityAiUnavailableError()

        model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
        enable_search = _parse_bool_env("GEMINI_ENABLE_SEARCH", DEFAULT_GEMINI_ENABLE_SEARCH)

        url = f"{GEMINI_API_BASE_URL}/{model}:generateContent"
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": LLM_TEMPERATURE,
                "maxOutputTokens": LLM_MAX_OUTPUT_TOKENS,
                "thinkingConfig": {"thinkingBudget": LLM_GEMINI_THINKING_BUDGET},
            },
        }
        if enable_search:
            body["tools"] = [{"google_search": {}}]

        response_json = await self._post_json(url, headers, body, timeout_seconds)
        try:
            candidates = response_json.get("candidates") or []
            first_candidate = candidates[0]
            parts = first_candidate["content"]["parts"]
            raw_text = "".join(
                str(part.get("text", ""))
                for part in parts
                if isinstance(part, dict) and not part.get("thought")
            )
        except (KeyError, IndexError, TypeError):
            logger.error("Estrutura inesperada na resposta do provedor Gemini.")
            raise SeasonalityAiUnavailableError() from None

        payload = self._validate_payload(raw_text)
        fontes = _extract_grounding_sources(first_candidate)
        return AiClientResult(payload=payload, fontes=fontes, modelo=model)

    async def _call_openai(
        self,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> AiClientResult:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            logger.warning("OPENAI_API_KEY ausente ao solicitar investigação de sazonalidade.")
            raise SeasonalityAiUnavailableError()

        model = os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL).strip() or DEFAULT_OPENAI_MODEL
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": model,
            "temperature": LLM_TEMPERATURE,
            "max_tokens": LLM_MAX_OUTPUT_TOKENS,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        response_json = await self._post_json(OPENAI_API_URL, headers, body, timeout_seconds)
        try:
            raw_text = str(response_json["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError):
            logger.error("Estrutura inesperada na resposta do provedor OpenAI.")
            raise SeasonalityAiUnavailableError() from None

        payload = self._validate_payload(raw_text)
        return AiClientResult(payload=payload, fontes=[], modelo=model)

    async def _post_json(
        self,
        url: str,
        headers: dict[str, str],
        body: dict[str, Any],
        timeout_seconds: float,
    ) -> dict[str, Any]:
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(timeout_seconds)}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            logger.error("Timeout na chamada ao provedor LLM.")
            raise SeasonalityAiUnavailableError() from None
        except httpx.HTTPError as exc:
            logger.error("Erro HTTP na chamada ao provedor LLM: %s", type(exc).__name__)
            raise SeasonalityAiUnavailableError() from None

        if response.status_code != 200:
            logger.error("Provedor LLM retornou status HTTP %d.", response.status_code)
            raise SeasonalityAiUnavailableError()

        try:
            return response.json()
        except ValueError:
            logger.error("Resposta não-JSON retornada pelo provedor LLM.")
            raise SeasonalityAiUnavailableError() from None

    @staticmethod
    def _validate_payload(raw_text: str) -> SeasonalityAiPayloadSchema:
        cleaned = _strip_markdown_fences(raw_text)
        try:
            parsed = json.loads(cleaned)
            return SeasonalityAiPayloadSchema.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            logger.error("Falha ao validar saída estruturada do LLM: %s", type(exc).__name__)
            raise SeasonalityAiUnavailableError() from None
