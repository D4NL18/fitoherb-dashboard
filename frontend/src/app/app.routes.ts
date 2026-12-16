import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
  {
    path: 'dashboard',
    loadComponent: () =>
      import('./features/dashboard/pages/dashboard-page.component').then((m) => m.DashboardPageComponent),
  },
  {
    path: 'pricing',
    loadComponent: () =>
      import('./features/pricing/pages/pricing-page/pricing-page.component').then(
        (m) => m.PricingPageComponent
      ),
  },
  {
    path: 'inventory',
    loadComponent: () =>
      import('./features/inventory/pages/inventory-page/inventory-page.component').then(
        (m) => m.InventoryPageComponent
      ),
  },
  {
    path: 'analytics',
    loadChildren: () => import('./features/analytics/analytics.routes').then((m) => m.ANALYTICS_ROUTES),
  },
  {
    path: 'tendencia-vendas',
    loadComponent: () =>
      import('./features/sales-trend/pages/sales-trend-page/sales-trend-page.component').then(
        (m) => m.SalesTrendPageComponent
      ),
  },
  {
    path: 'financeiro',
    loadComponent: () =>
      import('./features/finance/pages/finance-page/finance-page.component').then(
        (m) => m.FinancePageComponent
      ),
  },
  { path: '**', redirectTo: 'dashboard' }
];
