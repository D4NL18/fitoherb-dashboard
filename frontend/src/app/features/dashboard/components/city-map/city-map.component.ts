/**
 * Distribuição geográfica (Design Plan §3.12): mapa Leaflet (carregado só quando visível) com bolhas de raio ∝ √faturamento
 * e lista lateral com chips de UF, busca e sincronismo lista ↔ bolha. O mapa é `aria-hidden`: a lista é a alternativa acessível.
 * Em telas pequenas o mapa fica oculto por padrão, com o botão "Ver mapa". A lista lateral mostra só as principais cidades;
 * "Ver todas" abre um modal com a tabela completa, paginada e com busca. O zoom do mapa responde à roda do mouse.
 */
import { DOCUMENT } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  NgZone,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import type * as Leaflet from 'leaflet';
import { BlockState, CitiesData, CityItem } from '../../models/dashboard.models';
import { DshCompactMoneyPipe, DshIntPipe, DshPercentPipe } from '../../pipes/dashboard-format.pipes';
import { DashboardViewportService } from '../../services/viewport.service';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import {
  LeafletApi,
  MAP_ATTRIBUTION,
  MAP_DEFAULT_CENTER,
  MAP_DEFAULT_ZOOM,
  MAP_FIT_PADDING_PX,
  MAP_MAX_ZOOM,
  MAP_TILE_CLASS,
  MAP_TILE_URL,
  loadLeaflet,
} from '../../utils/leaflet-loader';
import { bubbleRadius, cityKey, filterCities, hasCoordinates } from '../../utils/map-geometry';
import { formatCompactMoney } from '../../utils/dashboard-format';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';
import { BlockErrorComponent } from '../block-error/block-error.component';
import { EmptyStateComponent } from '../empty-state/empty-state.component';
import { ModalShellComponent } from '../modal-shell/modal-shell.component';
import { pageButtons as buildPageButtons } from '../../utils/pagination';
import { normalizeText } from '../../utils/text-search';

const FULL = 100;
/** Cidades exibidas na lista lateral; as demais ficam no modal "Ver todas". */
const TOP_CITIES = 8;
const ALL_CITIES_PAGE_SIZE = 10;
const HIGHLIGHT_WEIGHT = 3;
const BASE_WEIGHT = 1.5;
/** Sem o token `--color-primary` resolvido, o Leaflet herda a cor do texto (nunca um hex fixo no código). */
const FALLBACK_COLOR = 'currentColor';
/** Faixas de calor pela posição da cidade no ranking do filtro (tokens `--map-heat-*`, do mais frio ao mais quente). */
const HEAT_TIERS = [
  { token: '--map-heat-1', topShare: 1, label: 'Demais' },
  { token: '--map-heat-2', topShare: 0.6, label: 'Top 60%' },
  { token: '--map-heat-3', topShare: 0.3, label: 'Top 30%' },
  { token: '--map-heat-4', topShare: 0.1, label: 'Top 10%' },
] as const;

/** Índice da faixa para a cidade na posição `rank` (0 = maior receita) entre `count` cidades. */
export function heatTier(rank: number, count: number): number {
  const position = count > 0 ? (rank + 1) / count : 1;
  let tier = 0;
  HEAT_TIERS.forEach((t, i) => {
    if (position <= t.topShare) tier = i;
  });
  return tier;
}

@Component({
  selector: 'app-dsh-city-map',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshCompactMoneyPipe, DshIntPipe, DshPercentPipe, InfoHelpComponent, BlockErrorComponent, EmptyStateComponent, ModalShellComponent],
  styleUrl: './city-map.component.scss',
  template: `
    <article class="dsh-card" aria-labelledby="dsh-cities-title">
      <header class="dsh-card__head">
        <h3 id="dsh-cities-title" class="dsh-card__title">
          Distribuição geográfica
          <app-info-help topicLabel="Distribuição geográfica" [content]="help.cities" size="xs" preferredAlign="start" />
        </h3>
        <div class="actions">
          @if (isCompact()) {
            <button type="button" class="dsh-btn is-small" [attr.aria-pressed]="isMapShown()" (click)="isMapShown.set(!isMapShown())">
              {{ isMapShown() ? 'Ocultar mapa' : 'Ver mapa' }}
            </button>
          }
          @if (isMapShown()) {
            <button type="button" class="dsh-btn is-small" (click)="recenter()">Centralizar</button>
            <button type="button" class="dsh-btn is-small" (click)="toggleFullscreen()">Tela cheia</button>
          }
        </div>
      </header>

      @if (block().error; as error) {
        <app-dsh-block-error [error]="error" [staleAt]="block().data ? block().updatedAt : null" [isRetrying]="block().isLoading" (retry)="retry.emit()" />
      }

      @if (block().data; as data) {
        @if (data.items.length === 0) {
          <app-dsh-empty-state title="Nenhuma cidade com venda no período" text="Escolha outro período para ver a distribuição geográfica." />
        } @else {
          <div class="layout" [class.has-map]="isMapShown()">
            @if (isMapShown()) {
              <div #mapWrap class="map-wrap">
                <div #mapEl class="map" aria-hidden="true"></div>
                <ul class="heat-legend" aria-hidden="true">
                  @for (tier of heatLegend; track tier.token) {
                    <li><span class="heat-legend__dot" [style.background-color]="'var(' + tier.token + ')'"></span>{{ tier.label }}</li>
                  }
                </ul>
                @if (isMapLoading()) {
                  <div class="map__loading skeleton-box" aria-hidden="true"></div>
                }
                @if (hasMapError()) {
                  <p class="map__error dsh-caption" role="status">Não foi possível carregar o mapa. A lista ao lado continua disponível.</p>
                }
              </div>
            }

            <div class="list">
              <div class="chips" role="group" aria-label="Filtrar por UF">
                <button type="button" class="dsh-chip" [attr.aria-pressed]="selectedUf() === null" (click)="selectedUf.set(null)">Todas</button>
                @for (uf of data.ufs; track uf.uf) {
                  <button type="button" class="dsh-chip" [attr.aria-pressed]="selectedUf() === uf.uf" (click)="selectedUf.set(uf.uf)">{{ uf.uf }} {{ uf.share | dshPercent: 0 }}</button>
                }
              </div>
              <label class="search">
                <span class="dsh-sr-only">Buscar cidade</span>
                <input type="search" class="dsh-input" placeholder="Buscar cidade" [value]="query()" (input)="onQuery($event)" />
              </label>

              <ol class="rows" [attr.aria-label]="'Cidades por faturamento'">
                @for (city of topCities(); track key(city)) {
                  <li>
                    <button
                      type="button"
                      class="row"
                      [class.is-active]="activeKey() === key(city)"
                      [attr.data-city-key]="key(city)"
                      (mouseenter)="activeKey.set(key(city))"
                      (mouseleave)="activeKey.set(null)"
                      (focus)="activeKey.set(key(city))"
                      (blur)="activeKey.set(null)"
                      (click)="focusCity(city)"
                    >
                      <span class="row__pos dsh-num">{{ city.rank }}</span>
                      <span class="row__main">
                        <span class="row__line">
                          <span class="row__name">{{ city.city }} <span class="dsh-muted">{{ city.uf }}</span></span>
                          <span class="row__value dsh-num">{{ city.revenue | dshCompactMoney }}</span>
                        </span>
                        <span class="row__meta dsh-caption">{{ city.orders | dshInt }} ped. · {{ city.share | dshPercent }}</span>
                        <span class="row__bar" aria-hidden="true"><span class="row__fill" [style.width.%]="sharePct(city)"></span></span>
                      </span>
                    </button>
                  </li>
                } @empty {
                  <li class="empty">
                    <p class="dsh-muted">Nenhuma cidade para o filtro atual.</p>
                    <button type="button" class="dsh-btn is-small" (click)="clearFilters()">Limpar filtros</button>
                  </li>
                }
              </ol>

              @if (filtered().length > topCities().length) {
                <button type="button" class="dsh-btn is-small see-all" (click)="openAll()">
                  Ver todas as cidades ({{ data.items.length | dshInt }})
                </button>
              }

              <p class="foot dsh-caption">
                {{ data.totals.cities | dshInt }} cidades em {{ data.totals.ufs | dshInt }} UFs
                @if (data.topCity; as top) {
                  · maior praça: {{ top.city }} ({{ top.share | dshPercent: 0 }})
                }
                @if (data.totals.withoutCoords > 0) {
                  · {{ data.totals.withoutCoords | dshInt }} sem localização
                }
              </p>
            </div>
          </div>

          @if (isAllOpen()) {
            <app-dsh-modal title="Todas as cidades" size="lg" (closed)="isAllOpen.set(false)">
              <label class="search">
                <span class="dsh-sr-only">Buscar cidade</span>
                <input type="search" class="dsh-input" placeholder="Buscar cidade" [value]="allQuery()" (input)="onAllQuery($event)" />
              </label>
              <div class="all-table-wrap">
                <table class="all-table">
                  <thead>
                    <tr>
                      <th scope="col" class="num">#</th>
                      <th scope="col">Cidade</th>
                      <th scope="col">UF</th>
                      <th scope="col" class="num">Faturamento</th>
                      <th scope="col" class="num">Pedidos</th>
                      <th scope="col" class="num">Participação</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (city of allPageRows(); track key(city)) {
                      <tr>
                        <td class="num dsh-num" data-label="#">{{ city.rank }}</td>
                        <td data-label="Cidade">{{ city.city }}</td>
                        <td data-label="UF">{{ city.uf }}</td>
                        <td class="num dsh-num" data-label="Faturamento">{{ city.revenue | dshCompactMoney }}</td>
                        <td class="num dsh-num" data-label="Pedidos">{{ city.orders | dshInt }}</td>
                        <td class="num dsh-num" data-label="Participação">{{ city.share | dshPercent }}</td>
                      </tr>
                    } @empty {
                      <tr><td colspan="6" class="dsh-muted">Nenhuma cidade para a busca.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
              <nav class="all-pager" aria-label="Paginação das cidades">
                <span class="dsh-caption">
                  {{ allRange().from | dshInt }}–{{ allRange().to | dshInt }} de {{ allRange().total | dshInt }}
                </span>
                <div class="all-pager__buttons">
                  <button type="button" class="dsh-btn is-small" [disabled]="allPage() <= 1" (click)="goAllPage(allPage() - 1)" aria-label="Página anterior">‹</button>
                  @for (p of allPageButtons(); track $index) {
                    @if (p === null) {
                      <span class="all-pager__gap" aria-hidden="true">…</span>
                    } @else {
                      <button type="button" class="dsh-btn is-small" [class.is-active]="p === allPage()" [attr.aria-current]="p === allPage() ? 'page' : null" (click)="goAllPage(p)">{{ p }}</button>
                    }
                  }
                  <button type="button" class="dsh-btn is-small" [disabled]="allPage() >= allTotalPages()" (click)="goAllPage(allPage() + 1)" aria-label="Próxima página">›</button>
                </div>
              </nav>
            </app-dsh-modal>
          }
        }
      } @else if (block().isLoading) {
        <div class="skeleton" aria-busy="true" aria-label="Carregando mapa">
          <span class="skeleton-box dsh-skel is-block map-skel"></span>
          <div class="skeleton__list">
            <span class="skeleton-box dsh-skel is-row"></span>
            <span class="skeleton-box dsh-skel is-row"></span>
            <span class="skeleton-box dsh-skel is-row"></span>
          </div>
        </div>
      }
    </article>
  `,
})
export class CityMapComponent {
  protected readonly heatLegend = [...HEAT_TIERS].reverse();
  private readonly zone = inject(NgZone);
  private readonly document = inject(DOCUMENT);
  private readonly viewport = inject(DashboardViewportService);

  readonly block = input.required<BlockState<CitiesData>>();
  readonly retry = output<void>();

  protected readonly help = DASHBOARD_HELP;
  protected readonly key = cityKey;
  protected readonly selectedUf = signal<string | null>(null);
  protected readonly query = signal('');
  protected readonly activeKey = signal<string | null>(null);
  protected readonly isMapShown = signal(!this.viewport.isCompact());
  protected readonly isCompact = this.viewport.isCompact;
  protected readonly isMapLoading = signal(false);
  protected readonly hasMapError = signal(false);

  protected readonly filtered = computed(() => filterCities(this.block().data?.items ?? [], this.selectedUf(), this.query()));
  protected readonly topCities = computed(() => this.filtered().slice(0, TOP_CITIES));

  // ---- modal "Ver todas": todas as cidades (sem filtro de UF), busca por nome e paginação no cliente
  protected readonly isAllOpen = signal(false);
  protected readonly allQuery = signal('');
  protected readonly allPage = signal(1);
  private readonly allFiltered = computed(() => {
    const needle = normalizeText(this.allQuery().trim());
    const items = this.block().data?.items ?? [];
    return needle ? items.filter((c) => normalizeText(c.city).includes(needle)) : items;
  });
  protected readonly allTotalPages = computed(() => Math.max(1, Math.ceil(this.allFiltered().length / ALL_CITIES_PAGE_SIZE)));
  protected readonly allPageRows = computed(() => {
    const start = (Math.min(this.allPage(), this.allTotalPages()) - 1) * ALL_CITIES_PAGE_SIZE;
    return this.allFiltered().slice(start, start + ALL_CITIES_PAGE_SIZE);
  });
  protected readonly allRange = computed(() => {
    const total = this.allFiltered().length;
    const from = total === 0 ? 0 : (this.allPage() - 1) * ALL_CITIES_PAGE_SIZE + 1;
    return { from, to: Math.min(total, from + ALL_CITIES_PAGE_SIZE - 1), total };
  });
  /** Números de página: primeira, última e uma janela de 5 ao redor da atual (null = reticências). */
  protected readonly allPageButtons = computed<(number | null)[]>(() => {
    return buildPageButtons(this.allPage(), this.allTotalPages());
  });

  private readonly maxRevenue = computed(() => this.filtered().reduce((acc, c) => Math.max(acc, c.revenue), 0));
  private readonly topShare = computed(() => this.block().data?.items.reduce((acc, c) => Math.max(acc, c.share), 0) ?? 0);

  private readonly mapEl = viewChild<ElementRef<HTMLElement>>('mapEl');
  private readonly mapWrap = viewChild<ElementRef<HTMLElement>>('mapWrap');

  private leaflet: LeafletApi | null = null;
  private map: Leaflet.Map | null = null;
  private layer: Leaflet.LayerGroup | null = null;
  private readonly markers = new Map<string, Leaflet.CircleMarker>();
  private isDestroyed = false;

  constructor() {
    // Cria o mapa quando o contêiner existe (visível) e há dados; desmonta quando o contêiner some.
    effect(() => {
      const el = this.mapEl()?.nativeElement ?? null;
      const hasData = this.block().data !== null;
      untracked(() => {
        if (el && hasData && !this.map) void this.createMap(el);
        if (!el && this.map) this.destroyMap();
      });
    });
    // Redesenha as bolhas quando muda o filtro/dados.
    effect(() => {
      const items = this.filtered();
      untracked(() => this.drawBubbles(items));
    });
    // Destaca a bolha da linha ativa.
    effect(() => {
      const active = this.activeKey();
      untracked(() => this.highlight(active));
    });
    inject(DestroyRef).onDestroy(() => {
      this.isDestroyed = true;
      this.destroyMap();
    });
  }

  protected sharePct(city: CityItem): number {
    const top = this.topShare();
    return top > 0 ? (city.share / top) * FULL : 0;
  }

  protected openAll(): void {
    this.allQuery.set('');
    this.allPage.set(1);
    this.isAllOpen.set(true);
  }

  protected onAllQuery(event: Event): void {
    this.allQuery.set((event.target as HTMLInputElement).value);
    this.allPage.set(1);
  }

  protected goAllPage(page: number): void {
    if (page >= 1 && page <= this.allTotalPages()) this.allPage.set(page);
  }

  protected clearFilters(): void {
    this.selectedUf.set(null);
    this.query.set('');
  }

  protected onQuery(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
  }

  protected focusCity(city: CityItem): void {
    this.activeKey.set(cityKey(city));
    if (hasCoordinates(city) && this.map) {
      this.map.flyTo([city.lat, city.lng], Math.max(this.map.getZoom(), 8));
    }
  }

  protected recenter(): void {
    this.fitToBubbles();
  }

  protected toggleFullscreen(): void {
    const wrap = this.mapWrap()?.nativeElement;
    if (!wrap) return;
    if (this.document.fullscreenElement) {
      void this.document.exitFullscreen();
    } else if (wrap.requestFullscreen) {
      void wrap.requestFullscreen().then(() => this.map?.invalidateSize());
    }
  }

  private async createMap(el: HTMLElement): Promise<void> {
    this.isMapLoading.set(true);
    this.hasMapError.set(false);
    try {
      const L = await loadLeaflet();
      if (this.isDestroyed || this.mapEl()?.nativeElement !== el || this.map) return;
      this.leaflet = L;
      this.zone.runOutsideAngular(() => {
        const map = L.map(el, { zoomControl: true, keyboard: false, scrollWheelZoom: true, attributionControl: true });
        L.tileLayer(MAP_TILE_URL, { attribution: MAP_ATTRIBUTION, className: MAP_TILE_CLASS, maxZoom: MAP_MAX_ZOOM }).addTo(map);
        this.map = map;
        this.layer = L.layerGroup().addTo(map);
        map.setView(MAP_DEFAULT_CENTER, MAP_DEFAULT_ZOOM);
        // O mapa é aria-hidden: controles não podem receber foco por teclado.
        el.querySelectorAll('a').forEach((a) => a.setAttribute('tabindex', '-1'));
      });
      this.drawBubbles(this.filtered());
    } catch {
      this.hasMapError.set(true);
    } finally {
      this.isMapLoading.set(false);
    }
  }

  private destroyMap(): void {
    this.map?.remove();
    this.map = null;
    this.layer = null;
    this.markers.clear();
  }

  private drawBubbles(items: CityItem[]): void {
    const L = this.leaflet;
    if (!L || !this.map || !this.layer) return;
    const layer = this.layer;
    const palette = HEAT_TIERS.map((tier) => this.cssColor(tier.token));
    this.zone.runOutsideAngular(() => {
      layer.clearLayers();
      this.markers.clear();
      const max = this.maxRevenue();
      const located = items.filter(hasCoordinates);
      const rankOf = new Map([...located].sort((x, y) => y.revenue - x.revenue).map((c, i) => [cityKey(c), i]));
      located.forEach((city) => {
        const color = palette[heatTier(rankOf.get(cityKey(city)) ?? located.length, located.length)];
        const marker = L.circleMarker([city.lat, city.lng], {
          radius: bubbleRadius(city.revenue, max),
          color,
          weight: BASE_WEIGHT,
          fillColor: color,
          fillOpacity: 0.7,
        });
        marker.bindTooltip(`${city.city} ${city.uf} · ${formatCompactMoney(city.revenue)}`);
        marker.on('mouseover', () => this.zone.run(() => this.activeKey.set(cityKey(city))));
        marker.on('mouseout', () => this.zone.run(() => this.activeKey.set(null)));
        marker.on('click', () => this.zone.run(() => this.scrollToRow(cityKey(city))));
        marker.addTo(layer);
        this.markers.set(cityKey(city), marker);
      });
      this.fitToBubbles();
    });
  }

  private fitToBubbles(): void {
    const L = this.leaflet;
    if (!L || !this.map) return;
    const points = Array.from(this.markers.values()).map((m) => m.getLatLng());
    if (points.length === 0) {
      this.map.setView(MAP_DEFAULT_CENTER, MAP_DEFAULT_ZOOM);
      return;
    }
    this.map.fitBounds(L.latLngBounds(points), { padding: [MAP_FIT_PADDING_PX, MAP_FIT_PADDING_PX], maxZoom: 9 });
  }

  private highlight(active: string | null): void {
    this.markers.forEach((marker, key) => {
      const isActive = key === active;
      marker.setStyle({ weight: isActive ? HIGHLIGHT_WEIGHT : BASE_WEIGHT, fillOpacity: isActive ? 0.9 : 0.7 });
      if (isActive) marker.bringToFront();
    });
  }

  private scrollToRow(key: string): void {
    this.activeKey.set(key);
    this.document.querySelector<HTMLElement>(`[data-city-key="${CSS.escape(key)}"]`)?.scrollIntoView({ block: 'nearest' });
  }

  private cssColor(token: string): string {
    const value = getComputedStyle(this.document.documentElement).getPropertyValue(token).trim();
    return value || FALLBACK_COLOR;
  }
}
