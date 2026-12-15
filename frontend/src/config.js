// Public, non-secret configuration only. Provider API keys live on the backend.
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

// Any MapLibre-compatible style URL. Default: CARTO Positron (no key required).
export const MAP_STYLE_URL =
  import.meta.env.VITE_MAP_STYLE_URL || 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json';

// Fallback used if the basemap cannot load (offline, blocked): routes still render.
export const BLANK_STYLE = {
  version: 8,
  name: 'blank',
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eef1f4' } }],
};
