/**
 * Banner de erro por bloco (Design Plan §4): mensagem amigável, código DSH-00X e "Tentar de novo".
 * Quando há dados anteriores, informa "dados de HH:MM" para o usuário saber que o conteúdo está defasado.
 */
import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';
import { DashboardError } from '../../models/dashboard.models';
import { formatClock } from '../../utils/dashboard-dates';

@Component({
  selector: 'app-dsh-block-error',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="dsh-alert is-error" role="alert">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"></path>
        <line x1="12" y1="9" x2="12" y2="13"></line>
        <line x1="12" y1="17" x2="12.01" y2="17"></line>
      </svg>
      <div class="dsh-alert__body">
        <span>{{ error().message }}</span>
        @if (error().code; as code) {
          <span class="dsh-alert__code"> ({{ code }})</span>
        }
        @if (staleLabel(); as stale) {
          <div class="dsh-stale">{{ stale }}</div>
        }
      </div>
      <button type="button" class="dsh-btn is-small" [disabled]="isRetrying()" (click)="retry.emit()">Tentar de novo</button>
    </div>
  `,
})
export class BlockErrorComponent {
  readonly error = input.required<DashboardError>();
  readonly staleAt = input<Date | null>(null);
  readonly isRetrying = input(false);
  readonly retry = output<void>();

  protected readonly staleLabel = computed(() => {
    const at = this.staleAt();
    return at ? `Exibindo dados de ${formatClock(at)}.` : null;
  });
}
