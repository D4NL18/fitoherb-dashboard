import { Injectable } from '@angular/core';
import { EMPTY, Observable, catchError, concat, finalize, of, shareReplay, tap } from 'rxjs';

export interface HttpCacheOptions {
  /** Tempo de validade em milissegundos antes de considerar o valor stale. Padrão: 5 minutos. */
  ttlMs?: number;
  /**
   * Permite persistir o payload em `localStorage` para sobreviver a F5 (SWR offline-first).
   * LGPD: NUNCA ativar para dados com PII (clientes, Churn, Curva ABC de clientes, etc.).
   * Padrão: `false` (estritamente em memória RAM).
   */
  persistNonPii?: boolean;
  /** Chave customizada no `localStorage` (usada apenas quando `persistNonPii === true`). */
  storageKey?: string;
  /** Ignora cache fresco/stale e força nova requisição à rede, atualizando o cache ao concluir. */
  forceRefresh?: boolean;
}

interface CacheEntry<T> {
  data: T;
  timestamp: number;
}

const DEFAULT_TTL_MS = 5 * 60 * 1000;
const STORAGE_PREFIX = 'fh_swr_';

/**
 * Serviço central de cache HTTP Stale-While-Revalidate (SWR) em memória RAM,
 * com deduplicação de requisições em voo (`inFlight`) e persistência opcional
 * em `localStorage` exclusivamente para dados agregados sem PII (`persistNonPii: true`).
 */
@Injectable({ providedIn: 'root' })
export class HttpCacheService {
  private readonly memory = new Map<string, CacheEntry<unknown>>();
  private readonly inFlight = new Map<string, Observable<unknown>>();
  private readonly storageKeys = new Map<string, string>();

  get<T>(
    key: string,
    fetcher: () => Observable<T>,
    options?: HttpCacheOptions,
  ): Observable<T> {
    const ttlMs = options?.ttlMs ?? DEFAULT_TTL_MS;
    const persistNonPii = options?.persistNonPii === true;
    const forceRefresh = options?.forceRefresh === true;
    const resolvedStorageKey = persistNonPii
      ? (options?.storageKey ?? `${STORAGE_PREFIX}${key}`)
      : null;

    if (resolvedStorageKey) {
      this.storageKeys.set(key, resolvedStorageKey);
    }

    if (forceRefresh) {
      return this.fetchAndStore(key, fetcher, resolvedStorageKey, true);
    }

    const now = Date.now();
    let entry = this.memory.get(key) as CacheEntry<T> | undefined;

    if (!entry && resolvedStorageKey) {
      const persisted = this.readFromStorage<T>(resolvedStorageKey);
      if (persisted) {
        this.memory.set(key, persisted);
        entry = persisted;
      }
    }

    if (entry) {
      const ageMs = now - entry.timestamp;
      if (ageMs < ttlMs) {
        return of(entry.data);
      }

      // Stale-While-Revalidate: emite o dado stale imediatamente e revalida em background.
      const revalidation$ = this.fetchAndStore(key, fetcher, resolvedStorageKey, false).pipe(
        catchError(() => EMPTY),
      );
      return concat(of(entry.data), revalidation$);
    }

    return this.fetchAndStore(key, fetcher, resolvedStorageKey, false);
  }

  /**
   * Invalida entradas exatas ou por prefixo em RAM, requisições em voo e `localStorage` (se persistidas).
   */
  invalidate(keyOrPrefix: string): void {
    for (const key of Array.from(this.memory.keys())) {
      if (key === keyOrPrefix || key.startsWith(keyOrPrefix)) {
        this.memory.delete(key);
      }
    }

    for (const key of Array.from(this.inFlight.keys())) {
      if (key === keyOrPrefix || key.startsWith(keyOrPrefix)) {
        this.inFlight.delete(key);
      }
    }

    for (const [key, sKey] of Array.from(this.storageKeys.entries())) {
      if (key === keyOrPrefix || key.startsWith(keyOrPrefix)) {
        this.removeFromStorage(sKey);
        this.storageKeys.delete(key);
      }
    }

    this.removeStorageByPrefix(`${STORAGE_PREFIX}${keyOrPrefix}`);
  }

  /**
   * Limpa todo o cache em RAM, requisições em voo e chaves SWR persistidas (ex.: em 401/logout).
   */
  clearAll(): void {
    this.memory.clear();
    this.inFlight.clear();

    for (const sKey of this.storageKeys.values()) {
      this.removeFromStorage(sKey);
    }
    this.storageKeys.clear();
    this.removeStorageByPrefix(STORAGE_PREFIX);
  }

  private fetchAndStore<T>(
    key: string,
    fetcher: () => Observable<T>,
    storageKey: string | null,
    bypassInFlight: boolean,
  ): Observable<T> {
    if (!bypassInFlight) {
      const existing = this.inFlight.get(key) as Observable<T> | undefined;
      if (existing) {
        return existing;
      }
    }

    let request$!: Observable<T>;
    request$ = fetcher().pipe(
      tap((data) => {
        const entry: CacheEntry<T> = { data, timestamp: Date.now() };
        this.memory.set(key, entry);
        if (storageKey) {
          this.writeToStorage(storageKey, entry);
        }
      }),
      finalize(() => {
        if (this.inFlight.get(key) === request$) {
          this.inFlight.delete(key);
        }
      }),
      shareReplay({ bufferSize: 1, refCount: true }),
    );

    this.inFlight.set(key, request$);
    return request$;
  }

  private readFromStorage<T>(storageKey: string): CacheEntry<T> | null {
    try {
      if (typeof localStorage === 'undefined') {
        return null;
      }
      const raw = localStorage.getItem(storageKey);
      if (!raw) {
        return null;
      }
      const parsed: unknown = JSON.parse(raw);
      if (
        typeof parsed === 'object' &&
        parsed !== null &&
        'data' in parsed &&
        'timestamp' in parsed &&
        typeof (parsed as { timestamp: unknown }).timestamp === 'number'
      ) {
        return parsed as CacheEntry<T>;
      }
      return null;
    } catch {
      return null;
    }
  }

  private writeToStorage<T>(storageKey: string, entry: CacheEntry<T>): void {
    try {
      if (typeof localStorage === 'undefined') {
        return;
      }
      localStorage.setItem(storageKey, JSON.stringify(entry));
    } catch {
      // Degrada silenciosamente para RAM em modo privado, SSR ou cota excedida.
    }
  }

  private removeFromStorage(storageKey: string): void {
    try {
      if (typeof localStorage === 'undefined') {
        return;
      }
      localStorage.removeItem(storageKey);
    } catch {
      // Ignora erros de storage.
    }
  }

  private removeStorageByPrefix(prefix: string): void {
    try {
      if (typeof localStorage === 'undefined') {
        return;
      }
      const keysToRemove: string[] = [];
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && k.startsWith(prefix)) {
          keysToRemove.push(k);
        }
      }
      for (const k of keysToRemove) {
        localStorage.removeItem(k);
      }
    } catch {
      // Ignora erros de storage.
    }
  }
}
