/**
 * Modal de detalhe de KPI (P-193): resumo com comparativos, gráfico da série (barras + período anterior) e tabela
 * equivalente acessível (Rótulo · Valor · Anterior · Δ%). Foco preso, Esc e retorno do foco vêm do `ModalShellComponent`.
 */
import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';
import { BlockState, Comparison, DashboardPeriod, SeriesData, SeriesMetric } from '../../models/dashboard.models';
import { CHART_LAYOUT, buildSeriesChart } from '../../utils/chart-geometry';
import { buildDelta, lastYearLabel, previousLabel } from '../../utils/delta';
import { METRIC_LABEL, buildDetailRows, formatMetricTick, formatMetricValue } from '../../utils/metric-format';
import { BlockErrorComponent } from '../block-error/block-error.component';
import { DeltaComponent } from '../delta/delta.component';
import { EmptyStateComponent } from '../empty-state/empty-state.component';
import { ModalShellComponent } from '../modal-shell/modal-shell.component';

@Component({
  selector: 'app-dsh-kpi-detail-modal',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ModalShellComponent, DeltaComponent, BlockErrorComponent, EmptyStateComponent],
  styleUrl: './kpi-detail-modal.component.scss',
  template: `
    <app-dsh-modal [title]="title()" size="lg" (closed)="closed.emit()">
      @if (summary(); as s) {
        <div class="summary">
          <p class="dsh-value dsh-value--lg">{{ summaryValue() }}</p>
          <div class="summary__deltas">
            <app-dsh-delta [delta]="previousDelta()" />
            <app-dsh-delta [delta]="lastYearDelta()" />
          </div>
        </div>
      }

      @if (block().error; as error) {
        <app-dsh-block-error [error]="error" [staleAt]="block().data ? block().updatedAt : null" [isRetrying]="block().isLoading" (retry)="retry.emit()" />
      }

      @if (block().data; as data) {
        @if (data.points.length === 0) {
          <app-dsh-empty-state title="Sem série para este período" text="Escolha outro período para ver o detalhe." />
        } @else {
          <svg class="chart" [attr.viewBox]="'0 0 ' + layout.width + ' ' + layout.height" role="img" aria-labelledby="dsh-detail-title dsh-detail-desc">
            <title id="dsh-detail-title">{{ metricLabel() }} ao longo do período</title>
            <desc id="dsh-detail-desc">Barras com {{ metricLabel().toLowerCase() }} por ponto da série; marcadores cinzas indicam o período anterior. A tabela abaixo traz os mesmos valores.</desc>
            @for (tick of chart().ticks; track tick.y) {
              <line class="grid" [attr.x1]="layout.left" [attr.x2]="layout.width - layout.right" [attr.y1]="tick.y" [attr.y2]="tick.y" />
              <text class="axis" [attr.x]="layout.left - 6" [attr.y]="tick.y + 4" text-anchor="end">{{ tick.label }}</text>
            }
            @for (label of chart().xLabels; track label.x) {
              <text class="axis" [attr.x]="label.x" [attr.y]="layout.height - 8" text-anchor="middle">{{ label.label }}</text>
            }
            @for (r of chart().bars; track $index) {
              <rect class="bar" [attr.x]="r.x" [attr.y]="r.y" [attr.width]="r.width" [attr.height]="r.height" rx="2" />
            }
            @for (m of chart().previousMarks; track $index) {
              <circle class="mark" [attr.cx]="m.x" [attr.cy]="m.y" r="3.5" />
            }
          </svg>

          <div class="dsh-table-wrap table-wrap">
            <table class="dsh-table">
              <caption class="dsh-sr-only">{{ metricLabel() }} por ponto da série, com o período anterior</caption>
              <thead>
                <tr><th scope="col">Período</th><th scope="col" class="is-right">Valor</th><th scope="col" class="is-right">Anterior</th><th scope="col" class="is-right">Variação</th></tr>
              </thead>
              <tbody>
                @for (row of rows(); track row.label) {
                  <tr>
                    <th scope="row" class="row-label">{{ row.label }}</th>
                    <td class="is-right">{{ row.value }}</td>
                    <td class="is-right dsh-muted">{{ row.previous }}</td>
                    <td class="is-right" [class.is-positive]="row.tone === 'positive'" [class.is-negative]="row.tone === 'negative'">{{ row.deltaText }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      } @else if (block().isLoading) {
        <div class="skeleton" aria-busy="true" aria-label="Carregando detalhe">
          <span class="skeleton-box dsh-skel is-block"></span>
          <span class="skeleton-box dsh-skel is-row"></span>
          <span class="skeleton-box dsh-skel is-row"></span>
        </div>
      }
    </app-dsh-modal>
  `,
})
export class KpiDetailModalComponent {
  readonly metric = input.required<SeriesMetric>();
  readonly title = input.required<string>();
  readonly block = input.required<BlockState<SeriesData>>();
  readonly summary = input<Comparison | null>(null);
  readonly period = input.required<DashboardPeriod>();
  readonly retry = output<void>();
  readonly closed = output<void>();

  protected readonly layout = CHART_LAYOUT;
  protected readonly metricLabel = computed(() => METRIC_LABEL[this.metric()]);
  protected readonly summaryValue = computed(() => formatMetricValue(this.metric(), this.summary()?.value));
  protected readonly previousDelta = computed(() => {
    const label = previousLabel(this.period());
    return label ? buildDelta(this.summary()?.previous ?? null, label, { period: this.period() }) : null;
  });
  protected readonly lastYearDelta = computed(() => {
    const lastYear = this.summary()?.lastYear ?? null;
    return buildDelta(lastYear, lastYearLabel(lastYear), { period: this.period() });
  });
  protected readonly chart = computed(() => {
    const data = this.block().data;
    return buildSeriesChart(data?.points ?? [], (v) => formatMetricTick(this.metric(), v));
  });
  protected readonly rows = computed(() => {
    const data = this.block().data;
    return data ? buildDetailRows(data) : [];
  });
}
