/**
 * Modal "Pedidos por pessoa" do período filtrado: pedidos e valor por papel (digitação, vendedor, separação,
 * conferência, embalagem). Aberto pelo cartão Pedidos; os dados vêm de `GET /orders/people`.
 */
import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';
import { BlockState, DashboardReference, PeopleData, PeopleRole } from '../../models/dashboard.models';
import { DshIntPipe } from '../../pipes/dashboard-format.pipes';
import { formatDayMonth } from '../../utils/dashboard-dates';
import { BlockErrorComponent } from '../block-error/block-error.component';
import { ModalShellComponent } from '../modal-shell/modal-shell.component';

@Component({
  selector: 'app-dsh-orders-people-modal',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ModalShellComponent, BlockErrorComponent, DshIntPipe],
  styleUrl: './orders-people-modal.component.scss',
  template: `
    <app-dsh-modal title="Pedidos por pessoa" size="lg" (closed)="closed.emit()">
      @if (rangeLabel(); as label) {
        <p class="dsh-caption">{{ label }} · inclui pedidos ainda em andamento (ainda sem nota); por isso o total pode ser maior que o do cartão.</p>
      }

      @if (block().error; as error) {
        <app-dsh-block-error [error]="error" [staleAt]="block().data ? block().updatedAt : null" [isRetrying]="block().isLoading" (retry)="retry.emit()" />
      }

      @if (block().data; as data) {
        <div class="roles">
          @for (role of data.roles; track role.role) {
            <section class="role">
              <header class="role__head">
                <h4>{{ role.label }}</h4>
                <span class="role__total">{{ roleOrders(role) | dshInt }} pedidos · {{ role.people.length }} {{ role.people.length === 1 ? 'pessoa' : 'pessoas' }}</span>
              </header>
              <div class="role__cols" aria-hidden="true"><span>Nome</span><span>Pedidos</span></div>
              <ul>
                @for (person of role.people; track person.name) {
                  <li>
                    <span class="role__name" [title]="person.name">{{ person.name }}</span>
                    <span class="dsh-num role__orders">{{ person.orders | dshInt }}</span>
                  </li>
                }
              </ul>
            </section>
          } @empty {
            <p class="dsh-muted">Sem pedidos no período.</p>
          }
        </div>
      } @else if (block().isLoading) {
        <p class="dsh-muted" role="status">Carregando pedidos por pessoa…</p>
      }
    </app-dsh-modal>
  `,
})
export class OrdersPeopleModalComponent {
  readonly block = input.required<BlockState<PeopleData>>();
  readonly reference = input<DashboardReference | null>(null);
  readonly retry = output<void>();
  readonly closed = output<void>();

  protected readonly rangeLabel = computed(() => {
    const ref = this.reference();
    if (!ref) return null;
    return ref.start === ref.end ? `Pedidos de ${formatDayMonth(ref.start)}` : `Pedidos de ${formatDayMonth(ref.start)} a ${formatDayMonth(ref.end)}`;
  });

  protected roleOrders(role: PeopleRole): number {
    return role.people.reduce((sum, p) => sum + p.orders, 0);
  }
}
