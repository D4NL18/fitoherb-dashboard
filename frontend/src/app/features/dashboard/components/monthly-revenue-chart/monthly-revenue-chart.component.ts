/**
 * Faturamento mensal do ano de referência (Design Plan §3.8): 12 barras SVG, barra "fantasma" do ano anterior,
 * traço da meta e mês corrente em destaque. Clique/Enter numa barra muda o filtro para aquele mês.
 */
import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { MonthlyRevenuePoint } from '../../models/dashboard.models';
import { CHART_LAYOUT, MonthlyBarView, buildMonthlyChart, describeMonthlyBar } from '../../utils/chart-geometry';

@Component({
  selector: 'app-dsh-monthly-revenue-chart',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './monthly-revenue-chart.component.scss',
  template: `
    <article class="dsh-card" aria-labelledby="dsh-monthly-title">
      <header class="dsh-card__head">
        <h3 id="dsh-monthly-title" class="dsh-card__title">
          Faturamento mensal {{ year() }}
        </h3>
        <ul class="legend">
          <li><span class="swatch is-bar" aria-hidden="true"></span>{{ year() }}</li>
          <li><span class="swatch is-ghost" aria-hidden="true"></span>{{ year() - 1 }}</li>
          <li><span class="swatch is-goal" aria-hidden="true"></span>Meta</li>
        </ul>
      </header>

      <div class="chart-scroll">
        <svg class="chart" [attr.viewBox]="'0 0 ' + layout.width + ' ' + layout.height" role="group" aria-labelledby="dsh-monthly-svg-title dsh-monthly-svg-desc">
        <title id="dsh-monthly-svg-title">Faturamento mensal de {{ year() }}</title>
        <desc id="dsh-monthly-svg-desc">Doze barras, uma por mês, comparando o faturamento ao ano anterior e à meta. Selecione uma barra para filtrar o painel pelo mês.</desc>
        @for (tick of chart().ticks; track tick.y) {
          <line class="grid" [attr.x1]="layout.left" [attr.x2]="layout.width - layout.right" [attr.y1]="tick.y" [attr.y2]="tick.y" />
          <text class="axis" [attr.x]="layout.left - 6" [attr.y]="tick.y + 4" text-anchor="end">{{ tick.label }}</text>
        }
        @for (bar of chart().bars; track bar.month) {
          <g
            class="col"
            [class.is-future]="bar.isFuture"
            [attr.role]="bar.isFuture ? null : 'button'"
            [attr.tabindex]="bar.isFuture ? null : 0"
            [attr.aria-label]="describe(bar)"
            (click)="select(bar)"
            (keydown.enter)="select(bar)"
            (keydown.space)="select(bar); $event.preventDefault()"
            (mouseenter)="hovered.set(bar.month)"
            (mouseleave)="hovered.set(null)"
            (focus)="hovered.set(bar.month)"
            (blur)="hovered.set(null)"
          >
            <rect class="hit" [attr.x]="bar.hit.x" [attr.y]="bar.hit.y" [attr.width]="bar.hit.width" [attr.height]="bar.hit.height" />
            @if (bar.ghost; as g) {
              <rect class="ghost" [attr.x]="g.x" [attr.y]="g.y" [attr.width]="g.width" [attr.height]="g.height" />
            }
            @if (bar.bar; as b) {
              <rect class="bar" [class.is-current]="bar.isCurrent" [attr.x]="b.x" [attr.y]="b.y" [attr.width]="b.width" [attr.height]="b.height" rx="2" />
            }
            @if (bar.goalTick; as t) {
              <line class="goal" [attr.x1]="t.x1" [attr.x2]="t.x2" [attr.y1]="t.y" [attr.y2]="t.y" />
            }
            <text class="axis" [class.is-current]="bar.isCurrent" [attr.x]="bar.hit.x + bar.hit.width / 2" [attr.y]="layout.height - 8" text-anchor="middle">{{ bar.label }}</text>
          </g>
        }
        </svg>
      </div>
      <p class="detail dsh-caption" aria-live="polite">{{ hoveredText() }}</p>
    </article>
  `,
})
export class MonthlyRevenueChartComponent {
  readonly points = input.required<MonthlyRevenuePoint[]>();
  /** Mês de referência ("YYYY-MM") destacado em teal sólido. */
  readonly currentMonth = input.required<string>();
  readonly monthSelect = output<string>();

  protected readonly layout = CHART_LAYOUT;
  protected readonly hovered = signal<string | null>(null);
  protected readonly chart = computed(() => buildMonthlyChart(this.points(), this.currentMonth()));
  protected readonly year = computed(() => Number(this.currentMonth().slice(0, 4)));
  protected readonly hoveredText = computed(() => {
    const bar = this.chart().bars.find((b) => b.month === this.hovered());
    return bar ? describeMonthlyBar(bar) : 'Toque ou passe o mouse numa barra para ver os detalhes do mês.';
  });

  protected describe(bar: MonthlyBarView): string {
    return describeMonthlyBar(bar);
  }

  protected select(bar: MonthlyBarView): void {
    if (!bar.isFuture) this.monthSelect.emit(bar.month);
  }
}
