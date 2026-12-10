/**
 * Estado vazio padrão: ícone em caixa neutra, título, texto orientador e CTA opcional (Design System §6.3).
 */
import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-dsh-empty-state',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="dsh-empty">
      <span class="dsh-empty__icon" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <line x1="18" y1="20" x2="18" y2="10"></line>
          <line x1="12" y1="20" x2="12" y2="4"></line>
          <line x1="6" y1="20" x2="6" y2="14"></line>
        </svg>
      </span>
      <p class="dsh-empty__title">{{ title() }}</p>
      @if (text()) {
        <p class="dsh-empty__text">{{ text() }}</p>
      }
      @if (ctaLabel(); as label) {
        <button type="button" class="dsh-btn is-primary is-small" (click)="cta.emit()">{{ label }}</button>
      }
    </div>
  `,
})
export class EmptyStateComponent {
  readonly title = input.required<string>();
  readonly text = input('');
  readonly ctaLabel = input<string | null>(null);
  readonly cta = output<void>();
}
