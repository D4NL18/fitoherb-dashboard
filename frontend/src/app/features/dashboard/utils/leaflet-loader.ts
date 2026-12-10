/**
 * Carregamento sob demanda do Leaflet (`import()` dinâmico): o bundle inicial não inclui a biblioteca,
 * que só é baixada quando o mapa fica visível. Normaliza a interop CJS/ESM do módulo.
 */
import type * as LeafletNamespace from 'leaflet';

export type LeafletApi = typeof LeafletNamespace;

let cached: Promise<LeafletApi> | null = null;

export function loadLeaflet(): Promise<LeafletApi> {
  cached ??= import('leaflet').then((mod) => {
    const withDefault = mod as unknown as { default?: LeafletApi };
    return withDefault.default ?? (mod as LeafletApi);
  });
  return cached;
}

/**
 * Tiles padrão do OpenStreetMap (sem chave de API; uso interno de baixo volume, conforme a política de tiles do OSM).
 * O CARTO Positron passou a exigir chave e devolvia a marca "API KEY REQUIRED".
 * O visual claro vem do filtro CSS `.dsh-map-tiles` aplicado ao tile layer (city-map.component.scss).
 */
export const MAP_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
export const MAP_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
export const MAP_TILE_CLASS = 'dsh-map-tiles';
export const MAP_MAX_ZOOM = 19;
/** Vista inicial (Salvador/BA) quando nenhuma cidade tem coordenada. */
export const MAP_DEFAULT_CENTER: [number, number] = [-12.97, -38.5];
export const MAP_DEFAULT_ZOOM = 6;
export const MAP_FIT_PADDING_PX = 32;
