import { Component, inject } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { NavbarComponent } from './core/layout/navbar/navbar.component';
import { AccessDeniedComponent } from './core/auth/access-denied/access-denied.component';
import { AccessDeniedService } from './core/auth/access-denied.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, NavbarComponent, AccessDeniedComponent],
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent {
  /** Cargo sem permissão (403 AUT-002): a tela inteira vira "Sem acesso", sem nenhum dado de negócio. */
  protected readonly accessDenied = inject(AccessDeniedService).denied;
}
