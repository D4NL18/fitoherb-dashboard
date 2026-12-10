/**
 * Sparkline SVG de 32 px de altura (Design Plan §3.7). Não renderiza nada com menos de 2 pontos.
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { sparklinePoints } from '../../utils/chart-geometry';

const SPARK_WIDTH = 120;
const SPARK_HEIGHT = 32;
const SPARK_PADDING = 3;

@Component({
  selector: 'app-dsh-sparkline',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: [':host { display: block; color: var(--color-primary); } svg { display: block; width: 100%; height: 32px; }'],
  template: `
    @if (points(); as pts) {
      <svg [attr.viewBox]="'0 0 ' + width + ' ' + height" preserveAspectRatio="none" role="img" [attr.aria-label]="label()">
        <title>{{ label() }}</title>
        <polyline [attr.points]="pts" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"></polyline>
      </svg>
    }
  `,
})
export class SparklineComponent {
  readonly values = input.required<(number | null)[]>();
  readonly label = input('Tendência do período');

  protected readonly width = SPARK_WIDTH;
  protected readonly height = SPARK_HEIGHT;
  protected readonly points = computed(() => sparklinePoints(this.values(), SPARK_WIDTH, SPARK_HEIGHT, SPARK_PADDING) || null);
}
