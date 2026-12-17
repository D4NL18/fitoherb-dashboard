/**
 * Evolução no período (Design Plan §3.8): linha acumulada × meta acumulada (tracejada) × período anterior (cinza);
 * em `DIA` vira barras por hora. Eixo X: dias (Semana/Mês), horas (Dia) ou meses (Ano).
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { DashboardPeriod, OverviewSeriesPoint } from '../../models/dashboard.models';
import { CHART_LAYOUT, buildEvolutionChart } from '../../utils/chart-geometry';
import { spokenMoney } from '../../utils/dashboard-format';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';
import { EmptyStateComponent } from '../empty-state/empty-state.component';

@Component({
  selector: 'app-dsh-period-evolution-chart',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [InfoHelpComponent, EmptyStateComponent],
  styleUrl: './period-evolution-chart.component.scss',
  template: `
    <article class="dsh-card" aria-labelledby="dsh-evolution-title">
      <header class="dsh-card__head">
        <h3 id="dsh-evolution-title" class="dsh-card__title">
          Evolução no período
          <app-info-help topicLabel="Evolução no período" [content]="help.evolution" size="xs" preferredAlign="start" />
        </h3>
        <ul class="legend">
          <li><span class="swatch is-current" aria-hidden="true"></span>{{ chart().mode === 'bars' ? 'Hoje por hora' : 'Acumulado' }}</li>
          @if (chart().mode === 'lines') {
            <li><span class="swatch is-goal" aria-hidden="true"></span>Meta acumulada</li>
          }
          <li><span class="swatch is-previous" aria-hidden="true"></span>Período anterior</li>
        </ul>
      </header>

      @if (chart().isEmpty) {
        <app-dsh-empty-state title="Sem vendas para desenhar a evolução" text="Escolha outro período ou outra data de referência." />
      } @else {
        <div class="chart-scroll">
          <svg class="chart" [attr.viewBox]="'0 0 ' + layout.width + ' ' + layout.height" role="img" aria-labelledby="dsh-evo-title dsh-evo-desc">
          <title id="dsh-evo-title">Evolução do faturamento no período</title>
          <desc id="dsh-evo-desc">{{ description() }}</desc>
          @for (tick of chart().ticks; track tick.y) {
            <line class="grid" [attr.x1]="layout.left" [attr.x2]="layout.width - layout.right" [attr.y1]="tick.y" [attr.y2]="tick.y" />
            <text class="axis" [attr.x]="layout.left - 6" [attr.y]="tick.y + 4" text-anchor="end">{{ tick.label }}</text>
          }
          @for (label of chart().xLabels; track label.x) {
            <text class="axis" [attr.x]="label.x" [attr.y]="layout.height - 8" text-anchor="middle">{{ label.label }}</text>
          }
          @if (chart().mode === 'lines') {
            <path class="line is-previous" [attr.d]="chart().previous" />
            <path class="line is-goal" [attr.d]="chart().goal" />
            <path class="line is-current" [attr.d]="chart().current" />
          } @else {
            @for (r of chart().previousBars; track $index) {
              <rect class="bar is-previous" [attr.x]="r.x" [attr.y]="r.y" [attr.width]="r.width" [attr.height]="r.height" />
            }
            @for (r of chart().bars; track $index) {
              <rect class="bar is-current" [attr.x]="r.x" [attr.y]="r.y" [attr.width]="r.width" [attr.height]="r.height" rx="2" />
            }
          }
          </svg>
        </div>
      }
    </article>
  `,
})
export class PeriodEvolutionChartComponent {
  readonly series = input.required<OverviewSeriesPoint[]>();
  readonly period = input.required<DashboardPeriod>();

  protected readonly help = DASHBOARD_HELP;
  protected readonly layout = CHART_LAYOUT;
  protected readonly chart = computed(() => buildEvolutionChart(this.series(), this.period()));
  protected readonly description = computed(() => {
    const points = this.series();
    const sum = (pick: (p: OverviewSeriesPoint) => number | null): number => points.reduce((acc, p) => acc + (pick(p) ?? 0), 0);
    const total = spokenMoney(sum((p) => p.revenue));
    const previous = spokenMoney(sum((p) => p.previous));
    if (this.chart().mode === 'bars') {
      return `Barras com o faturamento por hora do dia, sobre o dia de comparação em cinza. Total do dia: ${total}; dia de comparação: ${previous}.`;
    }
    const goal = [...points].reverse().find((p) => p.goalCumulative !== null)?.goalCumulative ?? null;
    const goalText = goal === null ? 'sem meta acumulada' : `meta acumulada ${spokenMoney(goal)}`;
    return `Linha do faturamento acumulado: ${total}; ${goalText}; período anterior ${previous}.`;
  });
}
