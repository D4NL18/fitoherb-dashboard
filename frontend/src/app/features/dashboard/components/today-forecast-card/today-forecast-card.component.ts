/**
 * Card "Previsão do dia" (P-187): faturado e a faturar em destaque, total previsto abaixo em tamanho menor e barra empilhada
 * (faturado sólido + a faturar hachurado). Sem meta do dia: a comparação com metas fica nos cards de período e no ranking de vendedores.
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { TodayForecast } from '../../models/dashboard.models';
import { DshMoneyPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { buildForecastBar } from '../../utils/forecast-view';
import { spokenMoney } from '../../utils/dashboard-format';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';

@Component({
  selector: 'app-dsh-today-forecast-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshPercentPipe, InfoHelpComponent],
  styleUrl: './today-forecast-card.component.scss',
  template: `
    <article class="dsh-card forecast" aria-labelledby="dsh-forecast-title">
      <header class="dsh-card__head">
        <h3 id="dsh-forecast-title" class="dsh-card__title">
          Previsão do dia
          <app-info-help topicLabel="Previsão do dia" [content]="help.forecast" size="xs" preferredAlign="start" />
        </h3>
        <span class="pct-pill dsh-num">{{ invoicedShare() | dshPercent: 0 }} faturado</span>
      </header>

      <div class="split">
        <div class="split__item">
          <span class="split__label"><span class="legend__swatch is-invoiced" aria-hidden="true"></span>Faturado</span>
          <strong class="dsh-value split__value">{{ forecast().invoiced | dshMoney }}</strong>
          <span class="dsh-caption">{{ invoicedShare() | dshPercent: 1 }} do previsto</span>
        </div>
        <div class="split__item split__item--divider">
          <span class="split__label"><span class="legend__swatch is-pending" aria-hidden="true"></span>A faturar</span>
          <strong class="dsh-value split__value">{{ forecast().toInvoice | dshMoney }}</strong>
          <span class="dsh-caption">{{ toInvoiceShare() | dshPercent: 1 }} do previsto</span>
        </div>
      </div>

      <div class="footer">
        <p class="total">
          Previsão do dia <strong class="dsh-num total__value">{{ forecast().total | dshMoney }}</strong>
          <span class="dsh-sr-only">: {{ spoken() }}</span>
        </p>

        <div class="bar" role="img" [attr.aria-label]="barLabel()">
          <div class="bar__track">
            <div class="bar__invoiced" [style.width.%]="bar().invoicedPct"></div>
            <div class="bar__pending" [style.width.%]="bar().toInvoicePct"></div>
          </div>
        </div>
      </div>
    </article>
  `,
})
export class TodayForecastCardComponent {
  readonly forecast = input.required<TodayForecast>();
  /** Mantido por compatibilidade de binding com a página. */
  readonly businessEnd = input('18:00');

  protected readonly help = DASHBOARD_HELP;
  protected readonly bar = computed(() => buildForecastBar(this.forecast()));
  protected readonly invoicedShare = computed(() => {
    const { invoiced, total } = this.forecast();
    return total > 0 ? invoiced / total : 0;
  });
  protected readonly toInvoiceShare = computed(() => {
    const { toInvoice, total } = this.forecast();
    return total > 0 ? toInvoice / total : 0;
  });
  protected readonly spoken = computed(() => spokenMoney(this.forecast().total));
  protected readonly barLabel = computed(() => {
    const f = this.forecast();
    return `Faturado ${spokenMoney(f.invoiced)} e a faturar ${spokenMoney(f.toInvoice)}.`;
  });
}
