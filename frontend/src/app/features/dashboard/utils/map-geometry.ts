/**
 * Regras puras do mapa de cidades: raio das bolhas proporcional a √faturamento e filtros da lista (UF + busca).
 */
import { CityItem } from '../models/dashboard.models';
import { BUBBLE_MAX_RADIUS_PX, BUBBLE_MIN_RADIUS_PX } from './dashboard-constants';
import { normalizeText } from './text-search';

/** Raio ∝ √(faturamento / maior faturamento), limitado entre mínimo e máximo. */
export function bubbleRadius(revenue: number, maxRevenue: number): number {
  if (maxRevenue <= 0 || revenue <= 0) return BUBBLE_MIN_RADIUS_PX;
  const ratio = Math.sqrt(revenue / maxRevenue);
  return BUBBLE_MIN_RADIUS_PX + (BUBBLE_MAX_RADIUS_PX - BUBBLE_MIN_RADIUS_PX) * ratio;
}



/** Filtra por UF (null = todas) e por trecho do nome da cidade (sem acento/caixa). */
export function filterCities(items: CityItem[], uf: string | null, query: string): CityItem[] {
  const needle = normalizeText(query.trim());
  return items.filter((c) => (uf === null || c.uf === uf) && (!needle || normalizeText(c.city).includes(needle)));
}

export function cityKey(city: CityItem): string {
  return `${city.city}|${city.uf}`;
}

export function hasCoordinates(city: CityItem): city is CityItem & { lat: number; lng: number } {
  return typeof city.lat === 'number' && typeof city.lng === 'number';
}
