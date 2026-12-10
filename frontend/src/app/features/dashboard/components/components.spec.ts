/**
 * Specs dos componentes do dashboard: previsão do dia (status/selo), tabela ABC (filtro e debounce),
 * modal de meta (sugestões, ±1 p.p., conflito 409) e casca de modal (Esc, foco preso, retorno do foco).
 */
import { Component, signal } from '@angular/core';
import { ComponentFixture, TestBed, fakeAsync, tick } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { AbcBlockState, createAbcBlockState } from '../models/dashboard.models';
import { DashboardApiService } from '../services/dashboard-api.service';
import { META, envelope, makeAbc, makeForecast, makeOverview, makeSuggestions } from '../testing/dashboard-fixtures';
import { RevenueGoalCardComponent } from './revenue-goal-card/revenue-goal-card.component';
import { SEARCH_DEBOUNCE_MS } from '../utils/dashboard-constants';
import { DASHBOARD_HELP } from '../utils/dashboard-help-copy';
import { AbcTableComponent } from './abc-table/abc-table.component';
import { GoalModalComponent } from './goal-modal/goal-modal.component';
import { ModalShellComponent } from './modal-shell/modal-shell.component';
import { TodayForecastCardComponent } from './today-forecast-card/today-forecast-card.component';

describe('TodayForecastCardComponent', () => {
  let fixture: ComponentFixture<TodayForecastCardComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  beforeEach(() => {
    fixture = TestBed.createComponent(TodayForecastCardComponent);
  });

  function render(overrides: Parameters<typeof makeForecast>[0] = {}): void {
    fixture.componentRef.setInput('forecast', makeForecast(overrides));
    fixture.detectChanges();
  }

  it('mostra o total, o selo "No caminho da meta" e os mini-cards', () => {
    render();
    expect(el().textContent).toContain('R$ 280.000,00');
    expect(el().querySelector('.tag-positive')?.textContent).toContain('No caminho da meta');
    expect(el().textContent).toContain('Ritmo atual');
    expect(el().textContent).toContain('Projeção às 18h');
    expect(el().textContent).toContain('250%');
    expect(el().querySelector('.bar__goal')).not.toBeNull();
  });

  it('destaca faturado e a faturar acima da previsão do dia', () => {
    render();
    const values = Array.from(el().querySelectorAll('.split__value')).map((v) => v.textContent?.trim());
    expect(values).toEqual(['R$ 180.000,00', 'R$ 100.000,00']);
    expect(el().querySelector('.total')?.textContent).toContain('Previsão do dia');
    expect(el().querySelector('.total__value')?.textContent).toContain('R$ 280.000,00');
  });

  it('muda o selo conforme o status (Atenção, Abaixo da meta)', () => {
    render({ status: 'ATTENTION' });
    expect(el().querySelector('.tag-warning')?.textContent).toContain('Atenção');
    render({ status: 'BELOW' });
    expect(el().querySelector('.tag-critical')?.textContent).toContain('Abaixo da meta');
  });

  it('sem meta: selo cinza, link "Definir meta" e sem marcador', () => {
    const spy = jasmine.createSpy('defineGoal');
    fixture.componentInstance.defineGoal.subscribe(spy);
    render({ status: 'NO_GOAL', dayGoal: null, invoicedGoalPct: null, totalGoalPct: null });
    expect(el().querySelector('.tag-neutral')?.textContent).toContain('Sem meta');
    expect(el().querySelector('.bar__goal')).toBeNull();
    const link = Array.from(el().querySelectorAll('button')).find((b) => b.textContent?.includes('Definir meta'));
    link?.click();
    expect(spy).toHaveBeenCalled();
  });

  it('antes do expediente exibe "Expediente não iniciado"', () => {
    render({ pacePerHour: null, projection18h: null, projection18hGoalPct: null, hoursLeft: 10 });
    expect(el().textContent).toContain('Expediente não iniciado');
    expect(el().textContent).not.toContain('Ritmo atual');
  });

  it('projeção abaixo de 100% da meta usa o indicador de queda', () => {
    render({ projection18hGoalPct: 0.85 });
    expect(el().querySelector('.mini__pct')?.textContent).toContain('▼');
    expect(el().querySelector('.mini__pct')?.classList).toContain('is-negative');
  });
});

describe('AbcTableComponent', () => {
  let fixture: ComponentFixture<AbcTableComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  function render(state: AbcBlockState): void {
    fixture.componentRef.setInput('title', 'Produtos');
    fixture.componentRef.setInput('titleId', 'abc-products');
    fixture.componentRef.setInput('help', DASHBOARD_HELP.abc);
    fixture.componentRef.setInput('state', state);
    fixture.detectChanges();
  }

  const loaded = (cls: AbcBlockState['query']['cls'] = null): AbcBlockState => ({
    ...createAbcBlockState(),
    data: makeAbc(),
    totalItems: 120,
    query: { q: '', cls },
  });

  beforeEach(() => {
    fixture = TestBed.createComponent(AbcTableComponent);
  });

  it('mostra as contagens A/B/C, as linhas e o selo da classe', () => {
    render(loaded());
    const text = el().textContent ?? '';
    expect(text).toContain('211');
    expect(text).toContain('341');
    expect(text).toContain('464');
    expect(el().querySelectorAll('tbody tr').length).toBe(50);
    expect(el().querySelector('tbody .badge.is-a')).not.toBeNull();
    expect(text).toContain('50 de 120 itens');
  });

  it('chips de classe fazem toggle: ativa e desativa o filtro', () => {
    const spy = jasmine.createSpy('queryChange');
    fixture.componentInstance.queryChange.subscribe(spy);
    render(loaded());
    const chips = el().querySelectorAll<HTMLButtonElement>('.tools__chips button');
    chips[1].click();
    expect(spy).toHaveBeenCalledWith({ cls: 'B' });

    render(loaded('B'));
    el().querySelectorAll<HTMLButtonElement>('.tools__chips button')[1].click();
    expect(spy).toHaveBeenCalledWith({ cls: null });
    expect(el().querySelectorAll('.tools__chips button')[1].getAttribute('aria-pressed')).toBe('true');
  });

  it('busca com debounce de 300 ms e ignora termos com menos de 2 caracteres', fakeAsync(() => {
    const spy = jasmine.createSpy('queryChange');
    fixture.componentInstance.queryChange.subscribe(spy);
    render(loaded());
    const input = el().querySelector<HTMLInputElement>('input[type="search"]') as HTMLInputElement;

    input.value = 'ch';
    input.dispatchEvent(new Event('input'));
    input.value = 'chá';
    input.dispatchEvent(new Event('input'));
    tick(SEARCH_DEBOUNCE_MS - 1);
    expect(spy).not.toHaveBeenCalled();
    tick(1);
    expect(spy).toHaveBeenCalledOnceWith({ q: 'chá' });

    input.value = 'c';
    input.dispatchEvent(new Event('input'));
    tick(SEARCH_DEBOUNCE_MS);
    expect(spy).toHaveBeenCalledWith({ q: '' });
  }));

  it('um termo curto sem busca anterior não dispara requisição', fakeAsync(() => {
    const spy = jasmine.createSpy('queryChange');
    fixture.componentInstance.queryChange.subscribe(spy);
    render(loaded());
    const input = el().querySelector<HTMLInputElement>('input[type="search"]') as HTMLInputElement;
    input.value = 'c';
    input.dispatchEvent(new Event('input'));
    tick(SEARCH_DEBOUNCE_MS);
    expect(spy).not.toHaveBeenCalled();
  }));

  it('"Carregar mais" só aparece com mais itens no servidor', () => {
    const spy = jasmine.createSpy('loadMore');
    fixture.componentInstance.loadMore.subscribe(spy);
    fixture.componentRef.setInput('hasMore', true);
    render(loaded());
    const button = Array.from(el().querySelectorAll('button')).find((b) => b.textContent?.includes('Carregar mais'));
    button?.click();
    expect(spy).toHaveBeenCalled();

    fixture.componentRef.setInput('hasMore', false);
    fixture.detectChanges();
    expect(Array.from(el().querySelectorAll('button')).some((b) => b.textContent?.includes('Carregar mais'))).toBeFalse();
  });

  it('exibe skeleton enquanto carrega e empty state sem resultados', () => {
    render({ ...createAbcBlockState(), isLoading: true });
    expect(el().querySelector('[aria-busy="true"]')).not.toBeNull();
    render({ ...loaded(), data: { items: [], counts: { A: 0, B: 0, C: 0 }, total: 0 } });
    expect(el().textContent).toContain('Nenhum item encontrado');
  });
});

describe('GoalModalComponent', () => {
  let api: jasmine.SpyObj<DashboardApiService>;
  let fixture: ComponentFixture<GoalModalComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  const goals = (value: number, version: string) =>
    of({ data: { items: [{ month: '2026-12', value, updatedAt: '2026-12-01T10:00:00Z', updatedBy: 'ana' }] }, meta: { ...META, version } });

  beforeEach(() => {
    api = jasmine.createSpyObj<DashboardApiService>('DashboardApiService', ['getGoalSuggestions', 'getGoals', 'saveGoal']);
    api.getGoalSuggestions.and.returnValue(of(envelope(makeSuggestions())));
    api.getGoals.and.returnValue(of({ data: { items: [] }, meta: { ...META, version: '17' } }));
    TestBed.configureTestingModule({ providers: [{ provide: DashboardApiService, useValue: api }] });
    fixture = TestBed.createComponent(GoalModalComponent);
    fixture.componentRef.setInput('month', '2026-12');
    fixture.detectChanges();
  });

  const input = (): HTMLInputElement => el().querySelector('#dsh-goal-input') as HTMLInputElement;
  const buttonByText = (text: string): HTMLButtonElement | undefined =>
    Array.from(el().querySelectorAll<HTMLButtonElement>('button')).find((b) => b.textContent?.includes(text));

  function type(value: string): void {
    input().value = value;
    input().dispatchEvent(new Event('input'));
    fixture.detectChanges();
  }

  it('carrega referências (até 5) e as 3 sugestões do mês', () => {
    expect(api.getGoalSuggestions).toHaveBeenCalledWith('2026-12');
    expect(el().querySelectorAll('.refs__row').length).toBe(5);
    expect(el().querySelectorAll('.sug').length).toBe(3);
    expect(el().textContent).toContain('Dez/2026');
  });

  it('clicar na sugestão preenche o campo e libera "Salvar meta"', () => {
    expect(buttonByText('Salvar meta')?.disabled).toBeTrue();
    (el().querySelector('.sug__use') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(input().value).toBe('4.081.000,00');
    expect(buttonByText('Salvar meta')?.disabled).toBeFalse();
    expect(el().textContent).toContain('por dia útil');
    expect(el().textContent).toContain('21 dias úteis');
  });

  it('chip ± ajusta 1 p.p. e recalcula o valor localmente', () => {
    const firstSug = el().querySelector('.sug') as HTMLElement;
    (firstSug.querySelector('button[aria-label="Aumentar 1 ponto percentual"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(firstSug.querySelector('.sug__use')?.textContent).toContain('+11%');
    (firstSug.querySelector('.sug__use') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(parseFloat(input().value.replace(/\./g, '').replace(',', '.'))).toBeGreaterThan(4_081_000);
    expect(api.getGoalSuggestions).toHaveBeenCalledTimes(1);
  });

  it('sugestão de valor fixo (ERP) não tem botões ±', () => {
    const erp = el().querySelectorAll('.sug')[2];
    expect(erp.querySelector('.sug__step')).toBeNull();
  });

  it('valor inválido mantém "Salvar meta" desabilitado', () => {
    type('0');
    expect(buttonByText('Salvar meta')?.disabled).toBeTrue();
    type('150.000.000,00');
    expect(buttonByText('Salvar meta')?.disabled).toBeTrue();
  });

  it('salva com a versão esperada e emite "saved"', () => {
    api.saveGoal.and.returnValue(of({ data: { month: '2026-12', value: 4_000_000, updatedAt: 'x' }, meta: { version: '18' } }));
    const saved = jasmine.createSpy('saved');
    fixture.componentInstance.saved.subscribe(saved);
    type('4.000.000,00');
    buttonByText('Salvar meta')?.click();
    fixture.detectChanges();
    expect(api.saveGoal).toHaveBeenCalledWith('2026-12', { value: 4_000_000, expectedVersion: '17' });
    expect(saved).toHaveBeenCalled();
  });

  it('409 DSH-003 mostra o banner âmbar e permite sobrescrever com a versão nova', () => {
    api.saveGoal.and.returnValue(throwError(() => ({ status: 409, error: { error: 'conflito', code: 'DSH-003', fields: [] } })));
    api.getGoals.and.returnValue(goals(4_200_000, '18'));
    type('4.000.000,00');
    buttonByText('Salvar meta')?.click();
    fixture.detectChanges();

    const banner = el().querySelector('.dsh-alert.is-warning');
    expect(banner?.textContent).toContain('alterada por outra pessoa');
    expect(banner?.textContent).toContain('R$ 4.200.000,00');

    api.saveGoal.and.returnValue(of({ data: { month: '2026-12', value: 4_000_000, updatedAt: 'x' }, meta: { version: '19' } }));
    buttonByText('Sobrescrever')?.click();
    fixture.detectChanges();
    expect(api.saveGoal.calls.mostRecent().args).toEqual(['2026-12', { value: 4_000_000, expectedVersion: '18' }]);
    expect(el().querySelector('.dsh-alert.is-warning')).toBeNull();
  });

  it('409 + "Usar a nova" substitui o valor digitado pela meta vigente', () => {
    api.saveGoal.and.returnValue(throwError(() => ({ status: 409, error: { code: 'DSH-003' } })));
    api.getGoals.and.returnValue(goals(4_200_000, '18'));
    type('4.000.000,00');
    buttonByText('Salvar meta')?.click();
    fixture.detectChanges();
    buttonByText('Usar a nova')?.click();
    fixture.detectChanges();
    expect(input().value).toBe('4.200.000,00');
    expect(el().querySelector('.dsh-alert.is-warning')).toBeNull();
  });

  it('navega entre meses recarregando as referências', () => {
    (el().querySelector('button[aria-label="Próximo mês"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(api.getGoalSuggestions).toHaveBeenCalledWith('2027-01');
    expect(el().textContent).toContain('Jan/2027');
  });

  it('erro não-409 aparece com código e permite tentar de novo', () => {
    api.saveGoal.and.returnValue(throwError(() => ({ status: 503, error: { code: 'DSH-005' } })));
    type('4.000.000,00');
    buttonByText('Salvar meta')?.click();
    fixture.detectChanges();
    expect(el().querySelector('.dsh-alert.is-error')?.textContent).toContain('DSH-005');
  });
});

@Component({
  standalone: true,
  imports: [ModalShellComponent],
  template: `
    <button id="opener" type="button" (click)="isOpen.set(true)">Abrir</button>
    @if (isOpen()) {
      <app-dsh-modal title="Teste" (closed)="onClose()">
        <button id="first" type="button">Primeiro</button>
        <button id="last" type="button">Último</button>
      </app-dsh-modal>
    }
  `,
})
class ModalHostComponent {
  readonly isOpen = signal(false);
  closedCount = 0;

  onClose(): void {
    this.closedCount++;
    this.isOpen.set(false);
  }
}

describe('ModalShellComponent', () => {
  let fixture: ComponentFixture<ModalHostComponent>;
  const root = (): HTMLElement => fixture.nativeElement as HTMLElement;

  beforeEach(() => {
    fixture = TestBed.createComponent(ModalHostComponent);
    document.body.appendChild(root());
    fixture.detectChanges();
    (root().querySelector('#opener') as HTMLButtonElement).focus();
    (root().querySelector('#opener') as HTMLButtonElement).click();
    fixture.detectChanges();
  });

  afterEach(() => root().remove());

  it('expõe role=dialog, aria-modal e título associado', () => {
    const dialog = root().querySelector('[role="dialog"]') as HTMLElement;
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    expect(root().querySelector(`#${dialog.getAttribute('aria-labelledby')}`)?.textContent).toContain('Teste');
  });

  it('Esc fecha e devolve o foco ao elemento de origem', () => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    fixture.detectChanges();
    expect(fixture.componentInstance.closedCount).toBe(1);
    expect(root().querySelector('[role="dialog"]')).toBeNull();
    expect(document.activeElement?.id).toBe('opener');
  });

  it('prende o foco: Tab no último volta ao primeiro e Shift+Tab no primeiro vai ao último', () => {
    const dialog = root().querySelector('[role="dialog"]') as HTMLElement;
    const close = dialog.querySelector('button[aria-label="Fechar"]') as HTMLButtonElement;
    const last = dialog.querySelector('#last') as HTMLButtonElement;

    last.focus();
    dialog.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true, cancelable: true }));
    expect(document.activeElement).toBe(close);

    dialog.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', shiftKey: true, bubbles: true, cancelable: true }));
    expect(document.activeElement).toBe(last);
  });

  it('clicar no fundo fecha; clicar dentro do diálogo não', () => {
    const dialog = root().querySelector('[role="dialog"]') as HTMLElement;
    dialog.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    expect(fixture.componentInstance.closedCount).toBe(0);
    (root().querySelector('.modal-backdrop') as HTMLElement).dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    expect(fixture.componentInstance.closedCount).toBe(1);
  });
});

describe('RevenueGoalCardComponent (a faturar)', () => {
  let fixture: ComponentFixture<RevenueGoalCardComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  function render(toInvoice: number | null): void {
    fixture = TestBed.createComponent(RevenueGoalCardComponent);
    const overview = makeOverview();
    fixture.componentRef.setInput('revenue', overview.kpis.revenue);
    fixture.componentRef.setInput('goal', overview.goal);
    fixture.componentRef.setInput('period', 'MES');
    fixture.componentRef.setInput('referenceDate', '2026-12-10');
    fixture.componentRef.setInput('toInvoice', toInvoice);
    fixture.detectChanges();
  }

  it('mostra o valor a faturar em linha discreta quando informado', () => {
    render(197326.25);
    expect(el().querySelector('.to-invoice')?.textContent).toContain('R$ 197.326,25 a faturar');
  });

  it('omite a linha quando o período não inclui hoje', () => {
    render(null);
    expect(el().querySelector('.to-invoice')).toBeNull();
  });
});
