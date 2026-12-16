import { TestBed } from '@angular/core/testing';
import { Subject, of, throwError } from 'rxjs';
import { HttpCacheService } from './http-cache.service';

describe('HttpCacheService', () => {
  let cache: HttpCacheService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    cache = TestBed.inject(HttpCacheService);
    cache.clearAll();
  });

  afterEach(() => {
    cache.clearAll();
  });

  it('retorna cache hit fresco em RAM sem chamar o fetcher novamente dentro do TTL', () => {
    let calls = 0;
    const fetcher = () => {
      calls += 1;
      return of({ valor: calls * 10 });
    };

    let first: { valor: number } | undefined;
    let second: { valor: number } | undefined;

    cache.get('test:ram', fetcher, { ttlMs: 60_000 }).subscribe((v) => (first = v));
    cache.get('test:ram', fetcher, { ttlMs: 60_000 }).subscribe((v) => (second = v));

    expect(calls).toBe(1);
    expect(first).toEqual({ valor: 10 });
    expect(second).toEqual({ valor: 10 });
  });

  it('aplica Stale-While-Revalidate (emite valor stale imediatamente e depois o valor fresco no mesmo Observable)', () => {
    let now = 1_000_000;
    spyOn(Date, 'now').and.callFake(() => now);

    cache.get('test:swr', () => of({ versao: 1 }), { ttlMs: 5_000 }).subscribe();

    // Avança além do TTL para tornar a entrada stale
    now += 10_000;
    const network$ = new Subject<{ versao: number }>();
    const emissions: Array<{ versao: number }> = [];

    cache.get('test:swr', () => network$.asObservable(), { ttlMs: 5_000 }).subscribe((v) => emissions.push(v));

    // Emissão imediata do valor stale
    expect(emissions).toEqual([{ versao: 1 }]);

    // Resposta fresca em background
    network$.next({ versao: 2 });
    network$.complete();

    expect(emissions).toEqual([{ versao: 1 }, { versao: 2 }]);

    // Nova leitura dentro do novo TTL usa o valor fresco em RAM
    let cached: { versao: number } | undefined;
    cache.get('test:swr', () => of({ versao: 99 }), { ttlMs: 5_000 }).subscribe((v) => (cached = v));
    expect(cached).toEqual({ versao: 2 });
  });

  it('mantém o valor stale sem quebrar o stream se a revalidação SWR em background falhar', () => {
    let now = 2_000_000;
    spyOn(Date, 'now').and.callFake(() => now);

    cache.get('test:swr-err', () => of({ ok: true }), { ttlMs: 1_000 }).subscribe();
    now += 5_000;

    const emissions: Array<{ ok: boolean }> = [];
    let errored = false;

    cache
      .get('test:swr-err', () => throwError(() => new Error('offline')), { ttlMs: 1_000 })
      .subscribe({
        next: (v) => emissions.push(v),
        error: () => (errored = true),
      });

    expect(emissions).toEqual([{ ok: true }]);
    expect(errored).toBeFalse();
  });

  it('deduplica requisições simultâneas em voo (inFlight) para a mesma chave', () => {
    let fetcherCalls = 0;
    const response$ = new Subject<{ total: number }>();
    const fetcher = () => {
      fetcherCalls += 1;
      return response$.asObservable();
    };

    const resultsA: Array<{ total: number }> = [];
    const resultsB: Array<{ total: number }> = [];

    cache.get('test:inflight', fetcher).subscribe((v) => resultsA.push(v));
    cache.get('test:inflight', fetcher).subscribe((v) => resultsB.push(v));

    expect(fetcherCalls).toBe(1);

    response$.next({ total: 42 });
    response$.complete();

    expect(resultsA).toEqual([{ total: 42 }]);
    expect(resultsB).toEqual([{ total: 42 }]);
  });

  it('propaga erro em cache miss frio e permite retry na chamada seguinte', () => {
    let calls = 0;
    let errorCount = 0;

    cache
      .get('test:cold-err', () => {
        calls += 1;
        return throwError(() => new Error('503'));
      })
      .subscribe({ error: () => (errorCount += 1) });

    expect(calls).toBe(1);
    expect(errorCount).toBe(1);

    let recovered: string | undefined;
    cache
      .get('test:cold-err', () => {
        calls += 1;
        return of('recuperado');
      })
      .subscribe((v) => (recovered = v));

    expect(calls).toBe(2);
    expect(recovered).toBe('recuperado');
  });

  it('ignora cache quando forceRefresh é true e atualiza o valor armazenado', () => {
    cache.get('test:force', () => of('v1'), { ttlMs: 60_000 }).subscribe();

    let refreshed: string | undefined;
    cache.get('test:force', () => of('v2'), { ttlMs: 60_000, forceRefresh: true }).subscribe((v) => (refreshed = v));
    expect(refreshed).toBe('v2');

    let subsequent: string | undefined;
    cache.get('test:force', () => of('v3'), { ttlMs: 60_000 }).subscribe((v) => (subsequent = v));
    expect(subsequent).toBe('v2');
  });

  it('LGPD: nunca grava em localStorage por padrão (persistNonPii omitido ou false)', () => {
    const setItemSpy = spyOn(Storage.prototype, 'setItem');
    const getItemSpy = spyOn(Storage.prototype, 'getItem');

    cache.get('pii:customers', () => of([{ cliente: 'João' }])).subscribe();
    cache.get('pii:churn', () => of([{ cliente: 'Maria' }]), { persistNonPii: false }).subscribe();

    expect(setItemSpy).not.toHaveBeenCalled();
    expect(getItemSpy).not.toHaveBeenCalled();
  });

  it('persiste em localStorage apenas quando persistNonPii é true e reidrata após recarga (F5)', () => {
    let now = 3_000_000;
    spyOn(Date, 'now').and.callFake(() => now);

    cache
      .get('agg:overview', () => of({ receita: 100 }), {
        ttlMs: 5_000,
        persistNonPii: true,
        storageKey: 'fh_swr_test_overview',
      })
      .subscribe();

    // Simula nova instância após F5 (RAM limpa, localStorage preservado)
    const freshInstance = new HttpCacheService();
    now += 10_000; // stale no localStorage

    const network$ = new Subject<{ receita: number }>();
    const emissions: Array<{ receita: number }> = [];

    freshInstance
      .get('agg:overview', () => network$.asObservable(), {
        ttlMs: 5_000,
        persistNonPii: true,
        storageKey: 'fh_swr_test_overview',
      })
      .subscribe((v) => emissions.push(v));

    expect(emissions).toEqual([{ receita: 100 }]);

    network$.next({ receita: 250 });
    network$.complete();

    expect(emissions).toEqual([{ receita: 100 }, { receita: 250 }]);
    freshInstance.clearAll();
  });

  it('degrada silenciosamente para RAM se localStorage lançar exceção (quota/modo privado)', () => {
    spyOn(Storage.prototype, 'setItem').and.throwError('QuotaExceededError');
    spyOn(Storage.prototype, 'getItem').and.throwError('SecurityError');

    let first: string | undefined;
    let second: string | undefined;
    let calls = 0;

    cache
      .get(
        'agg:quota',
        () => {
          calls += 1;
          return of('ok-ram');
        },
        { persistNonPii: true },
      )
      .subscribe((v) => (first = v));

    cache
      .get(
        'agg:quota',
        () => {
          calls += 1;
          return of('nao-chamado');
        },
        { persistNonPii: true },
      )
      .subscribe((v) => (second = v));

    expect(calls).toBe(1);
    expect(first).toBe('ok-ram');
    expect(second).toBe('ok-ram');
  });

  it('invalida entradas por prefixo e limpa tudo em clearAll', () => {
    cache.get('finance:cash-flow', () => of('cf-1'), { persistNonPii: true }).subscribe();
    cache.get('finance:dre', () => of('dre-1'), { persistNonPii: true }).subscribe();
    cache.get('dashboard:today', () => of('today-1')).subscribe();

    cache.invalidate('finance:');

    let cfNext: string | undefined;
    let todayNext: string | undefined;
    cache.get('finance:cash-flow', () => of('cf-2'), { persistNonPii: true }).subscribe((v) => (cfNext = v));
    cache.get('dashboard:today', () => of('today-2')).subscribe((v) => (todayNext = v));

    expect(cfNext).toBe('cf-2');
    expect(todayNext).toBe('today-1');

    cache.clearAll();

    let todayAfterClear: string | undefined;
    cache.get('dashboard:today', () => of('today-3')).subscribe((v) => (todayAfterClear = v));
    expect(todayAfterClear).toBe('today-3');
  });
});
