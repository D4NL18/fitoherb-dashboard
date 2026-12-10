/**
 * Card principal do período: faturamento (valor + comparativos MoM/YoY em % e R$), barra de meta com marcador do
 * "esperado até hoje", quanto falta e meta diária, botão ✎ Meta e CTA quando não há meta (P-185). Quando o período
 * inclui hoje, mostra discretamente o valor dos pedidos em aberto ainda a faturar.
 */
import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';
import { Comparison, DashboardPeriod, OverviewGoal } from '../../models/dashboard.models';
import { DshCompactMoneyPipe, DshIntPipe, DshMoneyPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { buildDelta, lastYearLabel, previousLabel } from '../../utils/delta';
import { formatSignedCompactMoney, spokenMoney } from '../../utils/dashboard-format';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { buildGoalView } from '../../utils/goal-view';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';
import { DeltaComponent } from '../delta/delta.component';

@Component({
  selector: 'app-dsh-revenue-goal-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshCompactMoneyPipe, DshPercentPipe, DshIntPipe, InfoHelpComponent, DeltaComponent],
  styleUrl: './revenue-goal-card.component.scss',
  template: `
    <article class="dsh-card goal-card" aria-labelledby="dsh-revenue-title">
      <header class="dsh-card__head">
        <h3 id="dsh-revenue-title" class="dsh-card__title">
          Faturamento
          <app-info-help topicLabel="Faturamento" [content]="help.revenue" size="xs" preferredAlign="start" />
        </h3>
        <button type="button" class="dsh-btn is-small" aria-label="Editar meta de faturamento" (click)="editGoal.emit()">
          <span aria-hidden="true">✎</span> Meta
        </button>
      </header>

      <p class="dsh-value dsh-value--xl">
        <span aria-hidden="true">{{ revenue().value | dshMoney }}</span>
        <span class="dsh-sr-only">Faturamento: {{ spoken() }}</span>
      </p>
      @if (toInvoice(); as pending) {
        <p class="to-invoice">
          <span class="to-invoice__swatch" aria-hidden="true"></span>
          + {{ pending | dshMoney }} a faturar <span class="to-invoice__hint">(pedidos em aberto)</span>
        </p>
      }
      <div class="deltas">
        <app-dsh-delta [delta]="previousDelta()" />
        <app-dsh-delta [delta]="lastYearDelta()" />
      </div>

      <div class="goal">
        @if (view().hasGoal) {
          <div class="goal__head">
            <span class="goal__label">
              {{ view().label }}
              <strong class="dsh-num">{{ goal().value | dshCompactMoney }}</strong>
              @if (view().sourceLabel; as source) {
                <span class="goal__source">({{ source }})</span>
              }
            </span>
            <strong class="dsh-num goal__pct">{{ goal().achievedPct | dshPercent }}</strong>
          </div>
          <div class="progress" role="img" [attr.aria-label]="progressLabel()">
            <div class="progress__track">
              <div class="progress__fill" [style.width.%]="view().barPct"></div>
              @if (view().expectedPct !== null) {
                <div class="progress__expected" [style.left.%]="view().expectedPct" aria-hidden="true"></div>
              }
            </div>
          </div>
          <p class="dsh-caption">
            @if (goal().expectedPctToDate !== null) {
              esperado até hoje {{ goal().expectedPctToDate | dshPercent }} ·
            }
            faltam {{ view().remaining | dshCompactMoney }} em {{ view().workdaysLeft | dshInt }} dias úteis
            @if (view().dailyGoal !== null) {
              → meta diária {{ view().dailyGoal | dshCompactMoney }}
            }
          </p>
          @if (view().missingMonths > 0) {
            <p class="dsh-alert is-warning goal__warn">{{ view().missingMonths }} {{ view().missingMonths === 1 ? 'mês' : 'meses' }} sem meta cadastrada: a meta do ano está incompleta.</p>
          }
        } @else {
          <p class="goal__empty">Nenhuma meta cadastrada para este período.</p>
          <button type="button" class="dsh-btn is-primary is-small goal__cta" (click)="editGoal.emit()">{{ view().ctaLabel }}</button>
        }
      </div>
    </article>
  `,
})
export class RevenueGoalCardComponent {
  readonly revenue = input.required<Comparison>();
  readonly goal = input.required<OverviewGoal>();
  readonly period = input.required<DashboardPeriod>();
  readonly referenceDate = input.required<string>();
  readonly missingMonths = input(0);
  /** Valor dos pedidos em aberto a faturar; null/0 quando o período não inclui hoje. */
  readonly toInvoice = input<number | null>(null);
  readonly editGoal = output<void>();

  protected readonly help = DASHBOARD_HELP;
  protected readonly spoken = computed(() => spokenMoney(this.revenue().value));
  protected readonly view = computed(() => buildGoalView(this.goal(), this.period(), this.referenceDate(), this.missingMonths()));
  protected readonly previousDelta = computed(() => {
    const label = previousLabel(this.period());
    return label ? buildDelta(this.revenue().previous, label, { period: this.period(), absFormatter: formatSignedCompactMoney }) : null;
  });
  protected readonly lastYearDelta = computed(() =>
    buildDelta(this.revenue().lastYear, lastYearLabel(this.revenue().lastYear), { period: this.period(), absFormatter: formatSignedCompactMoney }),
  );
  protected readonly progressLabel = computed(() => {
    const v = this.view();
    return `${Math.round(v.barPct)}% da meta atingida${v.expectedPct === null ? '' : `, esperado ${Math.round(v.expectedPct)}%`}`;
  });
}
