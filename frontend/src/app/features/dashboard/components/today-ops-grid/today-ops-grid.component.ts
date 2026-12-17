/**
 * Cartões operacionais do dia (P-189): NF-e emitidas, pedidos em aberto (com chips por etapa e modal), ticket médio e
 * clientes atendidos. Grade 2×2 (4×1 entre 1024 e 1279 px; 1 coluna em celular estreito). Só "Pedidos em aberto"
 * tem ⓘ e abre detalhes (com seta); os demais são autoexplicativos. Ícones tonais sem roxo (filtro Anti-IA).
 */
import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { BlockState, OpenOrderItem, OpenOrderStageCount, OpenOrdersData, TodayInvoices, TodayOpenOrders } from '../../models/dashboard.models';
import { DshIntPipe, DshMoneyPipe } from '../../pipes/dashboard-format.pipes';
import { DASHBOARD_HELP } from '../../utils/dashboard-help-copy';
import { InfoHelpComponent } from '../../../../shared/components/info-help/info-help.component';
import { ModalShellComponent } from '../modal-shell/modal-shell.component';

const ANALYSIS_STAGE = 'ANALISE';

@Component({
  selector: 'app-dsh-today-ops-grid',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DshMoneyPipe, DshIntPipe, InfoHelpComponent, ModalShellComponent],
  styleUrl: './today-ops-grid.component.scss',
  template: `
    <div class="ops">
      <article class="dsh-card" aria-labelledby="dsh-ops-nfe">
        <header class="dsh-card__head">
          <h3 id="dsh-ops-nfe" class="dsh-card__title">
            <span class="dsh-icon-tile" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="9" y1="13" x2="15" y2="13"></line><line x1="9" y1="17" x2="15" y2="17"></line></svg>
            </span>
            NF-e emitidas
          </h3>
        </header>
        <p class="dsh-value dsh-value--lg">{{ invoices().count | dshInt }}</p>
        <p class="dsh-caption">Faturado: {{ invoices().invoicedValue | dshMoney }}</p>
      </article>

      <article class="dsh-card is-clickable" aria-labelledby="dsh-ops-open">
        <header class="dsh-card__head">
          <h3 id="dsh-ops-open" class="dsh-card__title">
            <span class="dsh-icon-tile is-warning" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"></path><rect x="8" y="2" width="8" height="4" rx="1"></rect></svg>
            </span>
            Pedidos em aberto
            <span class="dsh-card__above"><app-info-help topicLabel="Pedidos em aberto" [content]="help.openOrders" size="xs" preferredAlign="start" /></span>
          </h3>
          <span class="dsh-card__chevron" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"></polyline></svg>
          </span>
        </header>
        <p class="dsh-value dsh-value--lg">{{ openOrders().count | dshInt }}</p>
        <p class="dsh-caption">{{ openOrders().value | dshMoney }} a faturar</p>
        @if (openOrders().byStage.length > 0) {
          <ul class="chips">
            @for (stage of openOrders().byStage; track stage.stage) {
              <li class="chip" [class.is-attention]="isAnalysis(stage)">{{ stage.count | dshInt }} {{ stage.label }}</li>
            }
          </ul>
        }
        <button type="button" class="dsh-card__hit" aria-label="Ver pedidos em aberto por etapa" (click)="openOrdersModal()"></button>
      </article>

      <article class="dsh-card" aria-labelledby="dsh-ops-ticket">
        <header class="dsh-card__head">
          <h3 id="dsh-ops-ticket" class="dsh-card__title">
            <span class="dsh-icon-tile is-info" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L2 12V2h10l8.6 8.6a2 2 0 0 1 0 2.8z"></path><line x1="7" y1="7" x2="7.01" y2="7"></line></svg>
            </span>
            Ticket médio
          </h3>
        </header>
        <p class="dsh-value dsh-value--lg">{{ avgTicket() | dshMoney }}</p>
        <p class="dsh-caption">por NF-e</p>
      </article>

      <article class="dsh-card" aria-labelledby="dsh-ops-customers">
        <header class="dsh-card__head">
          <h3 id="dsh-ops-customers" class="dsh-card__title">
            <span class="dsh-icon-tile is-success" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>
            </span>
            Clientes atendidos
          </h3>
        </header>
        <p class="dsh-value dsh-value--lg">{{ customersServed() | dshInt }}</p>
        <p class="dsh-caption">atendidos hoje</p>
      </article>
    </div>

    @if (isOrdersOpen()) {
      <app-dsh-modal title="Pedidos em aberto" size="lg" (closed)="closeOrders()">
        <p class="dsh-caption">{{ openOrders().count | dshInt }} pedidos · {{ openOrders().value | dshMoney }} a faturar</p>
          <table class="dsh-table stage-table">
            <caption class="dsh-sr-only">Pedidos de hoje que ainda não viraram nota, por etapa; escolha uma etapa para ver os pedidos</caption>
            <thead><tr><th scope="col">Etapa</th><th scope="col" class="is-right">Pedidos</th><th scope="col" class="is-right">Valor</th></tr></thead>
            <tbody>
              @for (stage of stages(); track stage.stage) {
                <tr class="stage-row" [class.is-selected]="selectedStage() === stage.stage">
                  <td>
                    <button type="button" class="stage-btn" [attr.aria-expanded]="selectedStage() === stage.stage" (click)="toggleStage(stage.stage)">
                      <span aria-hidden="true">{{ selectedStage() === stage.stage ? '▾' : '▸' }}</span> {{ stage.label }}
                    </button>
                  </td>
                  <td class="is-right">{{ stage.count | dshInt }}</td>
                  <td class="is-right">{{ stage.total | dshMoney }}</td>
                </tr>
                @if (selectedStage() === stage.stage) {
                  <tr class="orders-row">
                    <td colspan="3">
                      @if (details().data; as data) {
                        <div class="orders-scroll">
                          <table class="orders-table">
                            <thead><tr><th scope="col">Pedido</th><th scope="col">Cliente</th><th scope="col">Vendedor</th><th scope="col">{{ responsibleHeader(stage.stage) }}</th><th scope="col" class="is-right">Valor</th></tr></thead>
                            <tbody>
                              @for (order of ordersOf(data.orders, stage.stage); track order.number) {
                                <tr>
                                  <td class="dsh-num" data-label="Pedido">{{ order.number }}</td>
                                  <td class="cell-ellipsis" data-label="Cliente" [title]="order.customer">{{ order.customer }}</td>
                                  <td data-label="Vendedor">{{ order.seller }}</td>
                                  <td [attr.data-label]="responsibleHeader(stage.stage)">{{ responsible(order) ?? '—' }}</td>
                                  <td class="is-right dsh-num" data-label="Valor">{{ order.total | dshMoney }}</td>
                                </tr>
                              }
                            </tbody>
                          </table>
                        </div>
                      } @else if (details().error) {
                        <p class="dsh-muted">Não foi possível carregar os pedidos agora.</p>
                      } @else {
                        <p class="dsh-muted">Carregando pedidos…</p>
                      }
                    </td>
                  </tr>
                }
              } @empty {
                <tr><td colspan="3" class="dsh-muted">Nenhum pedido em aberto.</td></tr>
              }
            </tbody>
          </table>
      </app-dsh-modal>
    }
  `,
})
export class TodayOpsGridComponent {
  readonly invoices = input.required<TodayInvoices>();
  readonly openOrders = input.required<TodayOpenOrders>();
  readonly avgTicket = input.required<number | null>();
  readonly customersServed = input.required<number>();
  /** Pedidos em aberto (lista) e pedidos por pessoa; carregados ao abrir o modal (ver `detailsWanted`). */
  readonly details = input.required<BlockState<OpenOrdersData>>();
  readonly detailsWanted = output<void>();

  protected readonly help = DASHBOARD_HELP;
  protected readonly isOrdersOpen = signal(false);
  protected readonly selectedStage = signal<string | null>(null);
  /** Etapas do modal: com valor quando o detalhe já chegou; senão só contagem (do relatório do dia). */
  protected readonly stages = computed(() => {
    const detail = this.details().data?.stages;
    return detail ?? this.openOrders().byStage.map((s) => ({ ...s, total: null as number | null }));
  });

  protected isAnalysis(stage: OpenOrderStageCount): boolean {
    return stage.stage === ANALYSIS_STAGE;
  }

  protected openOrdersModal(): void {
    this.isOrdersOpen.set(true);
    this.detailsWanted.emit();
  }

  protected closeOrders(): void {
    this.isOrdersOpen.set(false);
    this.selectedStage.set(null);
  }

  protected toggleStage(stage: string): void {
    this.selectedStage.set(this.selectedStage() === stage ? null : stage);
  }

  protected ordersOf(orders: OpenOrderItem[], stage: string): OpenOrderItem[] {
    return orders.filter((o) => o.stage === stage);
  }

  /** Quem responde pela etapa: separação → separador; conferência → conferente; demais → quem digitou. */
  protected responsible(order: OpenOrderItem): string | null {
    switch (order.stage) {
      case 'EM_SEPARACAO':
        return order.separator;
      case 'CONFERENCIA':
        return order.checker ?? order.separator;
      default:
        return order.operator;
    }
  }

  protected responsibleHeader(stage: string): string {
    return stage === 'EM_SEPARACAO' ? 'Separador' : stage === 'CONFERENCIA' ? 'Conferente' : 'Digitou';
  }
}
