/**
 * Specs do DashboardStore: troca de período (URL + recarga dos blocos), erro isolado por bloco,
 * auto-refresh do Relatório do Dia pausado com a aba oculta e carregamento sob demanda das seções diferidas.
 */
import { TestBed, discardPeriodicTasks, fakeAsync, tick } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap } from '@angular/router';
import { BehaviorSubject, Subject, of, throwError } from 'rxjs';
import { AbcData, DashboardEnvelope, TodayData, TodayMeta } from '../models/dashboard.models';
import { DashboardApiService } from '../services/dashboard-api.service';
import { DiscountLimitStorageService } from '../services/discount-limit-storage.service';
import { PageVisibilityService } from '../services/page-visibility.service';
import { META, envelope, makeAbc, makeAbcItems, makeCities, makeOverview, makeRanking, makeSeries, makeToday } from '../testing/dashboard-fixtures';
import { TODAY_REFRESH_MS } from '../utils/dashboard-constants';
import { todayIso } from '../utils/dashboard-dates';
import { DashboardStore } from './dashboard.store';

class FakeVisibility {
  isVisibleNow = true;
  private readonly subject = new Subject<boolean>();
  readonly changes$ = this.subject.asObservable();

  isVisible(): boolean {
    return this.isVisibleNow;
  }

  set(visible: boolean): void {
    this.isVisibleNow = visible;
    this.subject.next(visible);
  }
}

describe('DashboardStore', () => {
  let api: jasmine.SpyObj<DashboardApiService>;
  let router: jasmine.SpyObj<Router>;
  let query$: BehaviorSubject<ReturnType<typeof convertToParamMap>>;
  let visibility: FakeVisibility;
  let limitStorage: { read: jasmine.Spy; write: jasmine.Spy };

  function createStore(params: Record<string, string> = {}): DashboardStore {
    query$ = new BehaviorSubject(convertToParamMap(params));
    TestBed.configureTestingModule({
      providers: [
        DashboardStore,
        { provide: DashboardApiService, useValue: api },
        { provide: Router, useValue: router },
        { provide: ActivatedRoute, useValue: { queryParamMap: query$.asObservable() } },
        { provide: PageVisibilityService, useValue: visibility },
        { provide: DiscountLimitStorageService, useValue: limitStorage },
      ],
    });
    return TestBed.inject(DashboardStore);
  }

  beforeEach(() => {
    visibility = new FakeVisibility();
    limitStorage = { read: jasmine.createSpy('read').and.returnValue(30), write: jasmine.createSpy('write').and.callFake((v: number) => v) };
    router = jasmine.createSpyObj<Router>('Router', ['navigate']);
    router.navigate.and.resolveTo(true);
    api = jasmine.createSpyObj<DashboardApiService>('DashboardApiService', [
      'getToday', 'getOverview', 'getSeries', 'getRankings', 'getCities', 'getAbc', 'getGoals', 'getGoalSuggestions', 'saveGoal',
    ]);
    api.getToday.and.callFake(() => of<DashboardEnvelope<TodayData, TodayMeta>>({ data: makeToday(), meta: { ...META, businessHours: { start: '08:00', end: '18:00' } } }));
    api.getOverview.and.callFake(() => of(envelope(makeOverview(), { reference: { period: 'MES', date: '2026-12-09', start: '2026-12-01', end: '2026-12-09' } })));
    api.getRankings.and.callFake(() => of(envelope(makeRanking())));
    api.getCities.and.callFake(() => of(envelope(makeCities())));
    api.getAbc.and.callFake(() => of({ data: makeAbc(), meta: { ...META, page: 1, limit: 50, totalItems: 120 } }));
  });

  it('inicia em MES, hoje, e carrega o relatório do dia e o período', () => {
    const store = createStore();
    store.init();

    expect(store.period()).toBe('MES');
    expect(store.referenceDate()).toBe(todayIso());
    expect(api.getToday).toHaveBeenCalledTimes(1);
    expect(api.getOverview).toHaveBeenCalledWith({ period: 'MES', date: todayIso() });
    expect(store.today().data?.invoices.count).toBe(130);
    expect(store.overview().data?.goal.source).toBe('DASHBOARD');
    expect(store.todayMeta()?.businessHours?.end).toBe('18:00');
    expect(store.comparisonPhrase()).toBe('comparando com 01–09 nov e 01–09 dez 2025');
  });

  it('lê período e data da URL ao iniciar', () => {
    const store = createStore({ p: 'ANO', d: '2025-03-10' });
    store.init();

    expect(store.period()).toBe('ANO');
    expect(api.getOverview).toHaveBeenCalledWith({ period: 'ANO', date: '2025-03-10' });
  });

  it('troca de período atualiza a URL e recarrega período e seções ativas, sem recarregar o relatório do dia', () => {
    const store = createStore();
    store.init();
    store.activateSection('who');
    store.activateSection('where');
    api.getToday.calls.reset();
    api.getOverview.calls.reset();
    api.getRankings.calls.reset();
    api.getCities.calls.reset();

    store.setPeriod('SEMANA');

    expect(router.navigate).toHaveBeenCalledWith([], jasmine.objectContaining({ queryParams: { p: 'SEMANA', d: store.referenceDate() } }));
    expect(api.getOverview).toHaveBeenCalledWith({ period: 'SEMANA', date: store.referenceDate() });
    expect(api.getRankings).toHaveBeenCalledTimes(2);
    expect(api.getCities).toHaveBeenCalledTimes(1);
    expect(api.getToday).not.toHaveBeenCalled();
  });

  it('não recarrega nada ao escolher o período que já está ativo', () => {
    const store = createStore();
    store.init();
    api.getOverview.calls.reset();
    store.setPeriod('MES');
    expect(api.getOverview).not.toHaveBeenCalled();
    expect(router.navigate).not.toHaveBeenCalled();
  });

  it('aplica mudanças vindas da URL (botão voltar) e ignora a emissão que o próprio store provocou', () => {
    const store = createStore();
    store.init();
    api.getOverview.calls.reset();

    query$.next(convertToParamMap({ p: 'MES', d: todayIso() }));
    expect(api.getOverview).not.toHaveBeenCalled();

    query$.next(convertToParamMap({ p: 'DIA', d: todayIso() }));
    expect(store.period()).toBe('DIA');
    expect(api.getOverview).toHaveBeenCalledWith({ period: 'DIA', date: todayIso() });
  });

  it('ignora datas inválidas ou futuras', () => {
    const store = createStore();
    store.init();
    api.getOverview.calls.reset();
    store.setDate('2999-01-01');
    store.setDate('lixo');
    expect(api.getOverview).not.toHaveBeenCalled();
  });

  it('clicar num mês do gráfico muda para MES com o último dia daquele mês', () => {
    const store = createStore();
    store.init();
    store.selectMonth('2025-03');
    expect(store.period()).toBe('MES');
    expect(store.referenceDate()).toBe('2025-03-31');
    expect(api.getOverview).toHaveBeenCalledWith({ period: 'MES', date: '2025-03-31' });
    store.selectMonth(todayIso().slice(0, 7));
    expect(store.referenceDate()).toBe(todayIso());
  });

  it('erro em um bloco não derruba os demais e mantém os dados anteriores', () => {
    const store = createStore();
    store.init();
    expect(store.overview().data).not.toBeNull();

    api.getOverview.and.returnValue(throwError(() => ({ status: 503, error: { error: 'x', code: 'DSH-004', fields: [] } })));
    store.loadOverview();

    expect(store.overview().error?.code).toBe('DSH-004');
    expect(store.overview().data).not.toBeNull();
    expect(store.overview().isLoading).toBeFalse();
    expect(store.today().error).toBeNull();
    expect(store.today().data).not.toBeNull();
  });

  it('um erro no relatório do dia não impede o carregamento do período', () => {
    api.getToday.and.returnValue(throwError(() => ({ status: 504, error: { code: 'DSH-006' } })));
    const store = createStore();
    store.init();
    expect(store.today().error?.code).toBe('DSH-006');
    expect(store.today().data).toBeNull();
    expect(store.overview().data).not.toBeNull();
  });

  it('seções diferidas só carregam ao serem ativadas, uma única vez', () => {
    const store = createStore();
    store.init();
    expect(api.getRankings).not.toHaveBeenCalled();
    expect(api.getCities).not.toHaveBeenCalled();
    expect(api.getAbc).not.toHaveBeenCalled();

    store.activateSection('abc');
    store.activateSection('abc');
    expect(api.getAbc).toHaveBeenCalledTimes(2); // produtos + clientes
    expect(store.abcProducts().data?.items.length).toBe(50);
  });

  describe('auto-refresh do dashboard', () => {
    it('atualiza tudo a cada 5 minutos com a aba visível e nada com ela oculta', fakeAsync(() => {
      const store = createStore();
      store.init();
      api.getToday.calls.reset();
      api.getOverview.calls.reset();

      tick(TODAY_REFRESH_MS);
      expect(api.getToday).toHaveBeenCalledTimes(1);
      expect(api.getOverview).toHaveBeenCalledTimes(1);

      visibility.set(false);
      tick(TODAY_REFRESH_MS * 2);
      expect(api.getToday).toHaveBeenCalledTimes(1);
      expect(api.getOverview).toHaveBeenCalledTimes(1);

      discardPeriodicTasks();
    }));

    it('sempre atualiza ao voltar para a aba', fakeAsync(() => {
      const store = createStore();
      store.init();
      api.getToday.calls.reset();
      api.getOverview.calls.reset();

      visibility.set(false);
      visibility.set(true);
      expect(api.getToday).toHaveBeenCalledTimes(1);
      expect(api.getOverview).toHaveBeenCalledTimes(1);

      discardPeriodicTasks();
    }));
  });

  describe('Curva ABC', () => {
    it('busca e classe reiniciam a lista; carregar mais acrescenta', () => {
      const store = createStore();
      store.init();
      store.activateSection('abc');
      api.getAbc.calls.reset();

      store.setAbcQuery('products', { q: 'chá', cls: 'A' });
      expect(api.getAbc.calls.mostRecent().args[0]).toEqual(jasmine.objectContaining({ kind: 'products', q: 'chá', cls: 'A', offset: 0 }));

      const more: AbcData = { items: makeAbcItems(20, 50), counts: { A: 211, B: 341, C: 464 }, total: 120 };
      api.getAbc.and.returnValue(of({ data: more, meta: { ...META, page: 2, limit: 50, totalItems: 120 } }));
      store.loadAbc('products', false);
      expect(api.getAbc.calls.mostRecent().args[0].offset).toBe(50);
      expect(store.abcProducts().data?.items.length).toBe(70);
      expect(store.hasMoreAbc('products')).toBeTrue();
    });
  });

  describe('detalhe e ações', () => {
    it('abre o detalhe de um KPI com a série do período e fecha limpando a métrica', () => {
      api.getSeries.and.returnValue(of(envelope(makeSeries('revenue'))));
      const store = createStore();
      store.init();
      store.openDetail('revenue');
      expect(api.getSeries).toHaveBeenCalledWith('revenue', { period: 'MES', date: todayIso() });
      expect(store.detail().data?.metric).toBe('revenue');
      expect(store.detail().data?.points.length).toBe(2);
      store.closeDetail();
      expect(store.detailMetric()).toBeNull();
    });

    it('persiste o limite de alerta de desconto pelo serviço de armazenamento', () => {
      const store = createStore();
      store.setDiscountLimit(25);
      expect(limitStorage.write).toHaveBeenCalledWith(25);
      expect(store.discountLimitPct()).toBe(25);
    });

    it('"ver semana anterior" volta 7 dias e usa o período SEMANA', () => {
      const store = createStore({ p: 'DIA', d: '2026-03-10' });
      store.init();
      store.viewPreviousWeek();
      expect(store.period()).toBe('SEMANA');
      expect(store.referenceDate()).toBe('2026-03-03');
    });
  });
});
