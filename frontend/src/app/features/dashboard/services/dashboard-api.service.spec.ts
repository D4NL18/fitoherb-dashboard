/**
 * Specs do cliente HTTP do dashboard: rotas, parâmetros de consulta e corpo da gravação de meta (contrato v1.2.0).
 */
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { HttpCacheService } from '../../../core/http/http-cache.service';
import { DashboardApiService } from './dashboard-api.service';

describe('DashboardApiService', () => {
  let api: DashboardApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    TestBed.inject(HttpCacheService).clearAll();
    api = TestBed.inject(DashboardApiService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('consulta /today sem parâmetros', () => {
    api.getToday().subscribe();
    const req = http.expectOne('/api/v1/dashboard/today');
    expect(req.request.method).toBe('GET');
    req.flush({});
  });

  it('envia period e date em /overview e /series/{metric}', () => {
    api.getOverview({ period: 'SEMANA', date: '2026-12-09' }).subscribe();
    const overview = http.expectOne((r) => r.url === '/api/v1/dashboard/overview');
    expect(overview.request.params.get('period')).toBe('SEMANA');
    expect(overview.request.params.get('date')).toBe('2026-12-09');
    overview.flush({});

    api.getSeries('grossMargin', { period: 'MES', date: '2026-12-09' }).subscribe();
    http.expectOne((r) => r.url === '/api/v1/dashboard/series/grossMargin').flush({});
  });

  it('pede rankings por dimensão com ou sem limite e cidades por período', () => {
    api.getRankings({ period: 'MES', date: '2026-12-09' }, 'SUPPLIER').subscribe();
    const allReq = http.expectOne((r) => r.url === '/api/v1/dashboard/rankings');
    expect(allReq.request.params.get('dimension')).toBe('SUPPLIER');
    expect(allReq.request.params.has('limit')).toBeFalse();
    allReq.flush({});

    api.getRankings({ period: 'MES', date: '2026-12-09' }, 'SUPPLIER', 15).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/dashboard/rankings');
    expect(req.request.params.get('dimension')).toBe('SUPPLIER');
    expect(req.request.params.get('limit')).toBe('15');
    req.flush({});

    api.getCities({ period: 'ANO', date: '2026-12-09' }).subscribe();
    http.expectOne((r) => r.url === '/api/v1/dashboard/cities').flush({});
  });

  it('Curva ABC de produtos envia q e cls na query somente quando informados', () => {
    api.getAbc({ kind: 'products', period: 'MES', date: '2026-12-09', q: '', cls: null, limit: 50, offset: 0 }).subscribe();
    const bare = http.expectOne((r) => r.url === '/api/v1/dashboard/abc/products');
    expect(bare.request.params.has('q')).toBeFalse();
    expect(bare.request.params.has('cls')).toBeFalse();
    bare.flush({});

    api.getAbc({ kind: 'products', period: 'MES', date: '2026-12-09', q: 'chá', cls: 'B', limit: 50, offset: 50 }).subscribe();
    const filtered = http.expectOne((r) => r.url === '/api/v1/dashboard/abc/products');
    expect(filtered.request.method).toBe('GET');
    expect(filtered.request.params.get('q')).toBe('chá');
    expect(filtered.request.params.get('cls')).toBe('B');
    expect(filtered.request.params.get('offset')).toBe('50');
    filtered.flush({});
  });

  it('Curva ABC de clientes sem busca usa GET sem q', () => {
    api.getAbc({ kind: 'customers', period: 'MES', date: '2026-12-09', q: '', cls: 'A', limit: 50, offset: 0 }).subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/dashboard/abc/customers');
    expect(req.request.method).toBe('GET');
    expect(req.request.params.has('q')).toBeFalse();
    expect(req.request.params.get('cls')).toBe('A');
    req.flush({});
  });

  it('busca de clientes vai por POST com corpo JSON e nunca na URL (CD-1)', () => {
    api.getAbc({ kind: 'customers', period: 'MES', date: '2026-12-09', q: 'cliente 1', cls: null, limit: 50, offset: 50 }).subscribe();
    const req = http.expectOne('/api/v1/dashboard/abc/customers/search');
    expect(req.request.method).toBe('POST');
    expect(req.request.urlWithParams).not.toContain('cliente');
    expect(req.request.body).toEqual({ period: 'MES', date: '2026-12-09', q: 'cliente 1', limit: 50, offset: 50 });
    req.flush({});

    api.getAbc({ kind: 'customers', period: 'ANO', date: '2026-12-09', q: 'cliente 2', cls: 'C', limit: 50, offset: 0 }).subscribe();
    const withClass = http.expectOne('/api/v1/dashboard/abc/customers/search');
    expect(withClass.request.body).toEqual({ period: 'ANO', date: '2026-12-09', q: 'cliente 2', cls: 'C', limit: 50, offset: 0 });
    withClass.flush({});
  });

  it('metas: leitura por ano, sugestões por mês e gravação com versão esperada', () => {
    api.getGoals(2026).subscribe();
    expect(http.expectOne((r) => r.url === '/api/v1/dashboard/goals').request.params.get('year')).toBe('2026');

    api.getGoalSuggestions('2026-12').subscribe();
    http.expectOne('/api/v1/dashboard/goals/2026-12/suggestions').flush({});

    api.saveGoal('2026-12', { value: 4_000_000, expectedVersion: '17' }).subscribe();
    const put = http.expectOne('/api/v1/dashboard/goals/2026-12');
    expect(put.request.method).toBe('PUT');
    expect(put.request.body).toEqual({ value: 4_000_000, expectedVersion: '17' });
    put.flush({});
    http.match(() => true).forEach((r) => r.flush({}));
  });
});
