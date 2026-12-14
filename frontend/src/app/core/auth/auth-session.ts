/**
 * Sessão do Hub Fitoherb no SPA (ADR-012; P-202, P-208). O token vive só no cookie HttpOnly `fh_access`:
 * o SPA nunca lê, grava nem guarda token. Ele só envia o cookie e reage a 401/403 do servidor.
 */
import { InjectionToken } from '@angular/core';

/** Login do site usado quando o servidor não informar um `loginUrl` válido (contrato auth-hub §6). */
export const DEFAULT_LOGIN_URL = 'https://fitoherb.com.br/login';
export const DEFAULT_HUB_URL = 'https://fitoherb.com.br/admin';
const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1']);

/** Corpo de erro da autenticação devolvido pelo middleware (AUT-001 / AUT-002). */
export interface AuthErrorBody {
  readonly error: string;
  readonly code: string;
  readonly loginUrl?: string;
  readonly hubUrl?: string;
}

/** Navegação da janela (injetável para testes). */
export interface WindowNavigator {
  currentHref(): string;
  assign(url: string): void;
}

export const WINDOW_NAVIGATOR = new InjectionToken<WindowNavigator>('WINDOW_NAVIGATOR', {
  providedIn: 'root',
  factory: () => ({
    currentHref: () => window.location.href,
    assign: (url: string) => window.location.assign(url),
  }),
});

/** Aceita só `https:` (ou `http:` em localhost) e sem userinfo; senão cai no padrão. */
export function safeExternalUrl(candidate: unknown, fallback: string): string {
  if (typeof candidate !== 'string' || candidate.length === 0) {
    return fallback;
  }
  try {
    const url = new URL(candidate);
    const isLocalHttp = url.protocol === 'http:' && LOCAL_HOSTS.has(url.hostname);
    if ((url.protocol !== 'https:' && !isLocalHttp) || url.username || url.password) {
      return fallback;
    }
    return url.toString();
  } catch {
    return fallback;
  }
}

/** `{AUTH_LOGIN_URL}?voltar=<encodeURIComponent(URL atual)>`, sempre na mesma aba (seção 3.1 do plano). */
export function buildLoginRedirect(loginUrl: string, currentHref: string): string {
  const separator = loginUrl.includes('?') ? '&' : '?';
  return `${loginUrl}${separator}voltar=${encodeURIComponent(currentHref)}`;
}

export function isAuthErrorBody(body: unknown): body is AuthErrorBody {
  return typeof body === 'object' && body !== null && typeof (body as AuthErrorBody).code === 'string';
}
