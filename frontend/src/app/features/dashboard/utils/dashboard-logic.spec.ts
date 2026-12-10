/**
 * Specs da lógica pura do dashboard: URL, erros, previsão do dia, meta, sugestões ±1 p.p., gráficos, mapa e rankings.
 */
import { GoalSuggestion } from '../models/dashboard.models';
import { makeAbc, makeCities, makeComparison, makeForecast, makeOverview, makeRanking, makeSuggestions } from '../testing/dashboard-fixtures';
import { buildEvolutionChart, buildMonthlyChart, buildSeriesChart, niceCeil, sparklinePoints } from './chart-geometry';
import { toDashboardError } from './dashboard-error';
import { parseFilterParams, toFilterQueryParams } from './dashboard-url';
import { buildDiscountTable } from './discount-view';
import { FORECAST_STATUS_VIEW, buildForecastBar, resolveWorkdayState } from './forecast-view';
import {
  adjustSuggestion,
  buildGoalFeedback,
  buildReferenceRows,
  formatCurrencyInput,
  isValidGoalValue,
  parseCurrencyInput,
  suggestionLabel,
} from './goal-editor';
import { buildGoalView, countMonthsWithoutGoal } from './goal-view';
import { buildKpiCards } from './kpi-view';
import { bubbleRadius, filterCities } from './map-geometry';
import { buildDetailRows, buildDetailTitle, formatMetricValue } from './metric-format';
import { buildRankingRows, filterRanking } from './ranking-view';
import { normalizeSearchTerm } from './text-search';

describe('filtro na URL', () => {
  it('usa MES e hoje quando os parâmetros são inválidos', () => {
    expect(parseFilterParams({ p: 'XYZ', d: 'lixo' }, '2026-12-10')).toEqual({ period: 'MES', date: '2026-12-10' });
  });

  it('aceita período e data válidos e serializa de volta', () => {
    const state = parseFilterParams({ p: 'SEMANA', d: '2026-12-09' }, '2026-12-10');
    expect(state).toEqual({ period: 'SEMANA', date: '2026-12-09' });
    expect(toFilterQueryParams(state)).toEqual({ p: 'SEMANA', d: '2026-12-09' });
  });

  it('rejeita data futura e anterior ao histórico', () => {
    expect(parseFilterParams({ p: 'DIA', d: '2026-12-11' }, '2026-12-10').date).toBe('2026-12-10');
    expect(parseFilterParams({ p: 'DIA', d: '2025-01-01' }, '2026-12-10').date).toBe('2026-12-10');
  });
});

describe('toDashboardError', () => {
  it('lê o corpo plano do contrato (código DSH)', () => {
    const err = toDashboardError({ status: 503, error: { error: 'x', code: 'DSH-004', fields: ['a'] } });
    expect(err.code).toBe('DSH-004');
    expect(err.status).toBe(503);
    expect(err.fields).toEqual(['a']);
    expect(err.message).not.toContain('x');
  });

  it('lê o envelope aninhado e cai em mensagem genérica sem código', () => {
    expect(toDashboardError({ status: 409, error: { error: { code: 'DSH-003' } } }).code).toBe('DSH-003');
    expect(toDashboardError({ status: 500, error: 'Traceback...' }).code).toBeNull();
    expect(toDashboardError({ status: 0 }).message).toContain('Sem conexão');
  });
});

describe('previsão do dia', () => {
  it('escala a barra pela maior grandeza e posiciona o marcador da meta', () => {
    const below = buildForecastBar(makeForecast({ invoiced: 50, toInvoice: 30, total: 80, dayGoal: 100 }));
    expect(below.invoicedPct).toBeCloseTo(50);
    expect(below.toInvoicePct).toBeCloseTo(30);
    expect(below.goalMarkerPct).toBeCloseTo(100);

    const above = buildForecastBar(makeForecast({ invoiced: 150, toInvoice: 50, total: 200, dayGoal: 100 }));
    expect(above.goalMarkerPct).toBeCloseTo(50);
    expect(above.invoicedPct + above.toInvoicePct).toBeCloseTo(100);
  });

  it('sem meta não há marcador; sem valores a barra fica vazia', () => {
    expect(buildForecastBar(makeForecast({ dayGoal: null })).goalMarkerPct).toBeNull();
    expect(buildForecastBar(makeForecast({ invoiced: 0, toInvoice: 0, total: 0, dayGoal: null }))).toEqual({
      invoicedPct: 0,
      toInvoicePct: 0,
      goalMarkerPct: null,
    });
  });

  it('mapeia os 4 status para selo e classe', () => {
    expect(FORECAST_STATUS_VIEW.ON_TRACK.label).toBe('No caminho da meta');
    expect(FORECAST_STATUS_VIEW.ATTENTION.tagClass).toBe('tag-warning');
    expect(FORECAST_STATUS_VIEW.BELOW.tagClass).toBe('tag-critical');
    expect(FORECAST_STATUS_VIEW.NO_GOAL.label).toBe('Sem meta');
  });

  it('identifica expediente não iniciado e sem expediente', () => {
    expect(resolveWorkdayState(makeForecast())).toBe('RUNNING');
    expect(resolveWorkdayState(makeForecast({ pacePerHour: null, hoursLeft: 10 }))).toBe('NOT_STARTED');
    expect(resolveWorkdayState(makeForecast({ pacePerHour: null, hoursLeft: 0 }))).toBe('NO_WORKDAY');
  });
});

describe('meta e sugestões', () => {
  const ly: GoalSuggestion = { id: 'LY_PLUS', label: 'Ano anterior +10%', pct: 0.1, value: 4_100_000 };

  it('ajusta o percentual em ±1 p.p. recalculando o valor localmente', () => {
    const up = adjustSuggestion(ly, 1);
    expect(up.pct).toBeCloseTo(0.11);
    expect(up.value).toBeCloseTo(4_137_272.73, 0);
    const down = adjustSuggestion(up, -1);
    expect(down.value).toBeCloseTo(4_100_000, 0);
    expect(suggestionLabel(up)).toBe('Ano anterior +11%');
  });

  it('não ajusta sugestão de valor fixo (ERP) nem passa de 0%', () => {
    const erp: GoalSuggestion = { id: 'ERP', label: 'Meta ERP', pct: null, value: 3_000_000 };
    expect(adjustSuggestion(erp, 1)).toBe(erp);
    expect(adjustSuggestion({ ...ly, pct: 0, value: 4_000_000 }, -1).pct).toBe(0);
  });

  it('interpreta e formata o campo de moeda', () => {
    expect(parseCurrencyInput('4.080.000,00')).toBe(4_080_000);
    expect(parseCurrencyInput('R$ 4080000')).toBe(4_080_000);
    expect(parseCurrencyInput('4,08')).toBeCloseTo(4.08);
    expect(parseCurrencyInput('abc')).toBeNull();
    expect(formatCurrencyInput(4_080_000)).toBe('4.080.000,00');
  });

  it('valida limites da meta (> 0 e <= R$ 100 mi)', () => {
    expect(isValidGoalValue(0)).toBeFalse();
    expect(isValidGoalValue(null)).toBeFalse();
    expect(isValidGoalValue(100_000_001)).toBeFalse();
    expect(isValidGoalValue(4_000_000)).toBeTrue();
  });

  it('calcula meta por dia útil e variação vs ano anterior', () => {
    const feedback = buildGoalFeedback(4_081_000, '2026-12', makeSuggestions());
    expect(feedback.workdays).toBe(21);
    expect(feedback.isEstimate).toBeFalse();
    expect(feedback.perWorkday).toBeCloseTo(194_333.3, 0);
    expect(feedback.vsLastYearPct).toBeCloseTo(0.1, 1);
    const estimate = buildGoalFeedback(1000, '2026-12', null);
    expect(estimate.isEstimate).toBeTrue();
    expect(estimate.workdays).toBe(23);
  });

  it('limita as referências a 5 linhas e mantém a meta ERP', () => {
    const rows = buildReferenceRows(makeSuggestions());
    expect(rows.length).toBe(5);
    expect(rows[rows.length - 1].label).toBe('Meta dos vendedores (ERP)');
    expect(rows[0].label).toBe('Dez/2025');
  });

  it('monta a visão do card de meta por período e origem', () => {
    const goal = makeOverview().goal;
    const month = buildGoalView(goal, 'MES', '2026-12-09', 0);
    expect(month.label).toBe('Meta de dezembro');
    expect(month.remaining).toBeCloseTo(4_800_000 - 1_234_567.89, 1);
    expect(buildGoalView(goal, 'SEMANA', '2026-12-09', 0).label).toBe('Meta da semana');
    expect(buildGoalView({ ...goal, source: 'ERP_SELLERS' }, 'MES', '2026-12-09', 0).sourceLabel).toBe('meta ERP');
    const none = buildGoalView({ ...goal, source: 'NONE', value: null }, 'MES', '2026-12-09', 0);
    expect(none.hasGoal).toBeFalse();
    expect(none.ctaLabel).toBe('Definir meta de dezembro');
    expect(buildGoalView(goal, 'ANO', '2026-12-09', 3).missingMonths).toBe(3);
    expect(countMonthsWithoutGoal([{ month: '2026-01', revenue: 1, lastYear: 1, goal: null, marginPct: null }])).toBe(1);
  });
});

describe('KPIs do período', () => {
  it('monta 5 cartões com margem em R$ + % e deltas em p.p.', () => {
    const cards = buildKpiCards(makeOverview().kpis, 'MES', makeOverview().monthly);
    expect(cards.map((c) => c.key)).toEqual(['margin', 'avgTicket', 'customers', 'ordersPerCustomer', 'skusPerOrder']);
    expect(cards[0].secondaryText).toBe('37,0%');
    expect(cards[0].deltas[0]?.text).toBe('0,8 p.p.');
    expect(cards[0].deltas[1]?.tone).toBe('negative');
    expect(cards[0].sparkline?.length).toBe(12);
    expect(cards[4].valueText).toBe('8,4 SKUs');
  });

  it('em ANO não mostra comparativo com o período anterior', () => {
    const cards = buildKpiCards(makeOverview().kpis, 'ANO', []);
    expect(cards[1].deltas[0]).toBeNull();
    expect(cards[1].deltas[1]).not.toBeNull();
  });
});

describe('gráficos SVG', () => {
  it('arredonda o eixo para valores redondos', () => {
    expect(niceCeil(4_080_000)).toBe(5_000_000);
    expect(niceCeil(1_900)).toBe(2_000);
    expect(niceCeil(0)).toBe(1);
  });

  it('gera 12 colunas com ano anterior, meta e destaque do mês corrente', () => {
    const chart = buildMonthlyChart(makeOverview().monthly, '2026-12');
    expect(chart.bars.length).toBe(12);
    expect(chart.bars[11].isCurrent).toBeTrue();
    expect(chart.bars[0].ghost).not.toBeNull();
    expect(chart.bars[0].goalTick).not.toBeNull();
  });

  it('meses futuros (revenue nulo) não têm barra e são marcados', () => {
    const points = makeOverview().monthly.map((m, i) => (i > 9 ? { ...m, revenue: null } : m));
    const chart = buildMonthlyChart(points, '2026-10');
    expect(chart.bars[10].isFuture).toBeTrue();
    expect(chart.bars[10].bar).toBeNull();
  });

  it('evolução acumula valores e para a linha onde não há dado; em DIA vira barras', () => {
    const series = makeOverview().series;
    const lines = buildEvolutionChart(series, 'MES');
    expect(lines.mode).toBe('lines');
    expect(lines.current.split('L').length).toBe(2);
    expect(lines.goal.split('L').length).toBe(3);
    const hours = buildEvolutionChart([{ label: '09', revenue: 10, previous: 5, lastYear: null, goalCumulative: null }], 'DIA');
    expect(hours.mode).toBe('bars');
    expect(hours.bars.length).toBe(1);
    expect(buildEvolutionChart([{ label: '09', revenue: 0, previous: 0, lastYear: null, goalCumulative: null }], 'MES').isEmpty).toBeTrue();
  });

  it('série do modal e sparkline', () => {
    const chart = buildSeriesChart([{ label: '2026-12-01', value: 10, previous: 5 }, { label: '2026-12-02', value: 20, previous: null }], (v) => String(v));
    expect(chart.groups.length).toBe(2);
    expect(chart.groups[0].current).not.toBeNull();
    expect(chart.groups[0].previous).not.toBeNull();
    expect(chart.groups[1].previous).toBeNull();
    expect(chart.groups[0].previous!.x).toBeLessThan(chart.groups[0].current!.x);
    expect(chart.xLabels.length).toBe(2);
    expect(sparklinePoints([1, 2], 120, 32, 3).split(' ').length).toBe(2);
    expect(sparklinePoints([1], 120, 32, 3)).toBe('');
  });

  it('formata tabela e título do detalhe', () => {
    const rows = buildDetailRows({
      metric: 'revenue',
      granularity: 'DAY',
      points: [{ label: '2026-12-08', value: 110, previous: 100, lastYear: null }, { label: '2026-12-09', value: 90, previous: 0, lastYear: null }],
    });
    expect(rows[0].label).toBe('08/12');
    expect(rows[0].deltaText).toBe('▲ 10,0%');
    expect(rows[0].tone).toBe('positive');
    expect(rows[1].deltaText).toBe('—');
    expect(formatMetricValue('customers', 465)).toBe('465');
    expect(buildDetailTitle('revenue', 'SEMANA', { period: 'SEMANA', date: '2026-12-09', start: '2026-12-07', end: '2026-12-09' })).toBe('Faturamento · Semana 07–09/12');
  });
});

describe('mapa, rankings, desconto e busca', () => {
  it('raio da bolha cresce com a raiz do faturamento, limitado', () => {
    expect(bubbleRadius(100, 100)).toBeGreaterThan(bubbleRadius(25, 100));
    expect(bubbleRadius(25, 100)).toBeCloseTo((bubbleRadius(100, 100) + bubbleRadius(0, 100)) / 2, 5);
    expect(bubbleRadius(0, 0)).toBe(bubbleRadius(0, 100));
  });

  it('filtra cidades por UF e busca sem acento', () => {
    const items = makeCities().items;
    expect(filterCities(items, 'SE', '').map((c) => c.city)).toEqual(['ARACAJU']);
    expect(filterCities(items, null, 'salv').map((c) => c.city)).toEqual(['SALVADOR']);
    expect(filterCities(items, null, '').length).toBe(3);
  });

  it('barra do ranking é proporcional ao líder e a busca ignora acento', () => {
    const rows = buildRankingRows(makeRanking(3).items);
    expect(rows[0].barPct).toBe(100);
    expect(rows[1].barPct).toBeLessThan(100);
    expect(filterRanking(rows, 'vendedor 2').length).toBe(1);
  });

  it('desconto por vendedor: ordena, marca acima do limite e posiciona o marcador', () => {
    const view = buildDiscountTable(
      [
        { seller: 'A', revenue: 1, discount: 10, discountPct: 0.1, promoSales: 0, promoPct: 0 },
        { seller: 'B', revenue: 1, discount: 50, discountPct: 0.35, promoSales: 0, promoPct: 0 },
      ],
      30,
    );
    expect(view.rows[0].seller).toBe('B');
    expect(view.rows[0].isOverLimit).toBeTrue();
    expect(view.rows[1].isOverLimit).toBeFalse();
    expect(view.limitMarkerPct).toBeGreaterThan(0);
    expect(view.limitMarkerPct).toBeLessThanOrEqual(100);
  });

  it('termo de busca ABC: mínimo 2 e máximo 60 caracteres', () => {
    expect(normalizeSearchTerm(' a ')).toBe('');
    expect(normalizeSearchTerm(' ab ')).toBe('ab');
    expect(normalizeSearchTerm('x'.repeat(80)).length).toBe(60);
    expect(makeAbc().items.length).toBe(50);
    expect(makeComparison(1).value).toBe(1);
  });
});
