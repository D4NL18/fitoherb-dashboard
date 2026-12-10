import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { InfoHelpComponent } from '../../../../../../shared/components/info-help/info-help.component';
import {
  CannibalizationKpis,
  TopCategoryHighlight,
} from '../../../../models/cannibalization.model';
import {
  PtDecimalPipe,
  SignedBrlPipe,
  SignedPercentPipe,
} from '../../../../pipes/pt-br-format.pipes';
import { CANNIBALIZATION_HELP_COPY } from '../../../../utils/cannibalization-help-copy';

@Component({
  selector: 'app-cannibalization-kpi-strip',
  standalone: true,
  imports: [PtDecimalPipe, SignedBrlPipe, SignedPercentPipe, InfoHelpComponent],
  templateUrl: './cannibalization-kpi-strip.component.html',
  styleUrl: './cannibalization-kpi-strip.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CannibalizationKpiStripComponent {
  readonly kpis = input.required<CannibalizationKpis>();
  readonly topCategory = input<TopCategoryHighlight | null>(null);

  protected readonly helpCopy = CANNIBALIZATION_HELP_COPY;
}
