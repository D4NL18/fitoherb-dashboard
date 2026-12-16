import { Injectable } from '@angular/core';
import { EMPTY, Observable, catchError, take } from 'rxjs';

type IdleCallbackWindow = Window & {
  requestIdleCallback?: (callback: () => void, options?: { timeout: number }) => number;
};

const IDLE_FALLBACK_DELAY_MS = 2000;
const IDLE_TIMEOUT_MS = 4000;

/**
 * Serviço de pré-aquecimento silencioso em baixa prioridade (idle) após a pintura inicial.
 * Executa no máximo uma vez por sessão de navegador para aquecer caches de rotas secundárias
 * sem competir com o carregamento acima da dobra.
 */
@Injectable({ providedIn: 'root' })
export class DataPrefetcherService {
  private hasScheduled = false;

  scheduleIdlePrefetch(tasks: Array<() => Observable<unknown>>): void {
    if (this.hasScheduled || tasks.length === 0) {
      return;
    }
    this.hasScheduled = true;

    const runTasks = (): void => {
      for (const task of tasks) {
        try {
          task()
            .pipe(
              take(1),
              catchError(() => EMPTY),
            )
            .subscribe();
        } catch {
          // Falhas de prefetch em background são sempre silenciosas.
        }
      }
    };

    if (typeof window === 'undefined') {
      return;
    }

    const win = window as IdleCallbackWindow;
    setTimeout(() => {
      if (typeof win.requestIdleCallback === 'function') {
        win.requestIdleCallback(runTasks, { timeout: IDLE_TIMEOUT_MS });
      } else {
        runTasks();
      }
    }, IDLE_FALLBACK_DELAY_MS);
  }
}
