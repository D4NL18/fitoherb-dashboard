/**
 * Tabela da Curva ABC genérica (produtos/clientes, P-186): busca com debounce de 300 ms, chips A/B/C (toggle),
 * rolagem interna com cabeçalho fixo e paginação numerada (no servidor). Selos: A verde, B âmbar, C neutro.
 * Em celular cada linha vira duas linhas compactas (nº, nome e selo; depois valor e acumulado), sem rolagem horizontal.
 * A busca de clientes sai por POST (a store decide); aqui só se emite o termo normalizado.
 */
import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, input, output, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, debounceTime, filter, map } from 'rxjs';
import { AbcBlockState, AbcClass, AbcQuery } from '../../models/dashboard.models';
import { DshIntPipe, DshMoneyPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { pageButtons as buildPageButtons } from '../../utils/pagination';
import { ABC_PAGE_SIZE, SEARCH_DEBOUNCE_MS, SEARCH_MAX_LENGTH } from '../../utils/dashboard-constants';
import { normalizeSearchTerm } from '../../utils/text-search';
import { InfoHelpComponent, InfoHelpContent } from '../../../../shared/components/info-help/info-help.component';
import { BlockErrorComponent } from '../block-error/block-error.component';
import { EmptyStateComponent } from '../empty-state/empty-state.component';

const CLASSES: readonly AbcClass[] = ['A', 'B', 'C'];
const SKELETON_ROWS = Array.from({ length: 8 }, (_, i) => i);
const FULL = 100;

@Component({
  selector: 'app-dsh-abc-table',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshPercentPipe, DshIntPipe, InfoHelpComponent, BlockErrorComponent, EmptyStateComponent],
  styleUrl: './abc-table.component.scss',
  template: `
    <article class="dsh-card" [attr.aria-labelledby]="titleId()">
      <header class="dsh-card__head">
        <h3 [id]="titleId()" class="dsh-card__title">
          {{ title() }}
          <app-info-help [topicLabel]="title()" [content]="help()" size="xs" preferredAlign="start" />
        </h3>
      </header>

      <div class="tools">
        <label class="tools__search">
          <span class="dsh-sr-only">Buscar em {{ title() }}</span>
          <input type="search" class="dsh-input" [attr.maxlength]="maxLength" [placeholder]="showSupplier() ? 'Buscar por produto ou fornecedor' : 'Buscar'" [value]="searchText()" (input)="onSearch($event)" />
        </label>
        <div class="tools__chips" role="group" aria-label="Filtrar por classe">
          @for (cls of classes; track cls) {
            <button type="button" class="dsh-chip" [attr.aria-pressed]="state().query.cls === cls" (click)="toggleClass(cls)">
              <span class="dsh-sr-only">Classe {{ cls }}:</span>
              <span class="badge" [class]="'badge is-' + cls.toLowerCase()" aria-hidden="true">{{ cls }}</span>
              <span>{{ state().data ? (counts()[cls] | dshInt) : '—' }}</span>
              <span class="dsh-sr-only">itens</span>
            </button>
          }
        </div>
      </div>

      @if (state().error; as error) {
        <app-dsh-block-error [error]="error" [staleAt]="state().data ? state().updatedAt : null" [isRetrying]="state().isLoading" (retry)="retry.emit()" />
      }

      @if (state().data; as data) {
        @if (data.items.length === 0) {
          <app-dsh-empty-state
            title="Nenhum item encontrado"
            text="Ajuste a busca ou a classe selecionada."
            [ctaLabel]="hasFilters() ? 'Limpar filtros' : null"
            (cta)="clearFilters()"
          />
        } @else {
          <div class="scroll dsh-table-wrap" role="region" tabindex="0" [attr.aria-label]="'Tabela ' + title()" [class.is-refreshing]="state().isLoading">
            <table class="dsh-table">
              <caption class="dsh-sr-only">{{ title() }} ordenada por faturamento líquido, com percentual acumulado e classe</caption>
              <thead>
                <tr>
                  <th scope="col" class="c-rank">#</th>
                  <th scope="col" class="c-name">Nome</th>
                  @if (showSupplier()) {
                    <th scope="col" class="c-supplier">Fornecedor</th>
                  }
                  <th scope="col" class="is-right c-value">Valor</th>
                  <th scope="col" class="is-right c-share">%</th>
                  <th scope="col" class="c-cum">Acumulado</th>
                  <th scope="col" class="c-cls">Classe</th>
                </tr>
              </thead>
              <tbody>
                @for (item of data.items; track item.code) {
                  <tr [class.has-supplier]="showSupplier()">
                    <td class="dsh-num c-rank">{{ item.rank }}</td>
                    <th scope="row" class="name c-name" [title]="item.name">{{ item.name }}</th>
                    @if (showSupplier()) {
                      <td class="supplier c-supplier" [title]="item.supplier ?? ''">{{ item.supplier || '—' }}</td>
                    }
                    <td class="is-right c-value" data-label="Valor">{{ item.revenue | dshMoney }}</td>
                    <td class="is-right c-share" data-label="Participação">{{ item.share | dshPercent }}</td>
                    <td class="c-cum" data-label="Acumulado">
                      <div class="cum"><div class="cum__bar" aria-hidden="true"><div class="cum__fill" [style.width.%]="cumPct(item.cumulativeShare)"></div></div><span class="dsh-num cum__text">{{ item.cumulativeShare | dshPercent: 0 }}</span></div>
                    </td>
                    <td class="c-cls"><span [class]="'badge is-' + item.cls.toLowerCase()"><span class="dsh-sr-only">Classe </span>{{ item.cls }}</span></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <nav class="foot" aria-label="Paginação da tabela">
            <span class="dsh-caption">{{ range().from | dshInt }}–{{ range().to | dshInt }} de {{ state().totalItems | dshInt }} itens</span>
            @if (totalPages() > 1) {
              <div class="foot__buttons">
                <button type="button" class="dsh-btn is-small" [disabled]="state().page <= 1 || state().isLoading" (click)="go(state().page - 1)" aria-label="Página anterior">‹</button>
                @for (p of pageButtons(); track $index) {
                  @if (p === null) {
                    <span class="foot__gap" aria-hidden="true">…</span>
                  } @else {
                    <button type="button" class="dsh-btn is-small" [class.is-active]="p === state().page" [attr.aria-current]="p === state().page ? 'page' : null" [disabled]="state().isLoading" (click)="go(p)">{{ p }}</button>
                  }
                }
                <button type="button" class="dsh-btn is-small" [disabled]="state().page >= totalPages() || state().isLoading" (click)="go(state().page + 1)" aria-label="Próxima página">›</button>
              </div>
            }
          </nav>
        }
      } @else if (state().isLoading) {
        <div class="skeleton" role="status" aria-busy="true">
          <span class="dsh-sr-only">Carregando curva ABC</span>
          @for (n of skeletonRows; track n) {
            <span class="skeleton-box dsh-skel is-row" aria-hidden="true"></span>
          }
        </div>
      }
    </article>
  `,
})
export class AbcTableComponent {
  readonly title = input.required<string>();
  readonly titleId = input.required<string>();
  readonly help = input.required<InfoHelpContent>();
  readonly state = input.required<AbcBlockState>();
  /** Exibe a coluna Fornecedor (usada na Curva ABC de produtos). */
  readonly showSupplier = input(false);

  readonly queryChange = output<Partial<AbcQuery>>();
  readonly pageChange = output<number>();
  readonly retry = output<void>();

  protected readonly classes = CLASSES;
  protected readonly maxLength = SEARCH_MAX_LENGTH;
  protected readonly skeletonRows = SKELETON_ROWS;
  protected readonly searchText = signal('');
  protected readonly counts = computed(() => this.state().data?.counts ?? { A: 0, B: 0, C: 0 });

  protected readonly totalPages = computed(() => Math.max(1, Math.ceil(this.state().totalItems / ABC_PAGE_SIZE)));
  protected readonly pageButtons = computed(() => buildPageButtons(this.state().page, this.totalPages()));
  protected readonly range = computed(() => {
    const { page, totalItems } = this.state();
    const from = totalItems === 0 ? 0 : (page - 1) * ABC_PAGE_SIZE + 1;
    return { from, to: Math.min(totalItems, page * ABC_PAGE_SIZE) };
  });

  protected readonly hasFilters = computed(() => !!this.state().query.q || !!this.state().query.cls);

  private readonly search$ = new Subject<string>();
  /** Último termo já enviado: evita requisição repetida e ignora termos curtos quando não havia busca. */
  private lastQuery = '';

  constructor() {
    this.search$
      .pipe(
        debounceTime(SEARCH_DEBOUNCE_MS),
        map((text) => normalizeSearchTerm(text)),
        filter((q) => q !== this.lastQuery),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe((q) => {
        this.lastQuery = q;
        this.queryChange.emit({ q });
      });
  }

  protected onSearch(event: Event): void {
    const text = (event.target as HTMLInputElement).value;
    this.searchText.set(text);
    this.search$.next(text);
  }

  /** CTA do estado vazio: zera busca e classe numa única consulta. */
  protected clearFilters(): void {
    this.searchText.set('');
    this.search$.next('');
    this.lastQuery = '';
    this.queryChange.emit({ q: '', cls: null });
  }

  protected toggleClass(cls: AbcClass): void {
    this.queryChange.emit({ cls: this.state().query.cls === cls ? null : cls });
  }

  protected go(page: number): void {
    if (page >= 1 && page <= this.totalPages() && page !== this.state().page) this.pageChange.emit(page);
  }

  protected cumPct(fraction: number): number {
    return Math.min(Math.max(fraction * FULL, 0), FULL);
  }
}
