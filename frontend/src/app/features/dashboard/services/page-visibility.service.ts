/**
 * Abstração da Page Visibility API: expõe `isVisible()` e o fluxo `changes$`, permitindo pausar o auto-refresh
 * com a aba oculta (P-192) e substituir por um fake nos testes.
 */
import { DOCUMENT } from '@angular/common';
import { Injectable, inject } from '@angular/core';
import { Observable, fromEvent, map } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class PageVisibilityService {
  private readonly document = inject(DOCUMENT);

  readonly changes$: Observable<boolean> = fromEvent(this.document, 'visibilitychange').pipe(map(() => this.isVisible()));

  isVisible(): boolean {
    return this.document.visibilityState !== 'hidden';
  }
}
