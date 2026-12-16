/**
 * Serviço Angular tipado para consumo da API REST de Tendência de Vendas (P-084, ADR-003 DA-08).
 * Isola chamadas HTTP e omite parâmetros iguais aos defaults do servidor.
 */
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { HttpCacheService } from '../../../core/http/http-cache.service';
import {
  ProductTrendResponse,
  SalesTrendCacheResponse,
  SupplierDetailResponse,
  SupplierProductsQueryParams,
  SupplierTrendResponse,
  TrendQueryParams,
} from '../models/sales-trend.model';

const SALES_TREND_CACHE_TTL_MS = 10 * 60 * 1000;
const SALES_TREND_CACHE_PREFIX = 'sales-trend:';

@Injectable({
  providedIn: 'root',
})
export class SalesTrendService {
  private readonly http = inject(HttpClient);
  private readonly cache = inject(HttpCacheService);
  private readonly baseUrl = '/api/v1/sales-trend';

  invalidateCache(): void {
    this.cache.invalidate(SALES_TREND_CACHE_PREFIX);
  }

  /**
   * Consulta a lista da tendência de vendas com suporte a overloads tipados por groupBy.
   * Cache estritamente em memória RAM (zero localStorage).
   */
  getTrend(
    params: TrendQueryParams & { groupBy: 'supplier' },
    forceRefresh?: boolean,
  ): Observable<SupplierTrendResponse>;
  getTrend(
    params?: TrendQueryParams & { groupBy?: 'product' },
    forceRefresh?: boolean,
  ): Observable<ProductTrendResponse>;
  getTrend(
    params?: TrendQueryParams,
    forceRefresh?: boolean,
  ): Observable<ProductTrendResponse | SupplierTrendResponse>;
  getTrend(
    params?: TrendQueryParams,
    forceRefresh = false,
  ): Observable<ProductTrendResponse | SupplierTrendResponse> {
    const httpParams = this.buildTrendParams(params);
    const key = `${SALES_TREND_CACHE_PREFIX}list:${httpParams.toString()}`;
    return this.cache.get(
      key,
      () =>
        this.http.get<ProductTrendResponse | SupplierTrendResponse>(this.baseUrl, {
          params: httpParams,
        }),
      { ttlMs: SALES_TREND_CACHE_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  /**
   * Consulta detalhada dos produtos de um fornecedor (drill-down).
   * Cache estritamente em memória RAM (zero localStorage).
   */
  getSupplierProducts(
    params: SupplierProductsQueryParams,
    forceRefresh = false,
  ): Observable<SupplierDetailResponse> {
    const httpParams = this.buildSupplierDetailParams(params);
    const key = `${SALES_TREND_CACHE_PREFIX}supplier:${httpParams.toString()}`;
    return this.cache.get(
      key,
      () =>
        this.http.get<SupplierDetailResponse>(`${this.baseUrl}/supplier-products`, {
          params: httpParams,
        }),
      { ttlMs: SALES_TREND_CACHE_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  /**
   * Consulta o estado atual do snapshot em memória sem disparar recarga.
   */
  getHealth(): Observable<SalesTrendCacheResponse> {
    return this.http.get<SalesTrendCacheResponse>(`${this.baseUrl}/health`);
  }

  /**
   * Solicita recarga síncrona manual do snapshot de tendência e invalida o cache em RAM.
   */
  reloadCache(): Observable<SalesTrendCacheResponse> {
    return this.http
      .post<SalesTrendCacheResponse>(`${this.baseUrl}/reload`, {})
      .pipe(tap(() => this.invalidateCache()));
  }

  private buildTrendParams(params?: TrendQueryParams): HttpParams {
    let httpParams = new HttpParams();
    if (!params) {
      return httpParams;
    }

    if (params.baseMonth) {
      httpParams = httpParams.set('baseMonth', params.baseMonth);
    }
    if (params.metric && params.metric !== 'revenue') {
      httpParams = httpParams.set('metric', params.metric);
    }
    if (params.comparisonMode) {
      httpParams = httpParams.set('comparisonMode', params.comparisonMode);
    }
    if (params.groupBy && params.groupBy !== 'product') {
      httpParams = httpParams.set('groupBy', params.groupBy);
    }
    if (params.sortWindow && params.sortWindow !== 3) {
      httpParams = httpParams.set('sortWindow', params.sortWindow.toString());
    }
    if (params.sortDir && params.sortDir !== 'desc') {
      httpParams = httpParams.set('sortDir', params.sortDir);
    }
    if (params.view && params.view !== 'all') {
      httpParams = httpParams.set('view', params.view);
    }
    if (params.q && params.q.trim().length > 0) {
      httpParams = httpParams.set('q', params.q.trim());
    }
    if (typeof params.minVolume === 'number' && params.minVolume > 0) {
      httpParams = httpParams.set('minVolume', params.minVolume.toString());
    }
    if (typeof params.limit === 'number' && params.limit !== 50) {
      httpParams = httpParams.set('limit', params.limit.toString());
    }
    if (typeof params.offset === 'number' && params.offset > 0) {
      httpParams = httpParams.set('offset', params.offset.toString());
    }

    return httpParams;
  }

  private buildSupplierDetailParams(params: SupplierProductsQueryParams): HttpParams {
    let httpParams = new HttpParams().set('supplierKey', params.supplierKey);

    if (params.baseMonth) {
      httpParams = httpParams.set('baseMonth', params.baseMonth);
    }
    if (params.metric && params.metric !== 'revenue') {
      httpParams = httpParams.set('metric', params.metric);
    }
    if (params.comparisonMode) {
      httpParams = httpParams.set('comparisonMode', params.comparisonMode);
    }
    if (params.sortBy && params.sortBy !== 'contribution') {
      httpParams = httpParams.set('sortBy', params.sortBy);
    }
    if (params.sortWindow && params.sortWindow !== 3) {
      httpParams = httpParams.set('sortWindow', params.sortWindow.toString());
    }
    if (params.sortDir && params.sortDir !== 'desc') {
      httpParams = httpParams.set('sortDir', params.sortDir);
    }
    if (params.q && params.q.trim().length > 0) {
      httpParams = httpParams.set('q', params.q.trim());
    }
    if (typeof params.limit === 'number' && params.limit !== 20) {
      httpParams = httpParams.set('limit', params.limit.toString());
    }
    if (typeof params.offset === 'number' && params.offset > 0) {
      httpParams = httpParams.set('offset', params.offset.toString());
    }

    return httpParams;
  }
}
