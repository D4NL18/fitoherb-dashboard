import { HttpErrorResponse, HttpInterceptorFn, HttpStatusCode } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { AccessDeniedService } from './access-denied.service';
import { HttpCacheService } from '../http/http-cache.service';
import {
  DEFAULT_LOGIN_URL,
  WINDOW_NAVIGATOR,
  buildLoginRedirect,
  isAuthErrorBody,
  safeExternalUrl,
} from './auth-session';

/** Contrato auth-hub §5 (S-06): o servidor recusa escrita com cookie sem este cabeçalho (403 AUT-004). */
const CSRF_HEADER = 'X-Requested-With';
const CSRF_HEADER_VALUE = 'XMLHttpRequest';

let redirectStarted = false;

/** Só para testes: libera um novo redirect depois de um 401. */
export function resetAuthRedirectForTesting(): void {
  redirectStarted = false;
}

/**
 * Sessão do hub (ADR-012): envia o cookie `fh_access` em toda chamada (`withCredentials`) e o cabeçalho
 * `X-Requested-With: XMLHttpRequest` exigido nas escritas com cookie.
 * 401 → login do hub com `voltar` = URL atual, na mesma aba (uma vez só, mesmo com chamadas paralelas).
 * 403 de autenticação (AUT-002) → tela "Sem acesso a este serviço". Demais erros seguem para quem chamou.
 */
export const authInterceptor: HttpInterceptorFn = (request, next) => {
  const navigator = inject(WINDOW_NAVIGATOR);
  const accessDenied = inject(AccessDeniedService);
  const httpCache = inject(HttpCacheService);

  return next(request.clone({ withCredentials: true, setHeaders: { [CSRF_HEADER]: CSRF_HEADER_VALUE } })).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse) {
        if (error.status === HttpStatusCode.Unauthorized && !redirectStarted) {
          redirectStarted = true;
          httpCache.clearAll();
          const body = isAuthErrorBody(error.error) ? error.error : null;
          const loginUrl = safeExternalUrl(body?.loginUrl, DEFAULT_LOGIN_URL);
          navigator.assign(buildLoginRedirect(loginUrl, navigator.currentHref()));
        } else if (error.status === HttpStatusCode.Forbidden && isAuthErrorBody(error.error) && error.error.code === 'AUT-002') {
          accessDenied.deny(error.error.hubUrl);
        }
      }
      return throwError(() => error);
    })
  );
};
