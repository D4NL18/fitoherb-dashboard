/**
 * Seções diferidas Quem vende, Onde vende e Curva ABC. Cada uma ativa o carregamento do store apenas quando
 * entra na viewport (`@defer (on viewport)` na página) e compõe os componentes de apresentação.
 */
import { ChangeDetectionStrategy, Component, OnInit, computed, inject } from '@angular/core';
import { DashboardStore } from '../../store/dashboard.store';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { lastYearLabel } from '../../utils/delta';
import { AbcTableComponent } from '../abc-table/abc-table.component';
import { CityMapComponent } from '../city-map/city-map.component';
import { RankingCardComponent } from '../ranking-card/ranking-card.component';

@Component({
  selector: 'app-dsh-who-section',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RankingCardComponent],
  template: `
    <section class="dsh-section" aria-labelledby="dsh-who-heading">
      <div class="dsh-section__head"><h2 id="dsh-who-heading" class="dsh-section__title">Quem vende</h2></div>
      <div class="dsh-grid">
        <div class="dsh-span-6">
          <app-dsh-ranking-card title="Ranking de vendedores" titleId="dsh-rank-seller" [block]="store.sellers()" [yoyLabel]="yoyLabel()" (retry)="store.loadRankings('SELLER')" />
        </div>
        <div class="dsh-span-6">
          <app-dsh-ranking-card title="Ranking de fornecedores" titleId="dsh-rank-supplier" [block]="store.suppliers()" [yoyLabel]="yoyLabel()" (retry)="store.loadRankings('SUPPLIER')" />
        </div>
      </div>
    </section>
  `,
})
export class WhoSectionComponent implements OnInit {
  protected readonly store = inject(DashboardStore);
  protected readonly help = DASHBOARD_HELP;
  protected readonly yoyLabel = computed(() => lastYearLabel(this.store.overview().data?.kpis.revenue.lastYear ?? null));

  ngOnInit(): void {
    this.store.activateSection('who');
  }
}

@Component({
  selector: 'app-dsh-where-section',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [CityMapComponent],
  template: `
    <section class="dsh-section" aria-labelledby="dsh-where-heading">
      <div class="dsh-section__head"><h2 id="dsh-where-heading" class="dsh-section__title">Onde vende</h2></div>
      <app-dsh-city-map [block]="store.cities()" (retry)="store.loadCities()" />
    </section>
  `,
})
export class WhereSectionComponent implements OnInit {
  protected readonly store = inject(DashboardStore);

  ngOnInit(): void {
    this.store.activateSection('where');
  }
}

@Component({
  selector: 'app-dsh-abc-section',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [AbcTableComponent],
  template: `
    <section class="dsh-section" aria-labelledby="dsh-abc-heading">
      <div class="dsh-section__head">
        <h2 id="dsh-abc-heading" class="dsh-section__title">Curva ABC</h2>
        <span class="dsh-section__hint">A até 80% · B até 95% · C restante</span>
      </div>
      <div class="dsh-grid">
        <div class="dsh-span-6">
          <app-dsh-abc-table
            title="Produtos"
            titleId="dsh-abc-products"
            [help]="help.abc"
            [state]="store.abcProducts()"
            [hasMore]="store.hasMoreAbc('products')"
            (queryChange)="store.setAbcQuery('products', $event)"
            (loadMore)="store.loadAbc('products', false)"
            (retry)="store.loadAbc('products', true)"
          />
        </div>
        <div class="dsh-span-6">
          <app-dsh-abc-table
            title="Clientes"
            titleId="dsh-abc-customers"
            [help]="help.abc"
            [state]="store.abcCustomers()"
            [hasMore]="store.hasMoreAbc('customers')"
            (queryChange)="store.setAbcQuery('customers', $event)"
            (loadMore)="store.loadAbc('customers', false)"
            (retry)="store.loadAbc('customers', true)"
          />
        </div>
      </div>
    </section>
  `,
})
export class AbcSectionComponent implements OnInit {
  protected readonly store = inject(DashboardStore);
  protected readonly help = DASHBOARD_HELP;

  ngOnInit(): void {
    this.store.activateSection('abc');
  }
}
