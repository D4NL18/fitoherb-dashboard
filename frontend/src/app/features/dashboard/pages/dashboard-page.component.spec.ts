/**
 * Smoke do DashboardPageComponent com API falsa: relatório do dia, filtro de período, estados de erro isolado por bloco
 * e estado vazio. Blocos diferidos (@defer) ficam em modo manual para não carregar o Leaflet nos testes.
 */
import { DeferBlockBehavior, TestBed, ComponentFixture } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { DashboardApiService } from '../services/dashboard-api.service';
import { META, envelope, makeComparison, makeOverview, makeSeries, makeToday } from '../testing/dashboard-fixtures';
import { DashboardPageComponent } from './dashboard-page.component';

describe('DashboardPageComponent', () => {
  let api: jasmine.SpyObj<DashboardApiService>;
  let fixture: ComponentFixture<DashboardPageComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  beforeEach(async () => {
    api = jasmine.createSpyObj<DashboardApiService>('DashboardApiService', ['getToday', 'getOverview', 'getSeries', 'getGoalSuggestions', 'getGoals', 'getOrdersByPerson']);
    api.getToday.and.returnValue(of({ data: makeToday(), meta: { ...META, businessHours: { start: '08:00', end: '18:00' } } }));
    api.getOverview.and.returnValue(of(envelope(makeOverview(), { reference: { period: 'MES', date: '2026-12-09', start: '2026-12-01', end: '2026-12-09' } })));
    await TestBed.configureTestingModule({
      imports: [DashboardPageComponent],
      deferBlockBehavior: DeferBlockBehavior.Manual,
      providers: [
        provideRouter([]),
        { provide: DashboardApiService, useValue: api },
      ],
    }).compileComponents();
  });

  function render(): void {
    fixture = TestBed.createComponent(DashboardPageComponent);
    fixture.detectChanges();
  }

  it('renderiza o relatório do dia, o filtro com Mês ativo e os KPIs do período', () => {
    render();
    const text = el().textContent ?? '';
    expect(text).toContain('Relatório do dia');
    expect(text).toContain('R$ 280.000,00');
    expect(text).toContain('Composição da venda de hoje');
    expect(text).not.toContain('Desconto por vendedor');
    expect(text).toContain('atualizado às');
    expect(el().querySelectorAll('[role="radio"]').length).toBe(4);
    expect(el().querySelector('[role="radio"][aria-checked="true"]')?.textContent).toContain('Mês');
    expect(text).toContain('R$ 1.234.567,89');
    expect(text).toContain('Meta de dezembro');
    expect(text).toContain('comparando com 01–09 nov e 01–09 dez 2025');
    expect(el().querySelectorAll('app-dsh-kpi-card').length).toBe(6);
  });

  it('títulos sem numerais circulados e sem códigos internos na tela', () => {
    render();
    const text = el().textContent ?? '';
    expect(text).not.toMatch(/[\u2460-\u2473]/);
    expect(text).not.toMatch(/P-\d{3}/);
    expect(el().querySelector('#dsh-period-heading')?.classList).toContain('dsh-sr-only');
  });

  it('sem nada faturado nem a faturar, troca a cascata de zeros por "Ainda sem vendas hoje"', () => {
    const empty = makeToday();
    empty.forecast = { ...empty.forecast, invoiced: 0, toInvoice: 0, total: 0 };
    api.getToday.and.returnValue(of({ data: empty, meta: { ...META, businessHours: { start: '08:00', end: '18:00' } } }));
    render();
    expect(el().textContent).toContain('Ainda sem vendas hoje');
    expect(el().querySelector('app-dsh-today-composition-card')).toBeNull();
    expect(el().querySelector('app-dsh-today-forecast-card')).toBeNull();
  });

  it('o refresh do período marca o bloco com aria-busy', () => {
    render();
    expect(el().querySelector('.dsh-grid.is-refreshing')).toBeNull();
    expect(el().querySelector('app-dsh-revenue-goal-card')?.closest('.dsh-grid')?.getAttribute('aria-busy')).toBe('false');
  });

  it('o último KPI ocupa a linha inteira quando sobra sozinho', () => {
    render();
    const wrappers = Array.from(el().querySelectorAll('app-dsh-kpi-card')).map((c) => c.parentElement as HTMLElement);
    expect(wrappers[wrappers.length - 1].classList).toContain('dsh-span-last');
    expect(wrappers[0].classList).not.toContain('dsh-span-last');
  });

  it('trocar o período no filtro consulta o período novo', () => {
    render();
    (Array.from(el().querySelectorAll<HTMLElement>('[role="radio"]')).find((b) => b.textContent?.includes('Semana')) as HTMLElement).click();
    fixture.detectChanges();
    expect(api.getOverview).toHaveBeenCalledWith(jasmine.objectContaining({ period: 'SEMANA' }));
  });

  it('erro no relatório do dia aparece só nesse bloco; o período continua visível', () => {
    api.getToday.and.returnValue(throwError(() => ({ status: 503, error: { code: 'DSH-004' } })));
    render();
    const alerts = el().querySelectorAll('.dsh-alert.is-error');
    expect(alerts.length).toBe(1);
    expect(alerts[0].textContent).toContain('DSH-004');
    expect(el().textContent).toContain('R$ 1.234.567,89');
  });

  it('período sem venda mostra o estado vazio com a ação "Ver semana anterior"', () => {
    const empty = makeOverview();
    empty.kpis.revenue = makeComparison(0);
    empty.kpis.orders = makeComparison(0);
    api.getOverview.and.returnValue(of(envelope(empty, { reference: { period: 'DIA', date: '2026-12-07', start: '2026-12-06', end: '2026-12-07' } })));
    render();
    expect(el().textContent).toContain('Nenhuma venda entre 06/12 e 07/12');
    expect(Array.from(el().querySelectorAll('button')).some((b) => b.textContent?.includes('Ver semana anterior'))).toBeTrue();
    expect(el().querySelectorAll('app-dsh-kpi-card').length).toBe(0);
  });

  it('sem meta cadastrada avisa que a meta vem do ERP, sem botão de edição', () => {
    const noGoal = makeOverview();
    noGoal.goal = { ...noGoal.goal, source: 'NONE', value: null, achievedPct: null, expectedPctToDate: null, dailyGoal: null };
    api.getOverview.and.returnValue(of(envelope(noGoal)));
    render();
    expect(el().textContent).toContain('Nenhuma meta cadastrada no ERP');
    expect(Array.from(el().querySelectorAll('button')).some((b) => b.textContent?.includes('Meta'))).toBeFalse();
  });

  it('o cartão Pedidos abre o modal por pessoa do período', () => {
    api.getOrdersByPerson.and.returnValue(of(envelope({ roles: [{ role: 'SELLER' as const, label: 'Vendedor', people: [{ name: 'ANA', orders: 3, total: 100 }] }] })));
    render();
    (el().querySelectorAll('app-dsh-kpi-card')[3].querySelector('.dsh-card__hit') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(api.getOrdersByPerson).toHaveBeenCalledWith(jasmine.objectContaining({ period: 'MES' }));
    expect(el().querySelector('[role="dialog"]')?.textContent).toContain('ANA');
  });

  it('abre o modal de detalhe ao ativar um KPI', () => {
    api.getSeries.and.returnValue(of(envelope(makeSeries('avgTicket'))));
    render();
    (el().querySelectorAll('app-dsh-kpi-card')[1].querySelector('.dsh-card__hit') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(api.getSeries).toHaveBeenCalledWith('avgTicket', jasmine.objectContaining({ period: 'MES' }));
    expect(el().querySelector('[role="dialog"]')).not.toBeNull();
    expect(el().querySelector('[role="dialog"] table')).not.toBeNull();
  });
});
