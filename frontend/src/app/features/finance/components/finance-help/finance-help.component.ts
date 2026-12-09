import { ChangeDetectionStrategy, Component, HostListener, input, signal } from '@angular/core';

export interface FinanceHelpContent {
  title: string;
  whatIs: string;
  howToAnalyze: string;
  insight: string;
  technicalNote?: string;
}

@Component({
  selector: 'app-finance-help',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span class="fh-help-wrap">
      <button
        type="button"
        class="fh-help-btn"
        [attr.aria-label]="'Ajuda sobre ' + topicLabel()"
        [attr.aria-expanded]="open()"
        (click)="toggle($event)"
      >
        i
      </button>
      @if (open()) {
        <section
          class="fh-help-pop"
          role="region"
          [attr.aria-label]="content().title"
          (click)="$event.stopPropagation()"
          (keydown)="$event.stopPropagation()"
        >
          <header class="fh-help-head">
            <strong>{{ content().title }}</strong>
            <button type="button" class="fh-help-close" aria-label="Fechar ajuda" (click)="close()">×</button>
          </header>
          <p><strong>O que é:</strong> {{ content().whatIs }}</p>
          <p><strong>Como analisar:</strong> {{ content().howToAnalyze }}</p>
          <p class="fh-insight"><strong>Na prática:</strong> {{ content().insight }}</p>
          @if (content().technicalNote; as note) {
            <p class="fh-note">{{ note }}</p>
          }
        </section>
      }
    </span>
  `,
  styles: [`
    .fh-help-wrap { position: relative; display: inline-flex; align-items: center; }
    .fh-help-btn {
      width: 17px; height: 17px; border-radius: 50%; border: 1px solid #9e9686;
      background: #faf8f4; color: #434b44; font-size: 11px; font-weight: 700;
      font-family: Georgia, serif; line-height: 1; cursor: pointer; padding: 0;
      display: inline-flex; align-items: center; justify-content: center;
    }
    .fh-help-btn:hover { background: #1d4528; color: #fff; border-color: #1d4528; }
    .fh-help-btn:focus-visible { outline: 2px solid #1d4528; outline-offset: 2px; }
    .fh-help-pop {
      position: absolute; top: 24px; left: 0; z-index: 40; width: 300px;
      background: #fff; border: 1px solid #cbc3b2; border-radius: 8px;
      padding: 12px 14px; box-shadow: 0 8px 24px rgba(24, 29, 25, 0.14);
      font-size: 0.8rem; line-height: 1.45; color: #181d19; font-weight: 400;
      text-transform: none; letter-spacing: 0; text-align: left;
    }
    .fh-help-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 6px; }
    .fh-help-close { border: none; background: transparent; cursor: pointer; font-size: 1rem; color: #666f67; line-height: 1; }
    .fh-help-pop p { margin: 0 0 6px; }
    .fh-insight { background: #e5efe7; padding: 6px 8px; border-radius: 4px; color: #103f20; }
    .fh-note { font-size: 0.72rem; color: #666f67; margin-bottom: 0; }
  `],
})
export class FinanceHelpComponent {
  readonly topicLabel = input.required<string>();
  readonly content = input.required<FinanceHelpContent>();
  readonly size = input<'xs' | 'sm' | 'md'>('sm');
  readonly open = signal(false);

  toggle(event: Event): void {
    event.stopPropagation();
    this.open.update((v) => !v);
  }

  close(): void {
    this.open.set(false);
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.open()) this.open.set(false);
  }

  @HostListener('document:click')
  onDocumentClick(): void {
    if (this.open()) this.open.set(false);
  }
}
