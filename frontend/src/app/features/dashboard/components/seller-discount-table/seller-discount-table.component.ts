/**
 * Tabela "Desconto por vendedor" (P-191), enxuta em 4 colunas: Vendedor · Receita · Desconto (R$ e barra com % sobre a
 * tabela, marcador do limite de alerta) · Em promoção (%). 5 linhas com "Ver todos" inline e campo do limite (persistido
 * pelo store, com validação 0–100 visível). Em telas pequenas vira lista de cartões.
 */
import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { SellerDiscount } from '../../models/dashboard.models';
import { DshMoneyPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { DISCOUNT_LIMIT_MAX_PCT, DISCOUNT_LIMIT_MIN_PCT, DISCOUNT_VISIBLE_ROWS } from '../../utils/dashboard-constants';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { buildDiscountTable } from '../../utils/discount-view';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';
import { EmptyStateComponent } from '../empty-state/empty-state.component';

@Component({
  selector: 'app-dsh-seller-discount-table',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshPercentPipe, InfoHelpComponent, EmptyStateComponent],
  styleUrl: './seller-discount-table.component.scss',
  template: `
    <article class="dsh-card" aria-labelledby="dsh-discount-title">
      <header class="dsh-card__head head">
        <h3 id="dsh-discount-title" class="dsh-card__title">
          Desconto por vendedor
          <app-info-help topicLabel="Desconto por vendedor" [content]="help.discountBySeller" size="xs" preferredAlign="start" />
        </h3>
        <div class="limit">
          <label class="limit__label" for="dsh-discount-limit">
            <span class="dsh-caption">Limite de alerta</span>
          </label>
          <span class="limit__field">
            <input
              id="dsh-discount-limit"
              class="dsh-input limit__input"
              type="number"
              inputmode="decimal"
              [min]="min"
              [max]="max"
              step="1"
              [value]="limitPct()"
              [attr.aria-invalid]="isLimitInvalid() ? 'true' : null"
              [attr.aria-describedby]="isLimitInvalid() ? 'dsh-discount-limit-error' : null"
              (input)="onLimitInput($event)"
              (change)="onLimitChange($event)"
            />
            <span aria-hidden="true">%</span>
          </span>
          @if (isLimitInvalid()) {
            <p id="dsh-discount-limit-error" class="dsh-field-error limit__error" role="alert">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
              Use um valor entre {{ min }} e {{ max }}.
            </p>
          }
        </div>
      </header>

      @if (view().rows.length === 0) {
        <app-dsh-empty-state title="Nenhuma venda por vendedor hoje" text="Quando os primeiros pedidos forem faturados, os descontos por vendedor aparecem aqui." />
      } @else {
        <div class="dsh-table-wrap">
          <table class="dsh-table seller-table">
            <caption class="dsh-sr-only">Descontos por vendedor hoje sobre o preço de tabela</caption>
            <thead>
              <tr>
                <th scope="col">Vendedor</th>
                <th scope="col" class="is-right">Receita</th>
                <th scope="col" class="bar-col">Desconto (limite {{ limitPct() }}%)</th>
                <th scope="col" class="is-right">Em promoção</th>
              </tr>
            </thead>
            <tbody>
              @for (row of visibleRows(); track row.seller) {
                <tr class="row" [class.is-over]="row.isOverLimit">
                  <th scope="row" class="seller" data-label="Vendedor">{{ row.seller }}</th>
                  <td class="is-right" data-label="Receita">{{ row.revenue | dshMoney }}</td>
                  <td class="bar-col" data-label="Desconto">
                    <span class="discount-value">{{ row.discount | dshMoney }}</span>
                    <div class="meter">
                      <div class="meter__track" aria-hidden="true">
                        <div class="meter__fill" [class.is-over]="row.isOverLimit" [style.width.%]="row.barPct"></div>
                        <div class="meter__limit" [style.left.%]="view().limitMarkerPct"></div>
                      </div>
                      <span class="meter__pct" [class.is-over]="row.isOverLimit">
                        @if (row.isOverLimit) { <span aria-hidden="true">▲ </span><span class="dsh-sr-only">acima do limite: </span> }{{ row.discountPct | dshPercent }}
                      </span>
                    </div>
                  </td>
                  <td class="is-right" data-label="Em promoção">{{ row.promoPct | dshPercent: 0 }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
        @if (hiddenCount() > 0 || isExpanded()) {
          <button type="button" class="dsh-btn is-small toggle" [attr.aria-expanded]="isExpanded()" (click)="isExpanded.set(!isExpanded())">
            {{ isExpanded() ? 'Mostrar menos' : 'Ver todos os ' + view().rows.length + ' vendedores' }}
          </button>
        }
      }
    </article>
  `,
})
export class SellerDiscountTableComponent {
  readonly rows = input.required<SellerDiscount[]>();
  readonly limitPct = input.required<number>();
  readonly limitChange = output<number>();

  protected readonly help = DASHBOARD_HELP;
  protected readonly min = DISCOUNT_LIMIT_MIN_PCT;
  protected readonly max = DISCOUNT_LIMIT_MAX_PCT;
  protected readonly isExpanded = signal(false);
  protected readonly isLimitInvalid = signal(false);

  protected readonly view = computed(() => buildDiscountTable(this.rows(), this.limitPct()));
  protected readonly visibleRows = computed(() =>
    this.isExpanded() ? this.view().rows : this.view().rows.slice(0, DISCOUNT_VISIBLE_ROWS),
  );
  protected readonly hiddenCount = computed(() => Math.max(this.view().rows.length - DISCOUNT_VISIBLE_ROWS, 0));

  /** Valida enquanto digita: fora de 0–100 (ou vazio) marca o campo com erro e não grava. */
  protected onLimitInput(event: Event): void {
    this.isLimitInvalid.set(!this.isValidLimit((event.target as HTMLInputElement).value));
  }

  protected onLimitChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (!this.isValidLimit(input.value)) {
      this.isLimitInvalid.set(true);
      return;
    }
    this.isLimitInvalid.set(false);
    this.limitChange.emit(Number(input.value));
  }

  private isValidLimit(raw: string): boolean {
    if (raw.trim() === '') return false;
    const value = Number(raw);
    return Number.isFinite(value) && value >= this.min && value <= this.max;
  }
}
