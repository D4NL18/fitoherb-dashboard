/** Cliente HTTP do módulo Financeiro Gerencial (/api/v1/finance/*). */
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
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

@Injectable({ providedIn: 'root' })
export class FinanceService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = '/api/v1/finance';

  getCashFlow(fromMonth?: string, toMonth?: string): Observable<FinanceEnvelope<DirectCashFlowData>> {
    let params = new HttpParams();
    if (fromMonth) params = params.set('from', fromMonth);
    if (toMonth) params = params.set('to', toMonth);
    return this.http.get<FinanceEnvelope<DirectCashFlowData>>(`${this.baseUrl}/cash-flow`, { params });
  }

  getCashFlowProjection(
    weeks = 13,
    scenario: ProjectionScenario = 'nominal',
  ): Observable<FinanceEnvelope<CashFlowProjectionData>> {
    const params = new HttpParams().set('weeks', String(weeks)).set('scenario', scenario);
    return this.http.get<FinanceEnvelope<CashFlowProjectionData>>(`${this.baseUrl}/cash-flow/projection`, { params });
  }

  getProjectionWeekTitles(start: string, end: string, limit = 100): Observable<FinanceEnvelope<WeekTitlesData>> {
    const params = new HttpParams().set('start', start).set('end', end).set('limit', String(limit));
    return this.http.get<FinanceEnvelope<WeekTitlesData>>(`${this.baseUrl}/cash-flow/projection/week-titles`, { params });
  }

  getAccountMovements(month: string, accountId?: number, limit = 200): Observable<FinanceEnvelope<AccountMovementsData>> {
    let params = new HttpParams().set('month', month).set('limit', String(limit));
    if (accountId !== undefined) params = params.set('account', String(accountId));
    return this.http.get<FinanceEnvelope<AccountMovementsData>>(`${this.baseUrl}/cash-flow/movements`, { params });
  }

  getIncomeStatement(
    fromMonth?: string,
    toMonth?: string,
    regime: TaxRegime = 'presumido',
  ): Observable<FinanceEnvelope<IncomeStatementData>> {
    let params = new HttpParams().set('regime', regime);
    if (fromMonth) params = params.set('from', fromMonth);
    if (toMonth) params = params.set('to', toMonth);
    return this.http.get<FinanceEnvelope<IncomeStatementData>>(`${this.baseUrl}/income-statement`, { params });
  }

  getBalanceSheet(): Observable<FinanceEnvelope<BalanceSheetData>> {
    return this.http.get<FinanceEnvelope<BalanceSheetData>>(`${this.baseUrl}/balance-sheet`);
  }

  getWorkingCapital(): Observable<FinanceEnvelope<WorkingCapitalData>> {
    return this.http.get<FinanceEnvelope<WorkingCapitalData>>(`${this.baseUrl}/working-capital`);
  }

  getReconciliation(fromMonth?: string, toMonth?: string): Observable<FinanceEnvelope<ReconciliationData>> {
    let params = new HttpParams();
    if (fromMonth) params = params.set('from', fromMonth);
    if (toMonth) params = params.set('to', toMonth);
    return this.http.get<FinanceEnvelope<ReconciliationData>>(`${this.baseUrl}/reconciliation`, { params });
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
    return this.http.post<FinanceEnvelope<{ salvas: number; destino: string }>>(
      `${this.baseUrl}/classifications/approve`,
      { aprovacoes },
    );
  }
}
