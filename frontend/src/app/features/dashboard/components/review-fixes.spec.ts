/**
 * Specs da rodada de correções (parecer UX/Reviewer/Privacidade): nomes acessíveis, estados vazios com CTA, ⓘ só onde
 * é útil, tabela de desconto enxuta com validação visível, microcopy sem códigos internos e reset do modal de meta.
 */
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { AbcBlockState, createAbcBlockState } from '../models/dashboard.models';
import { DashboardApiService } from '../services/dashboard-api.service';
import { META, envelope, makeAbc, makeOverview, makeSuggestions, makeToday } from '../testing/dashboard-fixtures';
import { buildKpiCards } from '../utils/kpi-view';
import { DASHBOARD_HELP } from '../utils/dashboard-help-copy';
import { AbcTableComponent } from './abc-table/abc-table.component';
import { GoalModalComponent } from './goal-modal/goal-modal.component';
import { KpiCardComponent } from './kpi-card/kpi-card.component';
import { SellerDiscountTableComponent } from './seller-discount-table/seller-discount-table.component';
import { TodayCompositionCardComponent } from './today-composition-card/today-composition-card.component';
import { TodayOpsGridComponent } from './today-ops-grid/today-ops-grid.component';

describe('Microcopy dos tooltips', () => {
  const allText = JSON.stringify(DASHBOARD_HELP);

  it('não expõe códigos internos de regra (P-XXX) nem pendências internas', () => {
    expect(allText).not.toMatch(/P-\d{3}/);
    expect(allText.toLowerCase()).not.toContain('controladoria');
    expect(allText.toLowerCase()).not.toContain('em validação');
  });

  it('só tem entradas usadas: rankings, NF-e, ticket e clientes dispensam ⓘ', () => {
    const keys = Object.keys(DASHBOARD_HELP);
    for (const unused of ['pace', 'invoices', 'avgTicket', 'customersServed', 'grossSales', 'netSales', 'rankingSeller', 'rankingSupplier', 'monthlyChart']) {
      expect(keys).not.toContain(unused);
    }
  });

  it('KPIs de ticket e clientes não têm ⓘ; margem, pedidos por cliente e mix têm', () => {
    const cards = buildKpiCards(makeOverview().kpis, 'MES', []);
    const byKey = Object.fromEntries(cards.map((c) => [c.key, c.helpKey]));
    expect(byKey['avgTicket']).toBeNull();
    expect(byKey['customers']).toBeNull();
    expect(byKey['margin']).not.toBeNull();
    expect(byKey['ordersPerCustomer']).not.toBeNull();
    expect(byKey['skusPerOrder']).not.toBeNull();
  });
});

describe('KpiCardComponent', () => {
  let fixture: ComponentFixture<KpiCardComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  beforeEach(() => {
    fixture = TestBed.createComponent(KpiCardComponent);
    fixture.componentRef.setInput('title', 'Ticket médio');
    fixture.componentRef.setInput('valueText', 'R$ 1.400,00');
    fixture.detectChanges();
  });

  it('sem texto de ajuda não renderiza o ⓘ', () => {
    expect(el().querySelector('app-info-help')).toBeNull();
  });

  it('o número visível fica oculto ao leitor de tela e há texto sr-only com título e valor', () => {
    expect(el().querySelector('.dsh-value')?.getAttribute('aria-hidden')).toBe('true');
    expect(el().querySelector('.kpi__values .dsh-sr-only')?.textContent).toContain('Ticket médio: R$ 1.400,00');
    expect(el().querySelector('.kpi__values[aria-label]')).toBeNull();
  });

  it('cartão clicável mostra a seta que indica detalhes', () => {
    expect(el().querySelector('.dsh-card__chevron')).not.toBeNull();
    fixture.componentRef.setInput('isClickable', false);
    fixture.detectChanges();
    expect(el().querySelector('.dsh-card__chevron')).toBeNull();
  });
});

describe('TodayOpsGridComponent', () => {
  it('só "Pedidos em aberto" tem ⓘ e seta de detalhes', () => {
    const fixture = TestBed.createComponent(TodayOpsGridComponent);
    const today = makeToday();
    fixture.componentRef.setInput('invoices', today.invoices);
    fixture.componentRef.setInput('openOrders', today.openOrders);
    fixture.componentRef.setInput('avgTicket', today.avgTicket);
    fixture.componentRef.setInput('customersServed', today.customersServed);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const helps = Array.from(el.querySelectorAll('app-info-help'));
    expect(helps.length).toBe(1);
    expect(el.querySelectorAll('.dsh-card__chevron').length).toBe(1);
  });
});

describe('TodayCompositionCardComponent', () => {
  it('recolhe promoção, ICMS-ST e custo ICM em "Ver promoção e impostos" e dispensa ⓘ em bruta e líquida', () => {
    const fixture = TestBed.createComponent(TodayCompositionCardComponent);
    fixture.componentRef.setInput('composition', makeToday().composition);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const details = el.querySelector('details') as HTMLDetailsElement;
    expect(details.open).toBeFalse();
    expect(details.querySelector('summary')?.textContent).toContain('Ver promoção e impostos');
    expect(details.textContent).toContain('ICMS-ST');
    const labels = Array.from(el.querySelectorAll('app-info-help button')).map((b) => b.getAttribute('aria-label'));
    expect(labels).not.toContain('Ajuda sobre Venda bruta');
    expect(labels).not.toContain('Ajuda sobre Venda líquida');
    expect(labels).toContain('Ajuda sobre CMV');
  });
});

describe('SellerDiscountTableComponent', () => {
  let fixture: ComponentFixture<SellerDiscountTableComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;
  const input = (): HTMLInputElement => el().querySelector('#dsh-discount-limit') as HTMLInputElement;

  beforeEach(() => {
    fixture = TestBed.createComponent(SellerDiscountTableComponent);
    fixture.componentRef.setInput('rows', makeToday().discountBySeller);
    fixture.componentRef.setInput('limitPct', 30);
    fixture.detectChanges();
  });

  it('tem 4 colunas: Vendedor, Receita, Desconto e Em promoção (%)', () => {
    const headers = Array.from(el().querySelectorAll('thead th')).map((th) => th.textContent?.trim());
    expect(headers.length).toBe(4);
    expect(headers[0]).toBe('Vendedor');
    expect(headers[1]).toBe('Receita');
    expect(headers[2]).toContain('Desconto');
    expect(headers[3]).toBe('Em promoção');
    const firstRow = el().querySelector('tbody tr') as HTMLElement;
    expect(firstRow.textContent).toContain('R$ 9.000,00');
    expect(firstRow.textContent).toContain('5%'); // promoção em % (VENDEDOR 2, o de maior desconto)
  });

  it('limite fora de 0–100 mostra erro junto ao campo e não grava; valor válido limpa o erro e grava', () => {
    const spy = jasmine.createSpy('limitChange');
    fixture.componentInstance.limitChange.subscribe(spy);

    input().value = '150';
    input().dispatchEvent(new Event('input'));
    input().dispatchEvent(new Event('change'));
    fixture.detectChanges();
    expect(input().getAttribute('aria-invalid')).toBe('true');
    expect(el().querySelector('.dsh-field-error')?.textContent).toContain('entre 0 e 100');
    expect(spy).not.toHaveBeenCalled();

    input().value = '25';
    input().dispatchEvent(new Event('input'));
    input().dispatchEvent(new Event('change'));
    fixture.detectChanges();
    expect(input().getAttribute('aria-invalid')).toBeNull();
    expect(el().querySelector('.dsh-field-error')).toBeNull();
    expect(spy).toHaveBeenCalledOnceWith(25);
  });
});

describe('AbcTableComponent (correções)', () => {
  let fixture: ComponentFixture<AbcTableComponent>;
  const el = (): HTMLElement => fixture.nativeElement as HTMLElement;

  function render(state: AbcBlockState): void {
    fixture.componentRef.setInput('title', 'Clientes');
    fixture.componentRef.setInput('titleId', 'abc-customers');
    fixture.componentRef.setInput('help', DASHBOARD_HELP.abc);
    fixture.componentRef.setInput('state', state);
    fixture.detectChanges();
  }

  beforeEach(() => {
    fixture = TestBed.createComponent(AbcTableComponent);
  });

  it('chips de classe têm nome acessível ("Classe A: 211 itens")', () => {
    render({ ...createAbcBlockState(), data: makeAbc(), totalItems: 120 });
    const chip = el().querySelector('.tools__chips button') as HTMLElement;
    const text = chip.textContent ?? '';
    expect(text).toContain('Classe A:');
    expect(text).toContain('211');
    expect(text).toContain('itens');
    expect(chip.querySelector('.badge')?.getAttribute('aria-hidden')).toBe('true');
  });

  it('enquanto carrega mostra "—" nos chips em vez de zeros', () => {
    render({ ...createAbcBlockState(), isLoading: true });
    const texts = Array.from(el().querySelectorAll('.tools__chips button')).map((b) => b.textContent);
    expect(texts.every((t) => t?.includes('—'))).toBeTrue();
    expect(texts.some((t) => t?.includes('0'))).toBeFalse();
  });

  it('região rolável tem role=region e coluna "Classe" por extenso', () => {
    render({ ...createAbcBlockState(), data: makeAbc(), totalItems: 120 });
    expect(el().querySelector('.scroll')?.getAttribute('role')).toBe('region');
    expect(Array.from(el().querySelectorAll('thead th')).map((th) => th.textContent?.trim())).toContain('Classe');
  });

  it('sem resultado com filtro ativo oferece "Limpar filtros", que zera busca e classe de uma vez', () => {
    const spy = jasmine.createSpy('queryChange');
    fixture.componentInstance.queryChange.subscribe(spy);
    render({
      ...createAbcBlockState(),
      data: { items: [], counts: { A: 0, B: 0, C: 0 }, total: 0 },
      query: { q: 'xyz', cls: 'B' },
    });
    const cta = Array.from(el().querySelectorAll('button')).find((b) => b.textContent?.includes('Limpar filtros'));
    expect(cta).toBeDefined();
    cta?.click();
    expect(spy).toHaveBeenCalledOnceWith({ q: '', cls: null });
  });

  it('sem filtro ativo o estado vazio não mostra a ação', () => {
    render({ ...createAbcBlockState(), data: { items: [], counts: { A: 0, B: 0, C: 0 }, total: 0 } });
    expect(Array.from(el().querySelectorAll('button')).some((b) => b.textContent?.includes('Limpar filtros'))).toBeFalse();
  });
});

describe('GoalModalComponent (reset ao trocar de mês)', () => {
  it('se a leitura da meta do novo mês falhar, o PUT não reaproveita a versão do mês anterior', () => {
    const api = jasmine.createSpyObj<DashboardApiService>('DashboardApiService', ['getGoalSuggestions', 'getGoals', 'saveGoal']);
    api.getGoalSuggestions.and.returnValue(of(envelope(makeSuggestions())));
    api.getGoals.and.returnValues(
      of({ data: { items: [] }, meta: { ...META, version: '17' } }),
      throwError(() => ({ status: 503 })),
    );
    api.saveGoal.and.returnValue(of({ data: { month: '2027-01', value: 4_000_000, updatedAt: 'x' }, meta: { version: '18' } }));
    TestBed.configureTestingModule({ providers: [{ provide: DashboardApiService, useValue: api }] });
    const fixture = TestBed.createComponent(GoalModalComponent);
    fixture.componentRef.setInput('month', '2026-12');
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;

    (el.querySelector('button[aria-label="Próximo mês"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    const input = el.querySelector('#dsh-goal-input') as HTMLInputElement;
    input.value = '4.000.000,00';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    Array.from(el.querySelectorAll<HTMLButtonElement>('button')).find((b) => b.textContent?.includes('Salvar meta'))?.click();

    expect(api.saveGoal).toHaveBeenCalledWith('2027-01', { value: 4_000_000 });
  });

  it('valor inválido mostra o erro junto ao campo e o foco inicial vai para o campo de valor', () => {
    const api = jasmine.createSpyObj<DashboardApiService>('DashboardApiService', ['getGoalSuggestions', 'getGoals', 'saveGoal']);
    api.getGoalSuggestions.and.returnValue(of(envelope(makeSuggestions())));
    api.getGoals.and.returnValue(of({ data: { items: [] }, meta: { ...META, version: '1' } }));
    TestBed.configureTestingModule({ providers: [{ provide: DashboardApiService, useValue: api }] });
    const fixture = TestBed.createComponent(GoalModalComponent);
    fixture.componentRef.setInput('month', '2026-12');
    document.body.appendChild(fixture.nativeElement);
    fixture.detectChanges();
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const input = el.querySelector('#dsh-goal-input') as HTMLInputElement;
    expect(document.activeElement).toBe(input);

    input.value = '0';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    expect(input.getAttribute('aria-invalid')).toBe('true');
    expect(el.querySelector('.dsh-field-error')?.textContent).toContain('maior que zero');
    fixture.nativeElement.remove();
  });
});
