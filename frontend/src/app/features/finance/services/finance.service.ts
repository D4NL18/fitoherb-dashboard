/** Cliente HTTP do módulo Financeiro Gerencial (/api/v1/finance/*). */
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { HttpCacheService } from '../../../core/http/http-cache.service';
import {
  AccountMovementsData,
  AiSuggestResponseData,
  BalanceSheetData,
  CashFlowProjectionData,
  DirectCashFlowData,
  FinanceEnvelope,
  IncomeStatementData,
  PendingClassificationKey,
  ProjectionScenario,
  ReconciliationData,
  TaxRegime,
  WeekTitlesData,
  WorkingCapitalData,
} from '../models/finance.model';

const FINANCE_CACHE_TTL_MS = 5 * 60 * 1000;
const FINANCE_CACHE_PREFIX = 'finance:';

@Injectable({ providedIn: 'root' })
export class FinanceService {
  private readonly http = inject(HttpClient);
  private readonly cache = inject(HttpCacheService);
  private readonly baseUrl = '/api/v1/finance';

  /** Invalida todo o cache financeiro (RAM e SWR persistente) após mutações ou refresh manual. */
  invalidateCache(): void {
    this.cache.invalidate(FINANCE_CACHE_PREFIX);
  }

  getCashFlow(
    fromMonth?: string,
    toMonth?: string,
    forceRefresh = false,
  ): Observable<FinanceEnvelope<DirectCashFlowData>> {
    let params = new HttpParams();
    if (fromMonth) params = params.set('from', fromMonth);
    if (toMonth) params = params.set('to', toMonth);
    const key = `${FINANCE_CACHE_PREFIX}cash-flow:${fromMonth ?? ''}:${toMonth ?? ''}`;
    return this.cache.get(
      key,
      () => this.http.get<FinanceEnvelope<DirectCashFlowData>>(`${this.baseUrl}/cash-flow`, { params }),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: true, forceRefresh },
    );
  }

  getCashFlowProjection(
    weeks = 13,
    scenario: ProjectionScenario = 'nominal',
    forceRefresh = false,
  ): Observable<FinanceEnvelope<CashFlowProjectionData>> {
    const params = new HttpParams().set('weeks', String(weeks)).set('scenario', scenario);
    const key = `${FINANCE_CACHE_PREFIX}projection:${weeks}:${scenario}`;
    return this.cache.get(
      key,
      () => this.http.get<FinanceEnvelope<CashFlowProjectionData>>(`${this.baseUrl}/cash-flow/projection`, { params }),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: true, forceRefresh },
    );
  }

  getProjectionWeekTitles(
    start: string,
    end: string,
    limit = 100,
    forceRefresh = false,
  ): Observable<FinanceEnvelope<WeekTitlesData>> {
    const params = new HttpParams().set('start', start).set('end', end).set('limit', String(limit));
    const key = `${FINANCE_CACHE_PREFIX}week-titles:${start}:${end}:${limit}`;
    // Detalhes de contraparte ficam estritamente em RAM (persistNonPii: false).
    return this.cache.get(
      key,
      () => this.http.get<FinanceEnvelope<WeekTitlesData>>(`${this.baseUrl}/cash-flow/projection/week-titles`, { params }),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  getAccountMovements(
    month: string,
    accountId?: number,
    limit = 200,
    forceRefresh = false,
  ): Observable<FinanceEnvelope<AccountMovementsData>> {
    let params = new HttpParams().set('month', month).set('limit', String(limit));
    if (accountId !== undefined) params = params.set('account', String(accountId));
    const key = `${FINANCE_CACHE_PREFIX}movements:${month}:${accountId ?? 'all'}:${limit}`;
    // Extrato linha a linha fica estritamente em RAM (persistNonPii: false).
    return this.cache.get(
      key,
      () => this.http.get<FinanceEnvelope<AccountMovementsData>>(`${this.baseUrl}/cash-flow/movements`, { params }),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  getIncomeStatement(
    fromMonth?: string,
    toMonth?: string,
    regime: TaxRegime = 'presumido',
    forceRefresh = false,
  ): Observable<FinanceEnvelope<IncomeStatementData>> {
    let params = new HttpParams().set('regime', regime);
    if (fromMonth) params = params.set('from', fromMonth);
    if (toMonth) params = params.set('to', toMonth);
    const key = `${FINANCE_CACHE_PREFIX}dre:${fromMonth ?? ''}:${toMonth ?? ''}:${regime}`;
    return this.cache.get(
      key,
      () => this.http.get<FinanceEnvelope<IncomeStatementData>>(`${this.baseUrl}/income-statement`, { params }),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: true, forceRefresh },
    );
  }

  getBalanceSheet(forceRefresh = false): Observable<FinanceEnvelope<BalanceSheetData>> {
    return this.cache.get(
      `${FINANCE_CACHE_PREFIX}balance-sheet`,
      () => this.http.get<FinanceEnvelope<BalanceSheetData>>(`${this.baseUrl}/balance-sheet`),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: true, forceRefresh },
    );
  }

  getWorkingCapital(forceRefresh = false): Observable<FinanceEnvelope<WorkingCapitalData>> {
    return this.cache.get(
      `${FINANCE_CACHE_PREFIX}working-capital`,
      () => this.http.get<FinanceEnvelope<WorkingCapitalData>>(`${this.baseUrl}/working-capital`),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: true, forceRefresh },
    );
  }

  getReconciliation(
    fromMonth?: string,
    toMonth?: string,
    forceRefresh = false,
  ): Observable<FinanceEnvelope<ReconciliationData>> {
    let params = new HttpParams();
    if (fromMonth) params = params.set('from', fromMonth);
    if (toMonth) params = params.set('to', toMonth);
    const key = `${FINANCE_CACHE_PREFIX}reconciliation:${fromMonth ?? ''}:${toMonth ?? ''}`;
    return this.cache.get(
      key,
      () => this.http.get<FinanceEnvelope<ReconciliationData>>(`${this.baseUrl}/reconciliation`, { params }),
      { ttlMs: FINANCE_CACHE_TTL_MS, persistNonPii: true, forceRefresh },
    );
  }

  suggestClassifications(chaves: PendingClassificationKey[]): Observable<FinanceEnvelope<AiSuggestResponseData>> {
    const payload = {
      chaves: chaves.map((c) => ({
        fonte: c.fonte,
        codigo: c.codigo,
        descricao: c.descricaoSanitizada,
        tipoMovimento: c.tipoMovimento,
      })),
    };
    return this.http.post<FinanceEnvelope<AiSuggestResponseData>>(`${this.baseUrl}/classifications/suggest`, payload);
  }

  approveClassifications(
    aprovacoes: Array<{ fonte: string; codigo: number; grupoDfc: string; linhaDre: string; grupoBalanco: string }>,
  ): Observable<FinanceEnvelope<{ salvas: number; destino: string }>> {
    return this.http
      .post<FinanceEnvelope<{ salvas: number; destino: string }>>(
        `${this.baseUrl}/classifications/approve`,
        { aprovacoes },
      )
      .pipe(tap(() => this.invalidateCache()));
  }
}
