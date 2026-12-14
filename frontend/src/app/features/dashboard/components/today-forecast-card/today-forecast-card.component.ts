/**
 * Card "Previsão do dia" (P-187): faturado e a faturar em destaque, total previsto abaixo em tamanho menor, barra empilhada (faturado sólido + a faturar hachurado)
 * e mini-cards de ritmo, projeção e horas restantes. Sem meta do dia: a comparação com metas fica nos cards de período e no ranking de vendedores.
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { TodayForecast } from '../../models/dashboard.models';
import { DshCompactMoneyPipe, DshHoursPipe, DshMoneyPipe, DshPerHourPipe } from '../../pipes/dashboard-format.pipes';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { WORKDAY_STATE_LABEL, buildForecastBar, resolveWorkdayState } from '../../utils/forecast-view';
import { spokenMoney } from '../../utils/dashboard-format';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';

@Component({
  selector: 'app-dsh-today-forecast-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshCompactMoneyPipe, DshPerHourPipe, DshHoursPipe, InfoHelpComponent],
  styleUrl: './today-forecast-card.component.scss',
  template: `
    <article class="dsh-card forecast" aria-labelledby="dsh-forecast-title">
      <header class="dsh-card__head">
        <h3 id="dsh-forecast-title" class="dsh-card__title">
          Previsão do dia
          <app-info-help topicLabel="Previsão do dia" [content]="help.forecast" size="xs" preferredAlign="start" />
        </h3>
      </header>

      <div class="split">
        <div class="split__item">
          <span class="split__label"><span class="legend__swatch is-invoiced" aria-hidden="true"></span>Faturado</span>
          <strong class="dsh-value dsh-value--xl split__value">{{ forecast().invoiced | dshMoney }}</strong>
        </div>
        <div class="split__item">
          <span class="split__label"><span class="legend__swatch is-pending" aria-hidden="true"></span>A faturar</span>
          <strong class="dsh-value dsh-value--xl split__value">{{ forecast().toInvoice | dshMoney }}</strong>
        </div>
      </div>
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

      <div class="minis">
        @if (workdayMessage(); as message) {
          <p class="minis__message dsh-caption">{{ message }}</p>
        } @else {
          <div class="mini">
            <span class="dsh-caption">Ritmo atual</span>
            <strong class="dsh-value dsh-value--md">{{ forecast().pacePerHour | dshPerHour }}</strong>
          </div>
          <div class="mini">
            <span class="dsh-caption">Projeção às {{ endHourLabel() }}</span>
            <strong class="dsh-value dsh-value--md">{{ forecast().projection18h | dshCompactMoney }}</strong>
          </div>
          <div class="mini">
            <span class="dsh-caption">Horas restantes</span>
            <strong class="dsh-value dsh-value--md">{{ forecast().hoursLeft | dshHours }}</strong>
          </div>
        }
      </div>
    </article>
  `,
})
export class TodayForecastCardComponent {
  readonly forecast = input.required<TodayForecast>();
  /** Horário de fim do expediente ("18:00"), exibido no rótulo da projeção. */
  readonly businessEnd = input('18:00');

  protected readonly help = DASHBOARD_HELP;
  protected readonly bar = computed(() => buildForecastBar(this.forecast()));
  protected readonly endHourLabel = computed(() => `${this.businessEnd().slice(0, 2)}h`);
  protected readonly spoken = computed(() => spokenMoney(this.forecast().total));
  protected readonly workdayMessage = computed(() => {
    const state = resolveWorkdayState(this.forecast());
    return state === 'RUNNING' ? null : WORKDAY_STATE_LABEL[state];
  });
  protected readonly barLabel = computed(() => {
    const f = this.forecast();
    return `Faturado ${spokenMoney(f.invoiced)} e a faturar ${spokenMoney(f.toInvoice)}.`;
  });
}
