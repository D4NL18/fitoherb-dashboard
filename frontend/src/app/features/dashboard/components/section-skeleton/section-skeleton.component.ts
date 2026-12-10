/**
 * Skeleton com a geometria final de um cartão (Design System §6.2: proibido spinner isolado).
 * Usado como `@placeholder` dos blocos diferidos e como estado de carregamento inicial dos blocos.
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

@Component({
  selector: 'app-dsh-skeleton',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: [':host { display: block; } .card { min-height: var(--dsh-skel-height, 120px); } .lines { display: flex; flex-direction: column; gap: var(--space-3); }'],
  template: `
    <div class="dsh-card card" role="status" aria-busy="true">
      <span class="dsh-sr-only">{{ label() }}</span>
      <div class="lines" aria-hidden="true">
        <span class="skeleton-box dsh-skel is-title"></span>
        <span class="skeleton-box dsh-skel is-value"></span>
        @for (n of lineList(); track n) {
          <span class="skeleton-box dsh-skel is-bar"></span>
        }
      </div>
    </div>
  `,
})
export class SectionSkeletonComponent {
  readonly label = input('Carregando bloco');
  readonly lines = input(2);

  protected readonly lineList = computed(() => Array.from({ length: this.lines() }, (_, i) => i));
}
