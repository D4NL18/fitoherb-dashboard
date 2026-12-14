import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { AccessDeniedService } from './access-denied.service';
import { authInterceptor, resetAuthRedirectForTesting } from './auth.interceptor';
import { WINDOW_NAVIGATOR, buildLoginRedirect, safeExternalUrl } from './auth-session';

describe('authInterceptor (sessão do hub, ADR-012)', () => {
  const currentHref = 'https://dashboard.fitoherb.com.br/financeiro?mes=2026-11';
  let assigned: string[];
  let http: HttpClient;
  let backend: HttpTestingController;

  beforeEach(() => {
    assigned = [];
    resetAuthRedirectForTesting();
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: WINDOW_NAVIGATOR, useValue: { currentHref: () => currentHref, assign: (url: string) => assigned.push(url) } },
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('envia o cookie da sessão (withCredentials)', () => {
    http.get('/api/v1/dashboard/today').subscribe();
    const req = backend.expectOne('/api/v1/dashboard/today');
    expect(req.request.withCredentials).toBeTrue();
    req.flush({});
  });

  it('envia X-Requested-With: XMLHttpRequest (CSRF, S-06) também nas escritas', () => {
    http.put('/api/v1/dashboard/goals/2026-12', { value: 1 }).subscribe();
    const req = backend.expectOne('/api/v1/dashboard/goals/2026-12');
    expect(req.request.headers.get('X-Requested-With')).toBe('XMLHttpRequest');
    expect(req.request.withCredentials).toBeTrue();
    req.flush({});
  });

  it('401 redireciona uma vez para o login do hub com voltar = URL atual', () => {
    http.get('/api/a').subscribe({ error: () => undefined });
    http.get('/api/b').subscribe({ error: () => undefined });
    const body = { error: 'x', code: 'AUT-001', loginUrl: 'https://fitoherb.com.br/login' };
    backend.expectOne('/api/a').flush(body, { status: 401, statusText: 'Unauthorized' });
    backend.expectOne('/api/b').flush(body, { status: 401, statusText: 'Unauthorized' });
    expect(assigned).toEqual([
      'https://fitoherb.com.br/login?voltar=https%3A%2F%2Fdashboard.fitoherb.com.br%2Ffinanceiro%3Fmes%3D2026-11',
    ]);
  });

  it('401 com loginUrl inseguro usa o login padrão', () => {
    http.get('/api/a').subscribe({ error: () => undefined });
    backend.expectOne('/api/a').flush({ error: 'x', code: 'AUT-001', loginUrl: 'javascript:alert(1)' }, { status: 401, statusText: 'Unauthorized' });
    expect(assigned[0].startsWith('https://fitoherb.com.br/login?voltar=')).toBeTrue();
  });

  it('403 AUT-002 liga a tela "Sem acesso" sem redirecionar', () => {
    http.get('/api/a').subscribe({ error: () => undefined });
    backend.expectOne('/api/a').flush({ error: 'x', code: 'AUT-002', hubUrl: 'https://fitoherb.com.br/admin' }, { status: 403, statusText: 'Forbidden' });
    const denied = TestBed.inject(AccessDeniedService);
    expect(denied.denied()).toBeTrue();
    expect(denied.hubUrl()).toBe('https://fitoherb.com.br/admin');
    expect(assigned).toEqual([]);
  });

  it('outros 403 (regra de negócio) não trocam a tela', () => {
    http.get('/api/a').subscribe({ error: () => undefined });
    backend.expectOne('/api/a').flush({ error: 'x', code: 'DSH-009' }, { status: 403, statusText: 'Forbidden' });
    expect(TestBed.inject(AccessDeniedService).denied()).toBeFalse();
  });
});

describe('auth-session', () => {
  it('safeExternalUrl aceita https e http só em localhost, recusa userinfo', () => {
    expect(safeExternalUrl('https://fitoherb.com.br/login', 'f')).toBe('https://fitoherb.com.br/login');
    expect(safeExternalUrl('http://localhost:4200/login', 'f')).toBe('http://localhost:4200/login');
    expect(safeExternalUrl('http://fitoherb.com.br/login', 'f')).toBe('f');
    expect(safeExternalUrl('https://user:pw@evil.example/login', 'f')).toBe('f');
    expect(safeExternalUrl(undefined, 'f')).toBe('f');
  });

  it('buildLoginRedirect codifica a URL como encodeURIComponent', () => {
    expect(buildLoginRedirect('https://x/login', 'https://d/a?b=1&c=2')).toBe('https://x/login?voltar=https%3A%2F%2Fd%2Fa%3Fb%3D1%26c%3D2');
  });
});
