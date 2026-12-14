import { Injectable, signal } from '@angular/core';
import { DEFAULT_HUB_URL, safeExternalUrl } from './auth-session';

/** Estado "Sem acesso a este serviço" (P-201): cargo sem permissão recebe 403 e o SPA troca a tela inteira. */
@Injectable({ providedIn: 'root' })
export class AccessDeniedService {
  private readonly deniedState = signal(false);
  private readonly hubUrlState = signal(DEFAULT_HUB_URL);

  readonly denied = this.deniedState.asReadonly();
  readonly hubUrl = this.hubUrlState.asReadonly();

  deny(hubUrl: unknown): void {
    this.hubUrlState.set(safeExternalUrl(hubUrl, DEFAULT_HUB_URL));
    this.deniedState.set(true);
  }
}
