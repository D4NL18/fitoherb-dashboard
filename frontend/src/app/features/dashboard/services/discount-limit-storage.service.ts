/**
 * Persistência do limite de alerta de desconto (P-191) em localStorage.
 * Único dado salvo no navegador pelo dashboard: valor numérico não sensível (nunca tokens/credenciais).
 */
import { DOCUMENT } from '@angular/common';
import { Injectable, inject } from '@angular/core';
import {
  DISCOUNT_LIMIT_DEFAULT_PCT,
  DISCOUNT_LIMIT_MAX_PCT,
  DISCOUNT_LIMIT_MIN_PCT,
  DISCOUNT_LIMIT_STORAGE_KEY,
} from '../utils/dashboard-constants';

export function clampDiscountLimit(value: number): number {
  if (!Number.isFinite(value)) return DISCOUNT_LIMIT_DEFAULT_PCT;
  return Math.min(DISCOUNT_LIMIT_MAX_PCT, Math.max(DISCOUNT_LIMIT_MIN_PCT, value));
}

@Injectable({ providedIn: 'root' })
export class DiscountLimitStorageService {
  private readonly storage: Storage | null = inject(DOCUMENT).defaultView?.localStorage ?? null;

  read(): number {
    try {
      const raw = this.storage?.getItem(DISCOUNT_LIMIT_STORAGE_KEY);
      return raw === null || raw === undefined ? DISCOUNT_LIMIT_DEFAULT_PCT : clampDiscountLimit(Number(raw));
    } catch {
      return DISCOUNT_LIMIT_DEFAULT_PCT;
    }
  }

  write(value: number): number {
    const clamped = clampDiscountLimit(value);
    try {
      this.storage?.setItem(DISCOUNT_LIMIT_STORAGE_KEY, String(clamped));
    } catch {
      /* armazenamento indisponível (modo privado/cota): o limite vale apenas na sessão */
    }
    return clamped;
  }
}
