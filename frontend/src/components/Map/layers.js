// MapLibre layer definitions. Expressions are built per selection / slider hour
// so updates are a cheap setFilter / setPaintProperty, never a data re-upload.
import { RISK_META } from '../../utils/risk';

export const SRC = {
  routes: 'routes',
  segments: 'route-segments',
  checkpoints: 'checkpoints',
  heat: 'weather-points',
  truck: 'truck',
};

const riskColorMatch = (getter) => [
  'match', getter,
  'low', RISK_META.low.color,
  'moderate', RISK_META.moderate.color,
  'high', RISK_META.high.color,
  'severe', RISK_META.severe.color,
  'no_travel', RISK_META.no_travel.color,
  RISK_META.unknown.color,
];

const scoreColorStep = (getter) => [
  'step', getter,
  'rgba(0,0,0,0)', 0, RISK_META.low.color, 1, RISK_META.moderate.color, 2, RISK_META.high.color,
  3, RISK_META.severe.color, 4, RISK_META.no_travel.color,
];

// Sequential single-hue ramps (light -> dark) for magnitude heatmaps.
export const HEAT_RAMPS = {
  wind: ['#ede9fe', '#c4b5fd', '#8b5cf6', '#6d28d9', '#3b0764'],
  rain: ['#dbeafe', '#93c5fd', '#3b82f6', '#1d4ed8', '#172554'],
  snow: ['#e0f2fe', '#7dd3fc', '#0ea5e9', '#0369a1', '#082f49'],
};

// Normalise each variable by its No Travel threshold so colour tracks risk bands.
export const HEAT_SCALE = { wind: { prop: 'w', max: 55 }, rain: { prop: 'p', max: 1.0 }, snow: { prop: 's', max: 3.0 } };

export function heatWeight(mode, hour) {
  const { prop, max } = HEAT_SCALE[mode];
  const v = ['get', `${prop}${hour}`];
  return ['case', ['<', v, 0], 0, ['min', 1, ['/', v, max]]];
}

export function heatColor(mode) {
  const r = HEAT_RAMPS[mode];
  return ['interpolate', ['linear'], ['heatmap-density'],
    0, 'rgba(255,255,255,0)', 0.12, `${r[0]}00`, 0.25, r[0], 0.45, r[1], 0.65, r[2], 0.85, r[3], 1, r[4]];
}

export function addLayers(map) {
  map.addLayer({
    id: 'heat-magnitude',
    type: 'heatmap',
    source: SRC.heat,
    layout: { visibility: 'none' },
    paint: {
      'heatmap-weight': heatWeight('wind', 0),
      'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 3, 0.6, 8, 1.4],
      'heatmap-radius': ['interpolate', ['exponential', 2], ['zoom'], 3, 12, 6, 36, 9, 200, 12, 1400],
      'heatmap-opacity': 0.75,
      'heatmap-color': heatColor('wind'),
    },
  });
  map.addLayer({
    id: 'heat-risk',
    type: 'circle',
    source: SRC.heat,
    paint: {
      'circle-color': scoreColorStep(['get', 'r0']),
      // Radius grows with zoom (base 2) so neighbouring forecast points always overlap
      // into a continuous band instead of separate dots.
      'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 3, 14, 6, 50, 9, 320, 12, 2400],
      'circle-blur': 1,
      'circle-opacity': ['case', ['<', ['get', 'r0'], 0], 0, 0.3],
    },
  });
  map.addLayer({
    id: 'heat-missing',
    type: 'circle',
    source: SRC.heat,
    filter: ['<', ['get', 'r0'], 0],
    paint: {
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3, 8, 6],
      'circle-color': 'rgba(0,0,0,0)',
      'circle-stroke-color': '#6b7280',
      'circle-stroke-width': 1.5,
      'circle-stroke-opacity': 0.8,
    },
  });
  map.addLayer({
    id: 'routes-casing',
    type: 'line',
    source: SRC.routes,
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#ffffff', 'line-width': 7, 'line-opacity': 0.9 },
  });
  map.addLayer({
    id: 'routes-line',
    type: 'line',
    source: SRC.routes,
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': ['get', 'color'], 'line-width': 4, 'line-opacity': 0.75 },
  });
  map.addLayer({
    id: 'routes-hit',
    type: 'line',
    source: SRC.routes,
    paint: { 'line-color': '#000', 'line-width': 18, 'line-opacity': 0 },
  });
  map.addLayer({
    id: 'selected-casing',
    type: 'line',
    source: SRC.routes,
    filter: ['==', ['get', 'id'], ''],
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': ['get', 'color'], 'line-width': 13, 'line-opacity': 0.95 },
  });
  map.addLayer({
    id: 'segments-line',
    type: 'line',
    source: SRC.segments,
    filter: ['==', ['get', 'routeId'], ''],
    layout: { 'line-join': 'round', 'line-cap': 'butt' },
    paint: { 'line-color': riskColorMatch(['get', 'risk']), 'line-width': 6 },
  });
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: SRC.checkpoints,
    filter: ['==', ['get', 'routeId'], ''],
    paint: {
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.5, 7, 6, 10, 8],
      'circle-color': riskColorMatch(['get', 'risk']),
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 2,
    },
  });
  map.addLayer({
    id: 'checkpoint-selected',
    type: 'circle',
    source: SRC.checkpoints,
    filter: ['==', ['get', 'routeId'], ''],
    paint: {
      'circle-radius': 11,
      'circle-color': 'rgba(0,0,0,0)',
      'circle-stroke-color': '#111827',
      'circle-stroke-width': 2.5,
    },
  });
  map.addLayer({
    id: 'truck-halo',
    type: 'circle',
    source: SRC.truck,
    paint: { 'circle-radius': 14, 'circle-color': '#111827', 'circle-opacity': 0.18 },
  });
  map.addLayer({
    id: 'truck',
    type: 'circle',
    source: SRC.truck,
    paint: {
      'circle-radius': 7,
      'circle-color': '#111827',
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 2.5,
    },
  });
}

export function applyHour(map, hour, mode) {
  const r = ['get', `r${hour}`];
  map.setPaintProperty('heat-risk', 'circle-color', scoreColorStep(r));
  map.setPaintProperty('heat-risk', 'circle-opacity', ['case', ['<', r, 0], 0, 0.3]);
  map.setFilter('heat-missing', ['<', r, 0]);
  if (mode !== 'risk' && mode !== 'off') {
    map.setPaintProperty('heat-magnitude', 'heatmap-weight', heatWeight(mode, hour));
  }
}

export function applyMode(map, mode, hour) {
  const vis = (id, on) => map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none');
  vis('heat-risk', mode === 'risk');
  vis('heat-magnitude', mode === 'wind' || mode === 'rain' || mode === 'snow');
  vis('heat-missing', mode !== 'off');
  if (HEAT_SCALE[mode]) {
    map.setPaintProperty('heat-magnitude', 'heatmap-color', heatColor(mode));
    map.setPaintProperty('heat-magnitude', 'heatmap-weight', heatWeight(mode, hour));
  }
}

export function applySelection(map, routeId) {
  const isSel = ['==', ['get', 'id'], routeId];
  map.setFilter('selected-casing', isSel);
  map.setFilter('segments-line', ['==', ['get', 'routeId'], routeId]);
  map.setFilter('checkpoints', ['==', ['get', 'routeId'], routeId]);
  map.setPaintProperty('routes-line', 'line-opacity', ['case', isSel, 0, 0.7]);
  map.setPaintProperty('routes-casing', 'line-opacity', ['case', isSel, 0, 0.9]);
}

export function applySelectedCheckpoint(map, routeId, index) {
  map.setFilter('checkpoint-selected', index == null
    ? ['==', ['get', 'routeId'], '__none__']
    : ['all', ['==', ['get', 'routeId'], routeId], ['==', ['get', 'index'], index]]);
}
