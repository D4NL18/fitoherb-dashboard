import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { AccessDeniedService } from '../access-denied.service';

/** Tela "Sem acesso a este serviço" (P-201): nenhum dado de negócio, só o caminho de volta ao hub. */
@Component({
  selector: 'app-access-denied',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './access-denied.component.html',
  styleUrls: ['./access-denied.component.scss'],
})
export class AccessDeniedComponent {
  protected readonly hubUrl = inject(AccessDeniedService).hubUrl;
}
