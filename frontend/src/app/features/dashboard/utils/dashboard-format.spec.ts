/**
 * Specs dos formatadores pt-BR, datas e frases do dashboard (moeda cheia/compacta, %, p.p., rótulos e comparação).
 */
import { buildComparisonPhrase } from './comparison-phrase';
import { addDays, formatLongDate, formatRangeShort, greetingForHour, isValidDashboardDate, shiftMonth, weekdaysInMonth } from './dashboard-dates';
import {
  formatCompactMoney,
  formatMoney,
  formatPercent,
  formatPercentPoints,
  formatSignedCompactMoney,
} from './dashboard-format';
import { buildDelta, lastYearLabel, previousLabel } from './delta';
import { makeComparison } from '../testing/dashboard-fixtures';

describe('dashboard-format (pt-BR)', () => {
  it('formata moeda cheia', () => {
    expect(formatMoney(1234.56)).toBe('R$ 1.234,56');
    expect(formatMoney(null)).toBe('—');
  });

  it('formata moeda compacta em mil e mi', () => {
    expect(formatCompactMoney(125_700)).toBe('R$ 125,7 mil');
    expect(formatCompactMoney(4_080_000)).toBe('R$ 4,08 mi');
    expect(formatCompactMoney(237_000)).toBe('R$ 237 mil');
    expect(formatCompactMoney(950)).toBe('R$ 950');
    expect(formatCompactMoney(999_999)).toBe('R$ 1 mi');
  });

  it('formata moeda compacta com sinal', () => {
    expect(formatSignedCompactMoney(134_567.89)).toBe('+R$ 134,6 mil');
    expect(formatSignedCompactMoney(-12_000)).toBe('\u2212R$ 12 mil');
  });

  it('formata percentuais e pontos percentuais', () => {
    expect(formatPercent(0.3787, 2)).toBe('37,87%');
    expect(formatPercent(0.1223)).toBe('12,2%');
    expect(formatPercentPoints(0.008)).toBe('0,8 p.p.');
  });
});

describe('dashboard-dates', () => {
  it('valida a data de referência (>= 2025-01-07 e <= hoje)', () => {
    expect(isValidDashboardDate('2025-01-06', '2026-12-10')).toBeFalse();
    expect(isValidDashboardDate('2025-01-07', '2026-12-10')).toBeTrue();
    expect(isValidDashboardDate('2026-12-11', '2026-12-10')).toBeFalse();
    expect(isValidDashboardDate('2026-02-30', '2026-12-10')).toBeFalse();
  });

  it('gera data por extenso, intervalos curtos e saudação', () => {
    expect(formatLongDate('2026-12-09')).toBe('quarta, 9 de dezembro');
    expect(formatRangeShort('2026-11-01', '2026-11-09', false)).toBe('01–09 nov');
    expect(formatRangeShort('2025-12-01', '2025-12-09', true)).toBe('01–09 dez 2025');
    expect(formatRangeShort('2026-11-28', '2026-12-03', false)).toBe('28 nov–03 dez');
    expect(formatRangeShort('2026-12-09', '2026-12-09', false)).toBe('09 dez');
    expect(greetingForHour(9)).toBe('Bom dia');
    expect(greetingForHour(15)).toBe('Boa tarde');
    expect(greetingForHour(20)).toBe('Boa noite');
  });

  it('soma dias, meses e conta dias úteis', () => {
    expect(addDays('2026-12-09', -7)).toBe('2026-12-02');
    expect(addDays('2026-01-03', -7)).toBe('2025-12-27');
    expect(shiftMonth('2026-12', 1)).toBe('2027-01');
    expect(shiftMonth('2026-01', -1)).toBe('2025-12');
    expect(weekdaysInMonth('2026-12')).toBe(23);
  });
});

describe('delta e frase de comparação', () => {
  it('rotula por período', () => {
    expect(previousLabel('MES')).toBe('vs mês ant.');
    expect(previousLabel('SEMANA')).toBe('vs sem. ant.');
    expect(previousLabel('ANO')).toBeNull();
    expect(lastYearLabel(makeComparison(1).lastYear)).toBe('vs 2025');
  });

  it('constrói delta positivo com valor absoluto, negativo e estável', () => {
    const c = makeComparison(1000);
    const up = buildDelta(c.previous, 'vs mês ant.', { absFormatter: formatSignedCompactMoney });
    expect(up?.arrow).toBe('▲');
    expect(up?.tone).toBe('positive');
    expect(up?.text).toBe('11,1%');
    expect(up?.absText).toBe('+R$ 100');

    const down = buildDelta({ ...c.previous!, deltaPct: -0.041, deltaAbs: -41 }, 'vs 2025');
    expect(down?.arrow).toBe('▼');
    expect(down?.tone).toBe('negative');

    const flat = buildDelta({ ...c.previous!, deltaPct: 0, deltaAbs: 0 }, 'vs mês ant.');
    expect(flat?.arrow).toBe('▬');
    expect(flat?.tone).toBe('neutral');
  });

  it('usa pontos percentuais para margem e trata base zero', () => {
    const delta = buildDelta({ value: 0.362, deltaAbs: 0.008, deltaPct: 0.022, start: '2026-11-01', end: '2026-11-09' }, 'vs mês ant.', { kind: 'pp' });
    expect(delta?.text).toBe('0,8 p.p.');
    expect(buildDelta({ value: 0, deltaAbs: 10, deltaPct: null, start: '', end: '' }, 'vs mês ant.')?.text).toBe('sem base');
    expect(buildDelta(null, 'x')).toBeNull();
  });

  it('não colore o delta de DIA quando a data comparada é fim de semana (P-176)', () => {
    const view = buildDelta({ value: 10, deltaAbs: 5, deltaPct: 0.5, start: '2026-11-07', end: '2026-11-07' }, 'vs mês ant.', { period: 'DIA' });
    expect(view?.tone).toBe('neutral');
    expect(view?.note).toBe('dia sem expediente');
  });

  it('gera a frase "comparando com ..." do período', () => {
    expect(buildComparisonPhrase('MES', makeComparison(10))).toBe('comparando com 01–09 nov e 01–09 dez 2025');
    const year = { ...makeComparison(10), previous: null };
    expect(buildComparisonPhrase('ANO', year)).toBe('comparando com 01–09 dez 2025');
    expect(buildComparisonPhrase('MES', null)).toBeNull();
  });
});
