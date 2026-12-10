/**
 * Cabeçalho da tela inicial: saudação, data por extenso, "atualizado às HH:MM" e botão Atualizar (P-192).
 */
import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-dsh-header',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: [`
    :host { display: block; }
    .head { display: flex; align-items: flex-end; justify-content: space-between; gap: var(--space-4); flex-wrap: wrap; }
    .head__title { font-size: 1.75rem; line-height: 1.15; font-weight: 700; }
    .head__date { margin-top: 2px; font-size: 0.9375rem; color: var(--text-secondary); }
    .head__actions { display: flex; align-items: center; gap: var(--space-3); }
    .head__updated { font-size: 0.8125rem; color: var(--text-muted); }
    @media (max-width: 767.98px) { .head__title { font-size: 1.375rem; } }
  `],
  template: `
    <div class="head">
      <div>
        <h1 class="head__title">{{ greeting() }}</h1>
        <p class="head__date">Hoje · {{ dateLabel() }}</p>
      </div>
      <div class="head__actions">
        <span class="head__updated" aria-live="polite">{{ updatedLabel() ? 'atualizado às ' + updatedLabel() : 'carregando…' }}</span>
        <button type="button" class="dsh-btn" [disabled]="isRefreshing()" (click)="refresh.emit()">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <polyline points="23 4 23 10 17 10"></polyline>
            <path d="M20.5 15a9 9 0 1 1-2.1-9.4L23 10"></path>
          </svg>
          Atualizar
        </button>
      </div>
    </div>
  `,
})
export class DashboardHeaderComponent {
  readonly greeting = input.required<string>();
  readonly dateLabel = input.required<string>();
  readonly updatedLabel = input<string | null>(null);
  readonly isRefreshing = input(false);
  readonly refresh = output<void>();
}
