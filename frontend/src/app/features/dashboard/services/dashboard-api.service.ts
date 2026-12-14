/**
 * Cliente HTTP do Dashboard de Vendas (`/api/v1/dashboard/*`, contrato v1.2.0).
 * Único ponto de acesso à rede da feature; sem lógica de negócio.
 * A busca de clientes na Curva ABC (que pode conter nome de pessoa física) vai por `POST .../abc/customers/search`
 * com corpo JSON, para o termo nunca aparecer na URL nem em logs de acesso (privacidade CD-1).
 */
import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AbcClass,
  AbcData,
  AbcKind,
  AbcMeta,
  CitiesData,
  DashboardEnvelope,
  DashboardMeta,
  DashboardPeriod,
  GoalSaveData,
  GoalSaveMeta,
  GoalSaveRequest,
  GoalSuggestionsData,
  GoalsData,
  GoalsMeta,
  OpenOrdersData,
  OverviewData,
  PeopleData,
  RankingData,
  RankingDimension,
  SeriesData,
  SeriesMetric,
  TodayData,
  TodayMeta,
} from '../models/dashboard.models';

export interface PeriodQuery {
  period: DashboardPeriod;
  date: string;
}

/** Corpo de `POST /abc/customers/search` (mesma resposta de `GET /abc/customers`). */
export interface AbcCustomerSearchBody extends PeriodQuery {
  q: string;
  cls?: AbcClass;
  limit: number;
  offset: number;
}

export interface AbcRequest extends PeriodQuery {
  kind: AbcKind;
  q: string;
  cls: AbcClass | null;
  limit: number;
  offset: number;
}

@Injectable({ providedIn: 'root' })
export class DashboardApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = '/api/v1/dashboard';

  getToday(): Observable<DashboardEnvelope<TodayData, TodayMeta>> {
    return this.http.get<DashboardEnvelope<TodayData, TodayMeta>>(`${this.baseUrl}/today`);
  }

  getOpenOrders(): Observable<DashboardEnvelope<OpenOrdersData>> {
    return this.http.get<DashboardEnvelope<OpenOrdersData>>(`${this.baseUrl}/orders/open`);
  }

  getOrdersByPerson(query: PeriodQuery): Observable<DashboardEnvelope<PeopleData>> {
    return this.http.get<DashboardEnvelope<PeopleData>>(`${this.baseUrl}/orders/people`, { params: this.periodParams(query) });
  }

  getOverview(query: PeriodQuery): Observable<DashboardEnvelope<OverviewData>> {
    return this.http.get<DashboardEnvelope<OverviewData>>(`${this.baseUrl}/overview`, { params: this.periodParams(query) });
  }

  getSeries(metric: SeriesMetric, query: PeriodQuery): Observable<DashboardEnvelope<SeriesData>> {
    return this.http.get<DashboardEnvelope<SeriesData>>(`${this.baseUrl}/series/${metric}`, {
      params: this.periodParams(query),
    });
  }

  getRankings(query: PeriodQuery, dimension: RankingDimension, limit: number): Observable<DashboardEnvelope<RankingData>> {
    const params = this.periodParams(query).set('dimension', dimension).set('limit', String(limit));
    return this.http.get<DashboardEnvelope<RankingData>>(`${this.baseUrl}/rankings`, { params });
  }

  getCities(query: PeriodQuery): Observable<DashboardEnvelope<CitiesData>> {
    return this.http.get<DashboardEnvelope<CitiesData>>(`${this.baseUrl}/cities`, { params: this.periodParams(query) });
  }

  getAbc(request: AbcRequest): Observable<DashboardEnvelope<AbcData, AbcMeta>> {
    if (request.kind === 'customers' && request.q) return this.searchAbcCustomers(request);
    let params = this.periodParams(request).set('limit', String(request.limit)).set('offset', String(request.offset));
    // Clientes: nunca envia `q` na query string (CD-1); só produtos aceitam `?q=`.
    if (request.q && request.kind === 'products') params = params.set('q', request.q);
    if (request.cls) params = params.set('cls', request.cls);
    return this.http.get<DashboardEnvelope<AbcData, AbcMeta>>(`${this.baseUrl}/abc/${request.kind}`, { params });
  }

  getGoals(year: number): Observable<DashboardEnvelope<GoalsData, GoalsMeta>> {
    const params = new HttpParams().set('year', String(year));
    return this.http.get<DashboardEnvelope<GoalsData, GoalsMeta>>(`${this.baseUrl}/goals`, { params });
  }

  getGoalSuggestions(month: string): Observable<DashboardEnvelope<GoalSuggestionsData, DashboardMeta>> {
    return this.http.get<DashboardEnvelope<GoalSuggestionsData, DashboardMeta>>(`${this.baseUrl}/goals/${month}/suggestions`);
  }

  saveGoal(month: string, body: GoalSaveRequest): Observable<DashboardEnvelope<GoalSaveData, GoalSaveMeta>> {
    return this.http.put<DashboardEnvelope<GoalSaveData, GoalSaveMeta>>(`${this.baseUrl}/goals/${month}`, body);
  }

  private searchAbcCustomers(request: AbcRequest): Observable<DashboardEnvelope<AbcData, AbcMeta>> {
    const body: AbcCustomerSearchBody = {
      period: request.period,
      date: request.date,
      q: request.q,
      ...(request.cls ? { cls: request.cls } : {}),
      limit: request.limit,
      offset: request.offset,
    };
    return this.http.post<DashboardEnvelope<AbcData, AbcMeta>>(`${this.baseUrl}/abc/customers/search`, body);
  }

  private periodParams(query: PeriodQuery): HttpParams {
    return new HttpParams().set('period', query.period).set('date', query.date);
  }
}
