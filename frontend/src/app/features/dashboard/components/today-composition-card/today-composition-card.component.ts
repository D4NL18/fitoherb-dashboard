/**
 * Composição da venda de hoje em cascata (P-190): bruta → descontos → líquida → CMV → margem bruta. Promoção, ICMS-ST e
 * custo ICM ficam recolhidos em "Ver promoção e impostos" (informativos). Margem = líquida − CMV; o spread não é exibido.
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { TodayComposition } from '../../models/dashboard.models';
import { DshMoneyPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { formatMoney } from '../../utils/dashboard-format';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';

const PCT_DECIMALS_PRECISE = 2;

@Component({
  selector: 'app-dsh-today-composition-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshPercentPipe, InfoHelpComponent],
  styleUrl: './today-composition-card.component.scss',
  template: `
    <article class="dsh-card" aria-labelledby="dsh-composition-title">
      <header class="dsh-card__head">
        <h3 id="dsh-composition-title" class="dsh-card__title">Composição da venda de hoje</h3>
      </header>

      <ol class="cascade">
        <li class="step">
          <span class="step__label metric-label-inline">Venda bruta</span>
          <strong class="dsh-value dsh-value--lg">{{ composition().grossSales | dshMoney }}</strong>
          <span class="dsh-caption">preço de tabela</span>
        </li>
        <li class="step">
          <span class="step__label metric-label-inline">Descontos <app-info-help topicLabel="Descontos" [content]="help.discounts" size="xs" preferredAlign="start" /></span>
          <strong class="dsh-value dsh-value--lg is-negative">{{ negativeDiscount() }}</strong>
          <span class="dsh-caption">{{ composition().discountPct | dshPercent: precise }} da venda bruta</span>
        </li>
        <li class="step">
          <span class="step__label metric-label-inline">Venda líquida</span>
          <strong class="dsh-value dsh-value--lg">{{ composition().netSales | dshMoney }}</strong>
          <span class="dsh-caption">após descontos</span>
        </li>
        <li class="step">
          <span class="step__label metric-label-inline">CMV <app-info-help topicLabel="CMV" [content]="help.cmv" size="xs" preferredAlign="start" /></span>
          <strong class="dsh-value dsh-value--lg">{{ composition().cmv | dshMoney }}</strong>
          <span class="dsh-caption">{{ composition().cmvPct | dshPercent }} da líquida</span>
        </li>
        <li class="step">
          <span class="step__label metric-label-inline">Margem bruta <app-info-help topicLabel="Margem bruta" [content]="help.grossMargin" size="xs" preferredAlign="end" /></span>
          <strong class="dsh-value dsh-value--lg" [class.is-positive]="isMarginAboveAverage()">{{ composition().grossMargin | dshMoney }}</strong>
          <span class="dsh-caption" [class.is-positive]="isMarginAboveAverage()">
            {{ composition().grossMarginPct | dshPercent: precise }}{{ isMarginAboveAverage() ? ' · acima da média do mês' : '' }}
          </span>
        </li>
      </ol>

      <details class="more">
        <summary class="more__summary">Ver promoção e impostos</summary>
        <ul class="secondary">
          <li class="metric-label-inline">
            Promoção {{ composition().promoSales | dshMoney }} ({{ composition().promoPct | dshPercent }})
            <app-info-help topicLabel="Venda em promoção" [content]="help.promo" size="xs" preferredAlign="start" />
          </li>
          <li class="metric-label-inline">
            ICMS-ST {{ composition().icmsSt | dshMoney }}
            <app-info-help topicLabel="ICMS-ST" [content]="help.icmsSt" size="xs" preferredAlign="start" />
          </li>
          <li class="metric-label-inline">
            Custo ICM {{ composition().icmsCost | dshMoney }}
            <app-info-help topicLabel="Custo ICM" [content]="help.icmsCost" size="xs" preferredAlign="start" />
          </li>
        </ul>
      </details>
    </article>
  `,
})
export class TodayCompositionCardComponent {
  readonly composition = input.required<TodayComposition>();
  /** Margem % média do período corrente (mês); a margem do dia fica verde quando é maior ou igual (Design Plan §3.4). */
  readonly monthMarginPct = input<number | null>(null);

  protected readonly help = DASHBOARD_HELP;
  protected readonly precise = PCT_DECIMALS_PRECISE;
  protected readonly negativeDiscount = computed(() => formatMoney(-Math.abs(this.composition().discounts)));
  protected readonly isMarginAboveAverage = computed(() => {
    const day = this.composition().grossMarginPct;
    const month = this.monthMarginPct();
    return day !== null && month !== null && day >= month;
  });
}
