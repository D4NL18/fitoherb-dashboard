/**
 * Comparativo "▲ 12,3% vs mês ant." (ícone + cor + texto, nunca só cor — WCAG AA).
 * Componente de apresentação: recebe o `DeltaView` já calculado por `buildDelta`.
 */
import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { DeltaView } from '../../utils/delta';

@Component({
  selector: 'app-dsh-delta',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (delta(); as d) {
      <span class="dsh-delta" [class.is-positive]="d.tone === 'positive'" [class.is-negative]="d.tone === 'negative'" [class.is-neutral]="d.tone === 'neutral'">
        <span aria-hidden="true">{{ d.arrow }} {{ d.text }}</span>
        @if (d.absText) {
          <span class="dsh-delta__abs" aria-hidden="true">({{ d.absText }})</span>
        }
        <span class="dsh-delta__label" aria-hidden="true">{{ d.label }}{{ d.note ? ' · ' + d.note : '' }}</span>
        <span class="dsh-sr-only">{{ d.ariaLabel }}</span>
      </span>
    }
  `,
})
export class DeltaComponent {
  readonly delta = input.required<DeltaView | null>();
}
