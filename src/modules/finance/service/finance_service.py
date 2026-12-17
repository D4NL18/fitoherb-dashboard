"""Serviço de orquestração do módulo Financeiro (F1 Caixa, F2 DRE, F3 Balanço/NCG + IA)."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.core.shared_data import GcsSnapshotStore

from src.modules.finance.domain.account_mapping import (
    ClassificationRule,
    VALID_FONTES,
    VALID_GRUPOS_BALANCO,
    VALID_GRUPOS_DFC,
    VALID_LINHAS_DRE,
    sanitize_erp_description,
)
from src.modules.finance.domain.balance_sheet import BalanceSheetInput, compute_balance_sheet
from src.modules.finance.domain.cash_flow import (
    UNCLASSIFIED_ALERT_THRESHOLD_PCT,
    compute_cash_flow_projection,
    compute_direct_cash_flow,
    round_money,
)
from src.modules.finance.domain.exceptions import (
    FinanceInvalidApprovalError,
    FinanceInvalidParamError,
    FinanceInvalidPeriodError,
)
from src.modules.finance.domain.income_statement import compute_income_statement
from src.modules.finance.domain.reconciliation import compute_dfc_dre_reconciliation
from src.modules.finance.domain.working_capital import WorkingCapitalInput, compute_working_capital
from src.modules.finance.repository.finance_repository import FinanceRepository
from src.modules.finance.service.classification_ai_client import (
    AiClassificationResult,
    FinanceClassificationAiClient,
    UnclassifiedEntryInput,
)
from src.modules.finance.service.mapping_store import FinanceMappingStore

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_VALID_SCENARIOS = {"nominal", "conservador"}
_VALID_REGIMES = {"presumido", "real", "simples"}

TTL_CURRENT_MONTH_SECONDS = 300.0  # 5 min para mês corrente / data de hoje
TTL_CLOSED_MONTH_SECONDS = 21600.0  # 6 h para meses fechados / datas passadas
FINANCE_SUMMARY_GCS_BLOB = "snapshots/finance_summary.json.gz"
FINANCE_SUMMARY_GCS_MAX_AGE = 21600.0


def _ttl_for_period(end_month: str) -> float:
    today = date.today()
    current_ym = f"{today.year:04d}-{today.month:02d}"
    return TTL_CURRENT_MONTH_SECONDS if end_month >= current_ym else TTL_CLOSED_MONTH_SECONDS


def _ttl_for_date(target: date) -> float:
    return TTL_CURRENT_MONTH_SECONDS if target >= date.today() else TTL_CLOSED_MONTH_SECONDS


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


class _FinanceSingleFlightCache:
    """Cache em memória thread-safe com trava de voo único por chave."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._entries: Dict[Any, _CacheEntry] = {}
        self._locks: Dict[Any, threading.Lock] = {}

    def _lock_for(self, key: Any) -> threading.Lock:
        with self._guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._locks[key] = lock
            return lock

    def get_or_load(self, key: Any, ttl_seconds: float, loader: Callable[[], Any]) -> Any:
        now = time.monotonic()
        with self._guard:
            entry = self._entries.get(key)
            if entry is not None and now < entry.expires_at:
                return entry.value

        with self._lock_for(key):
            now = time.monotonic()
            with self._guard:
                entry = self._entries.get(key)
                if entry is not None and now < entry.expires_at:
                    return entry.value

            value = loader()
            with self._guard:
                self._entries[key] = _CacheEntry(value=value, expires_at=time.monotonic() + ttl_seconds)
            return value

    def clear(self) -> None:
        with self._guard:
            self._entries.clear()


def _default_period() -> Tuple[str, str]:
    today = date.today()
    end_m = f"{today.year:04d}-{today.month:02d}"
    total_m = today.year * 12 + (today.month - 1) - 5
    s_year, s_mon = divmod(total_m, 12)
    start_m = f"{s_year:04d}-{s_mon + 1:02d}"
    return start_m, end_m


def _validate_period(start_month: Optional[str], end_month: Optional[str]) -> Tuple[str, str, List[str]]:
    def_start, def_end = _default_period()
    s = (start_month or def_start).strip()
    e = (end_month or def_end).strip()
    if not _MONTH_RE.match(s) or not _MONTH_RE.match(e):
        raise FinanceInvalidPeriodError("Formato de período inválido. Use YYYY-MM.")
    s_idx = int(s[:4]) * 12 + int(s[5:7]) - 1
    e_idx = int(e[:4]) * 12 + int(e[5:7]) - 1
    if s_idx > e_idx:
        raise FinanceInvalidPeriodError("Mês inicial (from) deve ser menor ou igual ao mês final (to).")
    if (e_idx - s_idx + 1) > 24:
        raise FinanceInvalidPeriodError("Janela máxima permitida é de 24 meses (P-151).")
    months = [f"{m // 12:04d}-{(m % 12) + 1:02d}" for m in range(s_idx, e_idx + 1)]
    return s, e, months


class FinanceService:
    """Orquestra consultas ao ERP, cálculos puros em Decimal, de-para GCS e classificador LLM."""

    def __init__(
        self,
        repository: Optional[FinanceRepository] = None,
        mapping_store: Optional[FinanceMappingStore] = None,
        ai_client: Optional[FinanceClassificationAiClient] = None,
        gcs_store: Optional[GcsSnapshotStore] = None,
    ) -> None:
        self._repo = repository or FinanceRepository()
        self._store = mapping_store or FinanceMappingStore()
        self._ai = ai_client or FinanceClassificationAiClient(suggestion_store=self._store)
        self._cache = _FinanceSingleFlightCache()
        self._gcs = gcs_store if gcs_store is not None else GcsSnapshotStore()

    def clear_cache(self) -> None:
        """Limpa o cache em memória do serviço financeiro e do de-para."""
        self._cache.clear()
        if hasattr(self._store, "invalidate_cache"):
            self._store.invalidate_cache()

    def _cached_bank_accounts(self, company: int = 1):
        return self._cache.get_or_load(
            ("bank_accounts", int(company)),
            TTL_CURRENT_MONTH_SECONDS,
            lambda: self._repo.fetch_bank_accounts(company=company),
        )

    def _cached_cash_movements(self, start_month: str, end_month: str, company: int = 1):
        return self._cache.get_or_load(
            ("cash_movements", start_month, end_month, int(company)),
            _ttl_for_period(end_month),
            lambda: self._repo.fetch_cash_movements(start_month, end_month, company=company),
        )

    def _read_gcs_summary(self) -> Optional[dict]:
        if not self._gcs.is_configured:
            return None
        return self._cache.get_or_load(
            ("gcs_finance_summary",),
            TTL_CURRENT_MONTH_SECONDS,
            lambda: self._gcs.read_json_gz(FINANCE_SUMMARY_GCS_BLOB, max_age_seconds=FINANCE_SUMMARY_GCS_MAX_AGE),
        )

    def warm_summary_snapshot(self, company: int = 1) -> dict:
        """Aquece DFC, DRE e Balanço do período padrão em memória e persiste `finance_summary.json.gz` no GCS."""
        start_m, end_m = _default_period()
        today = date.today()
        self.clear_cache()
        cash_flow = self.get_cash_flow(start_m, end_m, company=company)
        income_statement = self.get_income_statement(start_m, end_m, regime="presumido", company=company)
        balance_sheet = self.get_balance_sheet(ref_date=today, company=company)
        payload = {
            "company": int(company),
            "period": {"from": start_m, "to": end_m},
            "refDate": today.isoformat(),
            "cash_flow": cash_flow,
            "income_statement": income_statement,
            "balance_sheet": balance_sheet,
        }
        persisted = self._gcs.write_json_gz(FINANCE_SUMMARY_GCS_BLOB, payload)
        return {
            "period": f"{start_m}..{end_m}",
            "persistedGcs": persisted,
        }

    def get_cash_flow(self, start_month: Optional[str], end_month: Optional[str], company: int = 1) -> dict:
        s, e, _ = _validate_period(start_month, end_month)
        ttl = _ttl_for_period(e)

        def _load() -> dict:
            gcs_summary = self._read_gcs_summary()
            if (
                gcs_summary
                and gcs_summary.get("company") == int(company)
                and gcs_summary.get("period") == {"from": s, "to": e}
                and isinstance(gcs_summary.get("cash_flow"), dict)
            ):
                return gcs_summary["cash_flow"]

            with ThreadPoolExecutor(max_workers=4, thread_name_prefix="finance-cf") as pool:
                f_catalog = pool.submit(self._store.load_catalog)
                f_accounts = pool.submit(self._cached_bank_accounts, company)
                f_initial = pool.submit(self._repo.fetch_initial_balance_before, s, company)
                f_movements = pool.submit(self._cached_cash_movements, s, e, company)
                catalog = f_catalog.result()
                accounts = f_accounts.result()
                initial = f_initial.result()
                movements = f_movements.result()

            result = compute_direct_cash_flow(
                movements=movements,
                accounts=accounts,
                initial_balance=initial,
                catalog=catalog,
            )
            return {
                "periodo": {"from": s, "to": e},
                "saldoAtualContas": float(result.saldo_atual_contas),
                "contas": [
                    {
                        "id": c.id,
                        "descricao": c.descricao,
                        "saldo": float(c.saldo),
                        "ultimaMovimentacao": c.ultima_movimentacao,
                    }
                    for c in result.contas
                ],
                "meses": [
                    {
                        "mes": m.mes,
                        "saldoInicial": float(m.saldo_inicial),
                        "fco": float(m.fco),
                        "fci": float(m.fci),
                        "fcf": float(m.fcf),
                        "naoClassificado": float(m.nao_classificado),
                        "variacaoLiquida": float(m.variacao_liquida),
                        "saldoFinal": float(m.saldo_final),
                        "percentualNaoClassificado": float(m.percentual_nao_classificado),
                        "alertaNaoClassificado": m.alerta_nao_classificado,
                        "linhas": [
                            {"grupo": l.grupo, "linha": l.linha, "valor": float(l.valor), "origem": l.origem}
                            for l in m.linhas
                        ],
                    }
                    for m in result.meses
                ],
                "controleReconciliacao": {
                    "saldoCalculado": float(result.controle_reconciliacao.saldo_calculado),
                    "saldoBancario": float(result.controle_reconciliacao.saldo_bancario),
                    "diferenca": float(result.controle_reconciliacao.diferenca),
                    "tolerancia": float(result.controle_reconciliacao.tolerancia),
                    "fechou": result.controle_reconciliacao.fechou,
                },
            }

        return self._cache.get_or_load(("cash_flow", s, e, int(company)), ttl, _load)

    def get_cash_flow_projection(self, weeks: int = 13, scenario: str = "nominal", company: int = 1) -> dict:
        if scenario not in _VALID_SCENARIOS:
            raise FinanceInvalidParamError("Cenário inválido. Use 'nominal' ou 'conservador'.")
        if weeks < 4 or weeks > 26:
            raise FinanceInvalidParamError("Quantidade de semanas deve estar entre 4 e 26.")

        today = date.today()

        def _load() -> dict:
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="finance-proj") as pool:
                f_accounts = pool.submit(self._cached_bank_accounts, company)
                f_titles = pool.submit(self._repo.fetch_open_titles, today, weeks, company)
                accounts = f_accounts.result()
                titles = f_titles.result()

            initial = round_money(sum((a.saldo for a in accounts), Decimal("0.00")))
            proj = compute_cash_flow_projection(
                initial_balance=initial,
                titles=titles,
                reference_date=today,
                weeks=weeks,
                scenario=scenario,
            )
            return {
                "cenario": proj.cenario,
                "saldoInicial": float(proj.saldo_inicial),
                "saldoMinimoProjetado": float(proj.saldo_minimo_projetado),
                "semanaSaldoMinimo": proj.semana_saldo_minimo,
                "semanasNegativas": proj.semanas_negativas,
                "parametrosConservador": {
                    "atrasoMedioDias": proj.atraso_medio_dias,
                    "haircutInadimplenciaPct": float(proj.haircut_inadimplencia_pct),
                },
                "semanas": [
                    {
                        "semana": w.semana,
                        "inicio": w.inicio.isoformat(),
                        "fim": w.fim.isoformat(),
                        "entradasPrevistas": float(w.entradas_previstas),
                        "saidasPrevistas": float(w.saidas_previstas),
                        "saldoLiquidoSemana": float(w.saldo_liquido_semana),
                        "saldoAcumulado": float(w.saldo_acumulado),
                        "alertaNegativo": w.alerta_negativo,
                        "linhas": [
                            {
                                "tipo": l.tipo,
                                "categoria": sanitize_erp_description(l.categoria),
                                "qtdTitulos": l.qtd_titulos,
                                "valor": float(l.valor),
                            }
                            for l in w.linhas
                        ],
                        "dias": [
                            {
                                "data": d.data.isoformat(),
                                "entradas": float(d.entradas),
                                "saidas": float(d.saidas),
                                "saldoDia": float(d.saldo_dia),
                            }
                            for d in w.dias
                        ],
                    }
                    for w in proj.semanas
                ],
            }

        return self._cache.get_or_load(
            ("projection", today.isoformat(), int(weeks), scenario, int(company)),
            TTL_CURRENT_MONTH_SECONDS,
            _load,
        )

    def get_projection_week_titles(
        self, start_date: date, end_date: date, company: int = 1, limit: int = 100
    ) -> dict:
        if start_date > end_date or (end_date - start_date).days > 31:
            raise FinanceInvalidPeriodError("Intervalo semanal inválido para detalhamento de títulos.")
        raw = self._repo.fetch_week_titles(start_date=start_date, end_date=end_date, company=company, limit=limit)
        return {
            "inicio": start_date.isoformat(),
            "fim": end_date.isoformat(),
            "entradas": [
                {
                    "vencimento": item["vencimento"],
                    "documento": item["documento"],
                    "contraparte": item["contraparte"],
                    "categoria": item["categoria"],
                    "complemento": item["complemento"],
                    "valor": float(item["valor"]),
                }
                for item in raw["entradas"]
            ],
            "saidas": [
                {
                    "vencimento": item["vencimento"],
                    "documento": item["documento"],
                    "contraparte": item["contraparte"],
                    "categoria": item["categoria"],
                    "complemento": item["complemento"],
                    "valor": float(item["valor"]),
                }
                for item in raw["saidas"]
            ],
        }

    def get_account_movements(
        self,
        month: str,
        company: int = 1,
        account_id: Optional[int] = None,
        limit: int = 200,
    ) -> dict:
        if not _MONTH_RE.match((month or "").strip()):
            raise FinanceInvalidPeriodError("Formato de mês inválido. Use YYYY-MM.")
        catalog = self._store.load_catalog()
        rows = self._repo.fetch_account_movements(
            month=month.strip(), company=company, account_id=account_id, limit=limit
        )
        items = []
        for r in rows:
            rule = catalog.resolve("HISTORICO", r["historicoId"])
            items.append(
                {
                    "data": r["data"],
                    "contaId": r["contaId"],
                    "conta": r["conta"],
                    "historicoId": r["historicoId"],
                    "historico": r["historico"],
                    "ccusto": r["ccusto"],
                    "documento": r["documento"],
                    "complemento": r["complemento"],
                    "grupoDfc": rule.grupo_dfc if rule else "NAO_CLASSIFICADO",
                    "valor": float(r["valor"]),
                }
            )
        return {"mes": month.strip(), "totalRegistros": len(items), "movimentacoes": items}

    def get_income_statement(
        self,
        start_month: Optional[str],
        end_month: Optional[str],
        regime: str = "presumido",
        company: int = 1,
    ) -> dict:
        if regime not in _VALID_REGIMES:
            raise FinanceInvalidParamError("Regime tributário inválido. Use 'presumido', 'real' ou 'simples'.")
        s, e, visible_months = _validate_period(start_month, end_month)
        ttl = _ttl_for_period(e)

        def _load() -> dict:
            if regime == "presumido":
                gcs_summary = self._read_gcs_summary()
                if (
                    gcs_summary
                    and gcs_summary.get("company") == int(company)
                    and gcs_summary.get("period") == {"from": s, "to": e}
                    and isinstance(gcs_summary.get("income_statement"), dict)
                ):
                    return gcs_summary["income_statement"]

            catalog = self._store.load_catalog()
            raw_inputs = self._repo.fetch_dre_inputs(s, e, catalog=catalog, company=company)
            dre = compute_income_statement(raw_inputs, regime=regime, visible_months=visible_months)
            return {
                "regimeTributario": dre.regime_tributario,
                "metodoCmv": dre.metodo_cmv,
                "premissas": dre.premissas,
                "meses": [
                    {
                        "mes": m.mes,
                        "receitaBruta": float(m.receita_bruta),
                        "devolucoes": float(m.devolucoes),
                        "impostosSobreVendas": float(m.impostos_sobre_vendas),
                        "receitaLiquida": float(m.receita_liquida),
                        "cmv": float(m.cmv),
                        "lucroBruto": float(m.lucro_bruto),
                        "margemBrutaPct": float(m.margem_bruta_pct),
                        "margemComercialPct": float(m.margem_comercial_pct),
                        "despesasOperacionais": {
                            "comerciais": float(m.despesas_operacionais.comerciais),
                            "logisticas": float(m.despesas_operacionais.logisticas),
                            "administrativas": float(m.despesas_operacionais.administrativas),
                            "pessoal": float(m.despesas_operacionais.pessoal),
                            "naoClassificadas": float(m.despesas_operacionais.nao_classificadas),
                            "total": float(m.despesas_operacionais.total),
                        },
                        "ebitda": float(m.ebitda),
                        "margemEbitdaPct": float(m.margem_ebitda_pct),
                        "depreciacaoAmortizacao": float(m.depreciacao_amortizacao),
                        "ebit": float(m.ebit),
                        "resultadoFinanceiro": float(m.resultado_financeiro),
                        "lair": float(m.lair),
                        "irpjCsllEstimado": float(m.irpj_csll_estimado),
                        "lucroLiquido": float(m.lucro_liquido),
                        "margemLiquidaPct": float(m.margem_liquida_pct),
                        "variacaoMomReceitaPct": float(m.variacao_mom_receita_pct) if m.variacao_mom_receita_pct is not None else None,
                        "variacaoYoyReceitaPct": float(m.variacao_yoy_receita_pct) if m.variacao_yoy_receita_pct is not None else None,
                        "percentualNaoClassificado": float(m.percentual_nao_classificado),
                        "alertaNaoClassificado": m.alerta_nao_classificado,
                    }
                    for m in dre.meses
                ],
            }

        return self._cache.get_or_load(("income_statement", s, e, regime, int(company)), ttl, _load)

    def get_balance_sheet(self, ref_date: Optional[date] = None, company: int = 1) -> dict:
        target = ref_date or date.today()
        ttl = _ttl_for_date(target)

        def _load() -> dict:
            gcs_summary = self._read_gcs_summary()
            if (
                gcs_summary
                and gcs_summary.get("company") == int(company)
                and gcs_summary.get("refDate") == target.isoformat()
                and isinstance(gcs_summary.get("balance_sheet"), dict)
            ):
                return gcs_summary["balance_sheet"]

            raw = self._repo.fetch_balance_sheet_raw(reference_date=target, company=company)
            bp = compute_balance_sheet(
                BalanceSheetInput(
                    data_referencia=target,
                    caixa_e_bancos=raw["caixa_e_bancos"],
                    aging_recebiveis=raw["aging_recebiveis"],
                    estoques=raw["estoques"],
                    tributos_a_recuperar=raw["tributos_a_recuperar"],
                    fornecedores=raw["fornecedores"],
                    obrigacoes_fiscais=raw["obrigacoes_fiscais"],
                )
            )
            return {
                "dataReferencia": bp.data_referencia.isoformat(),
                "origemHistorico": bp.origem_historico,
                "ativo": {
                    "circulante": {
                        "caixaEBancos": float(bp.ativo_circulante.caixa_e_bancos),
                        "contasAReceberBruto": float(bp.ativo_circulante.contas_a_receber_bruto),
                        "pddEstimada": float(bp.ativo_circulante.pdd_estimada),
                        "contasAReceberLiquido": float(bp.ativo_circulante.contas_a_receber_liquido),
                        "estoques": float(bp.ativo_circulante.estoques),
                        "tributosARecuperar": float(bp.ativo_circulante.tributos_a_recuperar),
                        "total": float(bp.ativo_circulante.total),
                    },
                    "naoCirculante": {
                        "imobilizado": None,
                        "nota": "Não disponível no MVP (ADR-009 D4)",
                    },
                    "totalAtivo": float(bp.total_ativo),
                },
                "passivo": {
                    "circulante": {
                        "fornecedores": float(bp.passivo_circulante.fornecedores),
                        "obrigacoesFiscais": float(bp.passivo_circulante.obrigacoes_fiscais),
                        "total": float(bp.passivo_circulante.total),
                    },
                    "naoCirculante": {
                        "emprestimosFinanciamentos": None,
                        "nota": "Não disponível no MVP (ADR-009 D4)",
                    },
                    "totalPassivo": float(bp.total_passivo),
                },
                "patrimonioLiquidoGerencial": {
                    "valorResiduo": float(bp.pl_residuo),
                    "rotulo": "PL Gerencial (Resíduo: Ativo − Passivo)",
                    "capitalSocial": None,
                },
                "equacaoFechada": bp.equacao_fechada,
                "agingRecebiveis": [
                    {
                        "codigo": a.codigo,
                        "faixa": a.faixa,
                        "valorBruto": float(a.valor_bruto),
                        "percentualPdd": float(a.percentual_pdd),
                        "valorPdd": float(a.valor_pdd),
                    }
                    for a in bp.aging_recebiveis
                ],
            }

        return self._cache.get_or_load(("balance_sheet", target.isoformat(), int(company)), ttl, _load)

    def get_working_capital(self, ref_date: Optional[date] = None, company: int = 1) -> dict:
        target = ref_date or date.today()
        ttl = _ttl_for_date(target)

        def _load() -> dict:
            # Reaproveita resultado cacheado de get_balance_sheet em paralelo com fetch_working_capital_90d
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="finance-wc-svc") as pool:
                f_bp = pool.submit(self.get_balance_sheet, target, company)
                f_wc_raw = pool.submit(self._repo.fetch_working_capital_90d, target, company)
                bp = f_bp.result()
                wc_raw = f_wc_raw.result()

            wc = compute_working_capital(
                WorkingCapitalInput(
                    contas_a_receber_liquido=Decimal(str(bp["ativo"]["circulante"]["contasAReceberLiquido"])),
                    estoques=Decimal(str(bp["ativo"]["circulante"]["estoques"])),
                    fornecedores=Decimal(str(bp["passivo"]["circulante"]["fornecedores"])),
                    receita_90d=wc_raw["receita_90d"],
                    cmv_90d=wc_raw["cmv_90d"],
                    window_days=90,
                )
            )
            return {
                "dataReferencia": target.isoformat(),
                "janelaDias": 90,
                "pmrDias": float(wc.pmr_dias),
                "pmpDias": float(wc.pmp_dias),
                "pmeDias": float(wc.pme_dias),
                "cicloOperacionalDias": float(wc.ciclo_operacional_dias),
                "cicloFinanceiroDias": float(wc.ciclo_financeiro_dias),
                "ativoCirculanteOperacional": float(wc.ativo_circulante_operacional),
                "passivoCirculanteOperacional": float(wc.passivo_circulante_operacional),
                "ncg": float(wc.ncg),
            }

        return self._cache.get_or_load(("working_capital", target.isoformat(), int(company)), ttl, _load)

    def get_reconciliation(
        self,
        start_month: Optional[str],
        end_month: Optional[str],
        company: int = 1,
    ) -> dict:
        s, e, _ = _validate_period(start_month, end_month)
        ttl = _ttl_for_period(e)

        def _load() -> dict:
            # Reaproveita resultados cacheados de cash_flow, income_statement, movements e catalog em paralelo
            with ThreadPoolExecutor(max_workers=4, thread_name_prefix="finance-rec") as pool:
                f_cf = pool.submit(self.get_cash_flow, s, e, company)
                f_dre = pool.submit(self.get_income_statement, s, e, "presumido", company)
                f_mov = pool.submit(self._cached_cash_movements, s, e, company)
                f_cat = pool.submit(self._store.load_catalog)
                cf_data = f_cf.result()
                dre_data = f_dre.result()
                movements = f_mov.result()
                catalog = f_cat.result()

            dfc_by_month = {m["mes"]: Decimal(str(m["fco"])) for m in cf_data["meses"]}
            dre_by_month = {m["mes"]: Decimal(str(m["ebitda"])) for m in dre_data["meses"]}
            dfc_dre_rows = []
            for mes in sorted(set(dfc_by_month.keys()) | set(dre_by_month.keys())):
                fco_d = dfc_by_month.get(mes, Decimal("0.00"))
                eb = dre_by_month.get(mes, Decimal("0.00"))
                rec_item = compute_dfc_dre_reconciliation(mes=mes, fco_direto=fco_d, ebitda=eb)
                dfc_dre_rows.append(
                    {
                        "mes": rec_item.mes,
                        "fcoDireto": float(rec_item.fco_direto),
                        "ebitda": float(rec_item.ebitda),
                        "deltaNcg": float(rec_item.delta_ncg),
                        "fcoIndiretoEstimado": float(rec_item.fco_indireto_estimado),
                        "diferencaReconciliacao": float(rec_item.diferenca_reconciliacao),
                    }
                )

            # Identifica chaves distintas sem mapeamento para sugerir via gemini-4-hydrogen
            pending_acc: Dict[int, Dict[str, Any]] = {}
            abs_total = Decimal("0.00")
            abs_unclassified = Decimal("0.00")
            for mov in movements:
                val_abs = abs(mov.valor)
                abs_total += val_abs
                rule = catalog.resolve("HISTORICO", mov.historico_id)
                if rule is None or rule.grupo_dfc == "NAO_CLASSIFICADO":
                    abs_unclassified += val_abs
                    entry = pending_acc.setdefault(
                        mov.historico_id,
                        {
                            "chave": f"HISTORICO:{mov.historico_id}",
                            "fonte": "HISTORICO",
                            "codigo": mov.historico_id,
                            "descricaoSanitizada": sanitize_erp_description(mov.descricao),
                            "tipoMovimento": "ENTRADA" if mov.valor >= Decimal("0.00") else "SAIDA",
                            "ocorrencias": 0,
                            "valorTotalAbsoluto": Decimal("0.00"),
                        },
                    )
                    entry["ocorrencias"] += 1
                    entry["valorTotalAbsoluto"] += val_abs

            pct_unclass = (
                round_money((abs_unclassified / abs_total) * Decimal("100"))
                if abs_total > Decimal("0.00")
                else Decimal("0.00")
            )
            chaves_pendentes = [
                {**v, "valorTotalAbsoluto": float(round_money(v["valorTotalAbsoluto"]))}
                for v in sorted(pending_acc.values(), key=lambda x: x["valorTotalAbsoluto"], reverse=True)
            ]

            return {
                "controleSaldoBancario": dict(cf_data["controleReconciliacao"]),
                "reconciliacaoDfcDre": dfc_dre_rows,
                "percentualNaoClassificado": float(pct_unclass),
                "alertaNaoClassificado": pct_unclass > UNCLASSIFIED_ALERT_THRESHOLD_PCT,
                "chavesPendentes": chaves_pendentes,
            }

        return self._cache.get_or_load(("reconciliation", s, e, int(company)), ttl, _load)

    async def suggest_classifications(self, entries: List[UnclassifiedEntryInput]) -> dict:
        result: AiClassificationResult = await self._ai.suggest_classifications(entries)
        return {
            "modelo": result.modelo,
            "tokenUsage": {
                "promptTokens": result.token_usage.prompt_tokens,
                "outputTokens": result.token_usage.output_tokens,
                "thoughtsTokens": result.token_usage.thoughts_tokens,
                "totalTokens": result.token_usage.total_tokens,
                "cachedItems": result.token_usage.cached_items,
            },
            "sugestoes": [
                {
                    "chave": s.chave,
                    "fonte": s.fonte,
                    "codigo": s.codigo,
                    "descricaoSanitizada": s.descricao_sanitizada,
                    "demonstracao": s.demonstracao,
                    "grupoDfc": s.grupo_dfc,
                    "linhaDre": s.linha_dre,
                    "grupoBalanco": s.grupo_balanco,
                    "confianca": s.confianca,
                    "justificativa": s.justificativa,
                    "status": s.status,
                }
                for s in result.sugestoes
            ],
        }

    def approve_classifications(self, approvals: List[dict]) -> dict:
        if not approvals:
            raise FinanceInvalidApprovalError("Informe ao menos uma classificação para aprovar.")
        rules: List[ClassificationRule] = []
        for item in approvals:
            fonte = str(item.get("fonte", "")).upper()
            grupo_dfc = str(item.get("grupoDfc", ""))
            linha_dre = str(item.get("linhaDre", ""))
            grupo_bp = str(item.get("grupoBalanco", "nao_classificado"))
            if (
                fonte not in VALID_FONTES
                or grupo_dfc not in VALID_GRUPOS_DFC
                or linha_dre not in VALID_LINHAS_DRE
                or grupo_bp not in VALID_GRUPOS_BALANCO
            ):
                raise FinanceInvalidApprovalError()
            rules.append(
                ClassificationRule(
                    fonte=fonte,
                    codigo=int(item["codigo"]),
                    grupo_dfc=grupo_dfc,
                    linha_dre=linha_dre,
                    grupo_balanco=grupo_bp,
                    origem="GCS_APROVADO",
                )
            )
        dest = self._store.save_approvals(rules)
        approved_keys = [r.key for r in rules]
        if hasattr(self._store, "remove_ai_suggestions"):
            self._store.remove_ai_suggestions(approved_keys)
        if hasattr(self._ai, "invalidate_keys"):
            self._ai.invalidate_keys(approved_keys)
        self.clear_cache()
        return {"salvas": len(rules), "destino": dest}
