/**
 * Specs de roteamento do dashboard: tela inicial, redirecionamentos de '' e '**' e carga lazy do componente.
 */
import { routes } from '../../app.routes';
import { DashboardPageComponent } from './pages/dashboard-page.component';

describe('rotas do Dashboard', () => {
  it("'' e '**' redirecionam para dashboard", () => {
    expect(routes.find((r) => r.path === '')?.redirectTo).toBe('dashboard');
    expect(routes.find((r) => r.path === '**')?.redirectTo).toBe('dashboard');
  });

  it('a rota /dashboard é carregada sob demanda', async () => {
    const route = routes.find((r) => r.path === 'dashboard');
    expect(route?.component).toBeUndefined();
    expect(await (route?.loadComponent as () => Promise<unknown>)()).toBe(DashboardPageComponent);
  });
});
