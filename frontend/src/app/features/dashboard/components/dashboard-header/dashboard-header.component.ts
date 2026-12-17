/**
 * Barra superior da tela inicial: "atualizado às HH:MM" e botão Atualizar (P-192), sem saudação nem data.
 */
import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-dsh-header',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: [`
    :host { display: block; }
    .head { display: flex; align-items: center; justify-content: flex-end; gap: var(--space-4); flex-wrap: wrap; }
    .head__actions { display: flex; align-items: center; gap: var(--space-3); flex-wrap: wrap; }
    .head__updated { font-size: 0.8125rem; color: var(--text-muted); }
    @media (max-width: 639.98px) {
      .head { justify-content: stretch; }
      .head__actions { width: 100%; justify-content: space-between; }
    }
  `],
  template: `
    <div class="head">
      <h1 class="dsh-sr-only">Dashboard de Vendas</h1>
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
  readonly updatedLabel = input<string | null>(null);
  readonly isRefreshing = input(false);
  readonly refresh = output<void>();
}
