const DEFAULT_TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
const DEFAULT_TILE_ATTRIBUTION = '&copy; OpenStreetMap contributors';
const DEFAULT_TILE_MAX_ZOOM = 19;

const parsedMaxZoom = Number(import.meta.env.VITE_MAP_TILE_MAX_ZOOM);

export const MAP_TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL?.trim() || DEFAULT_TILE_URL;

export const MAP_TILE_ATTRIBUTION =
  import.meta.env.VITE_MAP_TILE_ATTRIBUTION?.trim() || DEFAULT_TILE_ATTRIBUTION;

export const MAP_TILE_MAX_ZOOM =
  Number.isFinite(parsedMaxZoom) && parsedMaxZoom > 0
    ? parsedMaxZoom
    : DEFAULT_TILE_MAX_ZOOM;
