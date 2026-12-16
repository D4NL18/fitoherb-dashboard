/**
 * Card genérico de KPI secundário (Design Plan §3.7): título + ⓘ, valor, até dois comparativos e sparkline opcional.
 * Clique/Enter abre o modal de detalhe (P-193). O botão de ativação cobre o card sem aninhar controles.
 */
import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { InfoHelpComponent, InfoHelpContent } from '../../../../shared/components/info-help/info-help.component';
import { DeltaView } from '../../utils/delta';
import { KpiFootnote } from '../../utils/kpi-view';
import { DeltaComponent } from '../delta/delta.component';
import { SparklineComponent } from '../sparkline/sparkline.component';

@Component({
  selector: 'app-dsh-kpi-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [InfoHelpComponent, DeltaComponent, SparklineComponent],
  styleUrl: './kpi-card.component.scss',
  template: `
    <article class="dsh-card kpi" [class.is-clickable]="isClickable()">
      <header class="dsh-card__head">
        <h3 class="dsh-card__title">
          {{ title() }}
          @if (help(); as content) {
            <span class="dsh-card__above"><app-info-help [topicLabel]="title()" [content]="content" size="xs" preferredAlign="start" /></span>
          }
        </h3>
        @if (isClickable()) {
          <span class="dsh-card__chevron" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"></polyline></svg>
          </span>
        }
      </header>

      <p class="kpi__values">
        <span class="dsh-value dsh-value--lg" aria-hidden="true">{{ valueText() }}</span>
        @if (secondaryText(); as secondary) {
          <span class="dsh-value dsh-value--md kpi__secondary" aria-hidden="true">{{ secondary }}</span>
        }
        <span class="dsh-sr-only">{{ title() }}: {{ valueText() }}{{ secondaryText() ? ', ' + secondaryText() : '' }}</span>
      </p>

      <div class="kpi__deltas">
        @for (delta of deltas(); track $index) {
          <app-dsh-delta [delta]="delta" />
        }
      </div>

      @if (sparkline(); as values) {
        <app-dsh-sparkline [values]="values" [label]="'Tendência de ' + title()" />
      }

      @if (footnote(); as note) {
        <p class="kpi__footnote">
          <span class="kpi__footnote-label">{{ note.label }}</span>
          <span class="kpi__footnote-val dsh-num">
            <strong>{{ note.value }}</strong>
            @if (note.detail) {
              <span class="kpi__footnote-detail">· {{ note.detail }}</span>
            }
          </span>
        </p>
      }

      @if (isClickable()) {
        <button type="button" class="dsh-card__hit" [attr.aria-label]="'Ver detalhes de ' + title()" (click)="activate.emit()"></button>
      }
    </article>
  `,
})
export class KpiCardComponent {
  readonly title = input.required<string>();
  /** Texto do ⓘ; omitido quando o conceito é óbvio (menos ruído na tela). */
  readonly help = input<InfoHelpContent | null>(null);
  readonly valueText = input.required<string>();
  readonly secondaryText = input<string | null>(null);
  readonly deltas = input<(DeltaView | null)[]>([]);
  readonly sparkline = input<(number | null)[] | null>(null);
  readonly footnote = input<KpiFootnote | null>(null);
  readonly isClickable = input(true);
  readonly activate = output<void>();
}
