// Build GeoJSON once per analysis. Route switching and the forecast slider then
// only change filters / paint expressions - no source re-uploads, no API calls.
import { cumulativeMiles, sliceLine } from './geo';
import { routeColor } from './risk';

export const SLIDER_HOURS = 48;

export function buildRouteFeatures(routes) {
  return {
    type: 'FeatureCollection',
    features: routes.map((r) => ({
      type: 'Feature',
      id: r.provider_order,
      properties: { id: r.id, name: r.name, color: routeColor(r), rank: r.ranking.rank },
      geometry: { type: 'LineString', coordinates: r.geometry },
    })),
  };
}

export function buildSegmentFeatures(routes) {
  const features = [];
  for (const r of routes) {
    const cum = cumulativeMiles(r.geometry, r.risk.total_miles);
    for (const seg of r.risk.segments) {
      if (seg.end_mi - seg.start_mi <= 0) continue;
      features.push({
        type: 'Feature',
        properties: { routeId: r.id, risk: seg.risk, start: seg.start_mi, end: seg.end_mi },
        geometry: { type: 'LineString', coordinates: sliceLine(r.geometry, cum, seg.start_mi, seg.end_mi) },
      });
    }
  }
  return { type: 'FeatureCollection', features };
}

export function buildCheckpointFeatures(routes) {
  const features = [];
  for (const r of routes) {
    for (const cp of r.checkpoints) {
      features.push({
        type: 'Feature',
        properties: {
          routeId: r.id,
          index: cp.index,
          risk: cp.risk.adjusted_risk,
          kind: cp.kind,
          mile: Math.round(cp.distance_mi),
        },
        geometry: { type: 'Point', coordinates: [cp.lon, cp.lat] },
      });
    }
  }
  return { type: 'FeatureCollection', features };
}

/**
 * Heatmap points carry one property per slider hour:
 *   r{h} risk score (-1 unknown), w{h} wind mph, p{h} rain in/hr, s{h} snow in/hr.
 * Missing values are -1 so expressions can filter them.
 */
export function buildHeatmapFeatures(heatmap) {
  if (!heatmap) return { type: 'FeatureCollection', features: [] };
  const n = heatmap.hours.length;
  const features = heatmap.points.map((pt, i) => {
    const props = { kind: heatmap.kind[i] };
    for (let h = 0; h < n; h += 1) {
      props[`r${h}`] = heatmap.risk[i][h];
      props[`w${h}`] = heatmap.wind[i][h] ?? -1;
      props[`p${h}`] = heatmap.rain[i][h] ?? -1;
      props[`s${h}`] = heatmap.snow[i][h] ?? -1;
    }
    return { type: 'Feature', properties: props, geometry: { type: 'Point', coordinates: pt } };
  });
  return { type: 'FeatureCollection', features };
}

export function truckFeature(route, hour) {
  const pos = route?.positions?.[hour];
  if (!route) return { type: 'FeatureCollection', features: [] };
  const last = route.checkpoints[route.checkpoints.length - 1];
  const coords = pos ? [pos[0], pos[1]] : [last.lon, last.lat];
  return {
    type: 'FeatureCollection',
    features: [{
      type: 'Feature',
      properties: { arrived: !pos, mile: pos ? pos[2] : route.distance_mi },
      geometry: { type: 'Point', coordinates: coords },
    }],
  };
}

/** Summary of conditions at the truck position for the slider readout. */
export function truckStatus(route, hour) {
  if (!route) return null;
  const pos = route.positions?.[hour];
  if (!pos) return { arrived: true, mile: route.distance_mi };
  const mile = pos[2];
  // Segment the truck is on (backend segment risk).
  const seg = route.risk.segments.find((s) => mile >= s.start_mi && mile <= s.end_mi);
  return { arrived: false, mile, risk: seg ? seg.risk : 'unknown' };
}
