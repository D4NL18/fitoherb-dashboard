/**
 * Cliente HTTP do módulo Analytics Comercial (contrato analytics-cross-sell 1.1.0, §5).
 * Devolve o envelope completo (`data` + `meta`); a conversão de erro fica em `utils/analytics-error.ts`.
 * LGPD-07/09: o código do cliente vai só no path da API; nada de storage, URL da SPA ou `console.log`.
 */
import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { HttpCacheService } from '../../../core/http/http-cache.service';
import { AnalyticsHealthResponse, PageRequest } from '../models/analytics.model';
import {
  ChurnCustomersResponse,
  ChurnFilterOptionsResponse,
  ChurnQueryOptions,
  CustomerChurnDetailResponse,
  InactiveChurnResponse,
} from '../models/churn.model';
import {
  ElasticitySimulationRequest,
  ElasticitySimulationResponse,
  ProductElasticityResponse,
} from '../models/elasticity.models';
import {
  CatalogListResponse,
  CustomerCrossSellResponse,
  ProductCrossSellResponse,
  ProductSearchResponse,
} from '../models/cross-sell.model';
import {
  NewProductForecastRequest,
  NewProductForecastResponse,
  NewProductOptionsResponse,
} from '../models/new-product.model';

export interface CatalogProductsOptions {
  includeSeasonality?: boolean;
}

const ANALYTICS_METADATA_TTL_MS = 30 * 60 * 1000;
const ANALYTICS_LIST_TTL_MS = 10 * 60 * 1000;

@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  private readonly http = inject(HttpClient);
  private readonly cache = inject(HttpCacheService);
  private readonly baseUrl = '/api/v1/analytics';

  /**
   * Catálogo completo estritamente em memória RAM (LGPD: zero localStorage) com deduplicação in-flight.
   * Mantém chaves separadas para catálogo básico vs. enriquecido com sazonalidade.
   */
  getCatalogProducts(options?: CatalogProductsOptions): Observable<CatalogListResponse> {
    const includeSeasonality = options?.includeSeasonality === true;
    const key = includeSeasonality ? 'analytics:catalog:seasonal' : 'analytics:catalog:basic';
    return this.cache.get(
      key,
      () =>
        includeSeasonality
          ? this.http.get<CatalogListResponse>(`${this.baseUrl}/products`, {
              params: new HttpParams().set('includeSeasonality', 'true'),
            })
          : this.http.get<CatalogListResponse>(`${this.baseUrl}/products`),
      { ttlMs: ANALYTICS_METADATA_TTL_MS, persistNonPii: false },
    );
  }

  /** Estado do cache sem disparar carga (P-069, Q-7). */
  getHealth(): Observable<AnalyticsHealthResponse> {
    return this.http.get<AnalyticsHealthResponse>(`${this.baseUrl}/health`);
  }

  /** Recomendação por produto (P-061), paginada no servidor (P-066). */
  getProductCrossSell(sku: number, page: PageRequest): Observable<ProductCrossSellResponse> {
    return this.http.get<ProductCrossSellResponse>(`${this.baseUrl}/cross-sell/product/${sku}`, {
      params: toPageParams(page),
    });
  }

  /** Recomendação por cliente (P-062 a P-064); o código não vai em query nem header (LGPD-07). */
  getCustomerCrossSell(customerCode: number, page: PageRequest): Observable<CustomerCrossSellResponse> {
    return this.http.get<CustomerCrossSellResponse>(`${this.baseUrl}/cross-sell/customer/${customerCode}`, {
      params: toPageParams(page),
    });
  }

  /** Busca de produto por código ou descrição (contrato §3.6, DC-5). */
  searchProducts(query: string, page: PageRequest): Observable<ProductSearchResponse> {
    return this.http.get<ProductSearchResponse>(`${this.baseUrl}/products/search`, {
      params: toPageParams(page).set('q', query),
    });
  }

  /** Listagem priorizada de clientes por score de churn (P-123). Cache estritamente em RAM (LGPD). */
  getChurnCustomers(
    status: string | null,
    page: PageRequest,
    options?: ChurnQueryOptions,
    forceRefresh = false,
  ): Observable<ChurnCustomersResponse> {
    let params = toChurnParams(page, options);
    if (status) {
      params = params.set('status', status);
    }
    const key = `analytics:churn:customers:${params.toString()}`;
    return this.cache.get(
      key,
      () => this.http.get<ChurnCustomersResponse>(`${this.baseUrl}/churn/customers`, { params }),
      { ttlMs: ANALYTICS_LIST_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  /** Opções de vendedores e cidades para filtros da tela de churn. Cache estritamente em RAM (LGPD). */
  getChurnFilters(forceRefresh = false): Observable<ChurnFilterOptionsResponse> {
    return this.cache.get(
      'analytics:churn:filters',
      () => this.http.get<ChurnFilterOptionsResponse>(`${this.baseUrl}/churn/filters`),
      { ttlMs: ANALYTICS_METADATA_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  /** Detalhe explicativo e diagnóstico do cliente em churn (P-126). */
  getCustomerChurnDetail(customerCode: number): Observable<CustomerChurnDetailResponse> {
    return this.http.get<CustomerChurnDetailResponse>(`${this.baseUrl}/churn/customers/${customerCode}`);
  }

  /** Fila especializada de clientes inativos antigos (P-125). Cache estritamente em RAM (LGPD). */
  getInactiveChurn(
    page: PageRequest,
    options?: ChurnQueryOptions,
    forceRefresh = false,
  ): Observable<InactiveChurnResponse> {
    const params = toChurnParams(page, options);
    const key = `analytics:churn:inactive:${params.toString()}`;
    return this.cache.get(
      key,
      () => this.http.get<InactiveChurnResponse>(`${this.baseUrl}/churn/inactive`, { params }),
      { ttlMs: ANALYTICS_LIST_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  /** Elasticidade do produto (P-096, P-103). */
  getProductElasticity(sku: number, page: PageRequest): Observable<ProductElasticityResponse> {
    return this.http.get<ProductElasticityResponse>(`${this.baseUrl}/elasticity/product/${sku}`, {
      params: toPageParams(page),
    });
  }

  /** Simulação de impacto de reajuste de preço, custo e preço atual opcionais (P-101). */
  simulatePriceChange(request: ElasticitySimulationRequest): Observable<ElasticitySimulationResponse> {
    const {
      sku,
      priceChangePct: pct,
      customerCode,
      costPrice: reqCostPrice,
      currentPrice: reqCurrentPrice,
    } = request;

    const payload: ElasticitySimulationRequest = {
      sku,
      priceChangePct: pct,
      ...(customerCode !== null && customerCode !== undefined ? { customerCode } : {}),
      ...(reqCostPrice !== null && reqCostPrice !== undefined ? { costPrice: reqCostPrice } : {}),
      ...(reqCurrentPrice !== null && reqCurrentPrice !== undefined
        ? { currentPrice: reqCurrentPrice }
        : {}),
    };
    return this.http.post<ElasticitySimulationResponse>(`${this.baseUrl}/elasticity/simulate`, payload);
  }

  /** Opções ativas de tipos e fornecedores para simulação de produto novo (P-141). Cache em RAM. */
  getNewProductOptions(forceRefresh = false): Observable<NewProductOptionsResponse> {
    return this.cache.get(
      'analytics:new-product:options',
      () => this.http.get<NewProductOptionsResponse>(`${this.baseUrl}/new-product/options`),
      { ttlMs: ANALYTICS_METADATA_TTL_MS, persistNonPii: false, forceRefresh },
    );
  }

  /** Simulação conservadora de viabilidade de produto novo sem SKU (P-140 a P-149). */
  simulateNewProductForecast(request: NewProductForecastRequest): Observable<NewProductForecastResponse> {
    const payload: NewProductForecastRequest = {
      tipo: request.tipo,
      fornecedor: request.fornecedor,
      descricao: request.descricao,
      precoVendaPrevisto: request.precoVendaPrevisto,
      ...(request.custoUnitario !== null && request.custoUnitario !== undefined
        ? { custoUnitario: request.custoUnitario }
        : {}),
      ...(request.margemMinimaDesejada !== null && request.margemMinimaDesejada !== undefined
        ? { margemMinimaDesejada: request.margemMinimaDesejada }
        : {}),
      ...(request.horizonMonths !== undefined ? { horizonMonths: request.horizonMonths } : {}),
    };
    return this.http.post<NewProductForecastResponse>(`${this.baseUrl}/new-product/forecast`, payload);
  }
}

function toPageParams(page: PageRequest): HttpParams {
  return new HttpParams().set('limit', page.limit).set('offset', page.offset);
}

function toChurnParams(page: PageRequest, options?: ChurnQueryOptions): HttpParams {
  let params = toPageParams(page);
  if (options?.q?.trim()) {
    params = params.set('q', options.q.trim());
  }
  if (options?.seller) {
    params = params.set('seller', options.seller);
  }
  if (options?.city) {
    params = params.set('city', options.city);
  }
  if (options?.sortBy) {
    params = params.set('sortBy', options.sortBy);
    params = params.set('sortDir', options.sortDir ?? 'desc');
  }
  return params;
}
