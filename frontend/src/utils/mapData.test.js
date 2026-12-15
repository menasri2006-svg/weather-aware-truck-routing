import { describe, expect, it } from 'vitest';
import { analysis } from '../test/helpers';
import { buildHeatmapFeatures, buildSegmentFeatures, truckFeature, truckStatus } from './mapData';

describe('map data builders', () => {
  it('heatmap features carry one property per slider hour from real backend arrays', () => {
    const fc = buildHeatmapFeatures(analysis.heatmap);
    expect(fc.features).toHaveLength(analysis.heatmap.points.length);
    const f = fc.features[3];
    expect(f.properties.r0).toBe(analysis.heatmap.risk[3][0]);
    expect(f.properties.w48).toBe(analysis.heatmap.wind[3][48] ?? -1);
    expect(Object.keys(f.properties).filter((k) => /^r\d+$/.test(k))).toHaveLength(49);
  });

  it('one map segment per backend risk segment, continuous along the route', () => {
    const fc = buildSegmentFeatures(analysis.routes);
    const route = analysis.routes[0];
    const segs = fc.features.filter((f) => f.properties.routeId === route.id);
    expect(segs).toHaveLength(route.risk.segments.length);
    expect(segs[0].properties.risk).toBe(route.risk.segments[0].risk);
    const end = segs[0].geometry.coordinates.at(-1);
    const start = segs[1].geometry.coordinates[0];
    expect(end[0]).toBeCloseTo(start[0], 6);
  });

  it('truck position comes from backend positions; null means arrived', () => {
    const route = analysis.routes[0];
    expect(truckFeature(route, 0).features[0].geometry.coordinates).toEqual(route.positions[0].slice(0, 2));
    const arrivedHour = route.positions.findIndex((p) => p === null);
    if (arrivedHour > 0) expect(truckStatus(route, arrivedHour).arrived).toBe(true);
    expect(truckStatus(route, 1).mile).toBe(route.positions[1][2]);
  });
});
