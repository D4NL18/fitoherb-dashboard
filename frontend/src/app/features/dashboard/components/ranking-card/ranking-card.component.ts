/**
 * Card genérico de ranking (vendedor/fornecedor, P-184): top 10 com barra proporcional ao líder, valor compacto,
 * participação e variação anual; "Ver todos" abre modal com a lista completa (top 15 + demais) e busca.
 */
import { NgTemplateOutlet } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { BlockState, RankingData } from '../../models/dashboard.models';
import { DshCompactMoneyPipe, DshIntPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { RANKING_VISIBLE_ITEMS } from '../../utils/dashboard-constants';
import { buildDeltaFromMagnitude } from '../../utils/delta';
import { buildRankingRows, filterRanking } from '../../utils/ranking-view';
import { InfoHelpComponent, InfoHelpContent } from '../../../../shared/components/info-help/info-help.component';
import { BlockErrorComponent } from '../block-error/block-error.component';
import { DeltaComponent } from '../delta/delta.component';
import { EmptyStateComponent } from '../empty-state/empty-state.component';
import { ModalShellComponent } from '../modal-shell/modal-shell.component';

const SKELETON_ROWS = Array.from({ length: RANKING_VISIBLE_ITEMS }, (_, i) => i);

@Component({
  selector: 'app-dsh-ranking-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [NgTemplateOutlet, DshCompactMoneyPipe, DshPercentPipe, DshIntPipe, InfoHelpComponent, BlockErrorComponent, DeltaComponent, EmptyStateComponent, ModalShellComponent],
  styleUrl: './ranking-card.component.scss',
  template: `
    <article class="dsh-card" [attr.aria-labelledby]="titleId()">
      <header class="dsh-card__head">
        <h3 [id]="titleId()" class="dsh-card__title">
          {{ title() }}
          @if (help(); as content) {
            <app-info-help [topicLabel]="title()" [content]="content" size="xs" preferredAlign="start" />
          }
        </h3>
        @if (rows().length > visibleLimit) {
          <button type="button" class="dsh-btn is-link is-small" (click)="isModalOpen.set(true)">Ver todos</button>
        }
      </header>

      @if (block().error; as error) {
        <app-dsh-block-error [error]="error" [staleAt]="block().data ? block().updatedAt : null" [isRetrying]="block().isLoading" (retry)="retry.emit()" />
      }

      @if (block().data; as data) {
        @if (data.items.length === 0) {
          <app-dsh-empty-state title="Sem vendas no período" text="Escolha outro período para ver o ranking." />
        } @else {
          <ol class="rank" [class.is-refreshing]="block().isLoading">
            <ng-container *ngTemplateOutlet="rowsTpl; context: { $implicit: topRows() }" />
          </ol>
        }
      } @else if (block().isLoading) {
        <ol class="rank" aria-busy="true" aria-label="Carregando ranking">
          @for (n of skeletonRows; track n) {
            <li class="rank__skel"><span class="skeleton-box dsh-skel is-row"></span></li>
          }
        </ol>
      }

      <ng-template #rowsTpl let-items>
        @for (row of items; track row.item.key) {
          <li class="rank__row">
            <span class="rank__pos dsh-num">{{ row.item.rank }}</span>
            <div class="rank__main">
              <div class="rank__line">
                <span class="rank__name" [title]="row.item.name">{{ row.item.name }}</span>
                <span class="rank__value dsh-num">{{ row.item.revenue | dshCompactMoney }}</span>
              </div>
              <div class="rank__bar" aria-hidden="true"><div class="rank__fill" [style.width.%]="row.barPct"></div></div>
              <div class="rank__meta dsh-caption">
                <span>{{ row.item.share | dshPercent }} do total · {{ row.item.orders | dshInt }} pedidos</span>
                <app-dsh-delta [delta]="yoy(row.item.lastYearDeltaPct)" />
              </div>
            </div>
          </li>
        }
      </ng-template>
    </article>

    @if (isModalOpen()) {
      <app-dsh-modal [title]="title() + ' · lista completa'" size="lg" (closed)="closeModal()">
        <label class="search">
          <span class="dsh-sr-only">Buscar por nome</span>
          <input type="search" class="dsh-input" placeholder="Buscar por nome" [value]="query()" (input)="onQuery($event)" />
        </label>
        <ol class="rank rank--modal">
          <ng-container *ngTemplateOutlet="rowsTpl; context: { $implicit: filteredRows() }" />
        </ol>
        @if (filteredRows().length === 0) {
          <p class="dsh-muted">Nenhum resultado para a busca.</p>
        }
        @if (block().data?.others; as others) {
          <p class="dsh-caption others">Demais {{ others.count | dshInt }}: {{ others.revenue | dshCompactMoney }} ({{ others.share | dshPercent }})</p>
        }
      </app-dsh-modal>
    }
  `,
})
export class RankingCardComponent {
  readonly title = input.required<string>();
  readonly titleId = input.required<string>();
  /** Texto do ⓘ; omitido nos rankings, que são autoexplicativos. */
  readonly help = input<InfoHelpContent | null>(null);
  readonly block = input.required<BlockState<RankingData>>();
  /** Rótulo do comparativo anual, ex.: "vs 2025". */
  readonly yoyLabel = input('vs ano ant.');
  readonly retry = output<void>();

  protected readonly visibleLimit = RANKING_VISIBLE_ITEMS;
  protected readonly skeletonRows = SKELETON_ROWS;
  protected readonly isModalOpen = signal(false);
  protected readonly query = signal('');

  protected readonly rows = computed(() => buildRankingRows(this.block().data?.items ?? []));
  protected readonly topRows = computed(() => this.rows().slice(0, RANKING_VISIBLE_ITEMS));
  protected readonly filteredRows = computed(() => filterRanking(this.rows(), this.query()));

  protected yoy(pct: number | null) {
    return buildDeltaFromMagnitude(pct, this.yoyLabel(), { kind: 'pct' });
  }

  protected onQuery(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
  }

  protected closeModal(): void {
    this.isModalOpen.set(false);
    this.query.set('');
  }
}
