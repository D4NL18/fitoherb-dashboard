/**
 * Casca de modal acessível do dashboard: role="dialog" aria-modal, foco preso (Tab/Shift+Tab), fechamento por Esc,
 * clique no fundo e botão "Fechar", e devolução do foco ao elemento de origem ao destruir (WCAG 2.4.3).
 * Uso: `@if (isOpen()) { <app-dsh-modal title="..." (closed)="..."> conteúdo </app-dsh-modal> }`.
 */
import { DOCUMENT } from '@angular/common';
import {
  AfterViewInit,
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  HostListener,
  OnDestroy,
  inject,
  input,
  output,
  viewChild,
} from '@angular/core';

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

let nextModalId = 0;

@Component({
  selector: 'app-dsh-modal',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './modal-shell.component.scss',
  template: `
    <div class="modal-backdrop" (mousedown)="onBackdropMouseDown($event)">
      <section
        #dialog
        class="modal"
        [class.is-wide]="size() === 'lg'"
        role="dialog"
        aria-modal="true"
        tabindex="-1"
        [attr.aria-labelledby]="titleId"
        (keydown)="onKeydown($event)"
      >
        <header class="modal__head">
          <h2 class="modal__title" [id]="titleId">{{ title() }}</h2>
          <button type="button" class="modal__close" aria-label="Fechar" (click)="closed.emit()">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
          </button>
        </header>
        <div class="modal__body"><ng-content /></div>
        <footer class="modal__foot"><ng-content select="[modalFooter]" /></footer>
      </section>
    </div>
  `,
})
export class ModalShellComponent implements AfterViewInit, OnDestroy {
  private readonly document = inject(DOCUMENT);
  private readonly dialogRef = viewChild.required<ElementRef<HTMLElement>>('dialog');
  private readonly opener = this.document.activeElement instanceof HTMLElement ? this.document.activeElement : null;
  private readonly previousOverflow = this.document.body.style.overflow;

  readonly title = input.required<string>();
  readonly size = input<'md' | 'lg'>('md');
  readonly closed = output<void>();

  protected readonly titleId = `dsh-modal-title-${++nextModalId}`;

  ngAfterViewInit(): void {
    this.document.body.style.overflow = 'hidden';
    // Foco inicial no primeiro elemento focável; modais com campo (meta) movem o foco para ele ao carregar.
    (this.focusable()[0] ?? this.dialogRef().nativeElement).focus();
  }

  ngOnDestroy(): void {
    this.document.body.style.overflow = this.previousOverflow;
    if (this.opener?.isConnected) this.opener.focus();
  }

  @HostListener('document:keydown.escape', ['$event'])
  protected onEscape(event: Event): void {
    // Se há um popover ⓘ aberto dentro do modal, o Esc fecha só o popover (ele trata a tecla).
    if (this.dialogRef().nativeElement.querySelector('[aria-expanded="true"]')) return;
    event.preventDefault();
    this.closed.emit();
  }

  protected onBackdropMouseDown(event: MouseEvent): void {
    if (event.target === event.currentTarget) this.closed.emit();
  }

  protected onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Tab') return;
    const items = this.focusable();
    if (items.length === 0) {
      event.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = this.document.activeElement;
    if (event.shiftKey && (active === first || active === this.dialogRef().nativeElement)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  private focusable(): HTMLElement[] {
    return Array.from(this.dialogRef().nativeElement.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
      (el) => !el.hasAttribute('hidden') && el.getClientRects().length > 0,
    );
  }
}
