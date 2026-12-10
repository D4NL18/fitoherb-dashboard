/**
 * Detecção reativa de viewport compacto (< 768 px) usada pelo mapa do dashboard para ocultá-lo por padrão no celular.
 */
import { DestroyRef, Injectable, inject, signal } from '@angular/core';

const COMPACT_QUERY = '(max-width: 767.98px)';

@Injectable({ providedIn: 'root' })
export class DashboardViewportService {
  private readonly mediaQuery =
    typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(COMPACT_QUERY) : null;

  readonly isCompact = signal<boolean>(this.mediaQuery ? this.mediaQuery.matches : false);

  constructor() {
    const query = this.mediaQuery;
    if (!query) return;
    const handler = (event: MediaQueryListEvent): void => this.isCompact.set(event.matches);
    query.addEventListener('change', handler);
    inject(DestroyRef).onDestroy(() => query.removeEventListener('change', handler));
  }
}
