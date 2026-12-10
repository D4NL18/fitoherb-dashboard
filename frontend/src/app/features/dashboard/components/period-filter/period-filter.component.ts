/**
 * Filtro global de período (Design Plan §3.1): segmented Dia | Semana | Mês | Ano, seletor de data e a frase de
 * comparação gerada. Fica sticky abaixo da navbar ao rolar (em celular só o segmented fica fixo, para não ocupar
 * um quinto da tela). Segmented acessível como `radiogroup` com setas.
 */
import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { DASHBOARD_PERIODS, DashboardPeriod } from '../../models/dashboard.models';

const PERIOD_LABEL: Record<DashboardPeriod, string> = { DIA: 'Dia', SEMANA: 'Semana', MES: 'Mês', ANO: 'Ano' };

@Component({
  selector: 'app-dsh-period-filter',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './period-filter.component.scss',
  template: `
    <div class="filter" role="group" aria-label="Filtro de período do painel">
      <div class="filter__sticky">
      <div class="segmented" role="radiogroup" aria-label="Período" (keydown)="onKeydown($event)">
        @for (p of periods; track p) {
          <button
            type="button"
            role="radio"
            class="segmented__item"
            [class.is-active]="p === period()"
            [attr.aria-checked]="p === period()"
            [attr.tabindex]="p === period() ? 0 : -1"
            (click)="periodChange.emit(p)"
          >{{ labels[p] }}</button>
        }
      </div>
      </div>

      <div class="filter__meta">
      <label class="date">
        <span class="dsh-sr-only">Data de referência</span>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>
        <input type="date" class="dsh-input date__input" [value]="date()" [min]="minDate()" [max]="maxDate()" (change)="onDateChange($event)" />
      </label>

      @if (phrase(); as text) {
        <p class="filter__phrase">{{ text }}</p>
      }
      </div>
    </div>
  `,
})
export class PeriodFilterComponent {
  readonly period = input.required<DashboardPeriod>();
  readonly date = input.required<string>();
  readonly minDate = input.required<string>();
  readonly maxDate = input.required<string>();
  readonly phrase = input<string | null>(null);

  readonly periodChange = output<DashboardPeriod>();
  readonly dateChange = output<string>();

  protected readonly periods = DASHBOARD_PERIODS;
  protected readonly labels = PERIOD_LABEL;

  protected onDateChange(event: Event): void {
    const value = (event.target as HTMLInputElement).value;
    if (value) this.dateChange.emit(value);
  }

  protected onKeydown(event: KeyboardEvent): void {
    const step = event.key === 'ArrowRight' || event.key === 'ArrowDown' ? 1 : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const index = this.periods.indexOf(this.period());
    const next = this.periods[(index + step + this.periods.length) % this.periods.length];
    this.periodChange.emit(next);
    queueMicrotask(() => (event.currentTarget as HTMLElement).querySelector<HTMLElement>('[aria-checked="true"]')?.focus());
  }
}
