// Display-only geometry helpers (risk-coloured route segments, bounds).

const R = 6371008.8;
const toRad = (d) => (d * Math.PI) / 180;

export function haversineM(a, b) {
  const dLat = toRad(b[1] - a[1]);
  const dLon = toRad(b[0] - a[0]);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a[1])) * Math.cos(toRad(b[1])) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Cumulative distance (miles), scaled so the last value equals totalMi. */
export function cumulativeMiles(coords, totalMi) {
  const cum = [0];
  for (let i = 1; i < coords.length; i += 1) cum.push(cum[i - 1] + haversineM(coords[i - 1], coords[i]));
  const geomTotal = cum[cum.length - 1] || 1;
  const k = totalMi > 0 ? totalMi / geomTotal : 1 / 1609.344;
  return cum.map((m) => m * k);
}

function pointAt(coords, cum, d) {
  if (d <= 0) return coords[0];
  if (d >= cum[cum.length - 1]) return coords[coords.length - 1];
  let lo = 0;
  let hi = cum.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= d) lo = mid;
    else hi = mid;
  }
  const span = cum[hi] - cum[lo] || 1;
  const f = (d - cum[lo]) / span;
  return [coords[lo][0] + (coords[hi][0] - coords[lo][0]) * f, coords[lo][1] + (coords[hi][1] - coords[lo][1]) * f];
}

/** Slice a polyline between two road distances (miles). */
export function sliceLine(coords, cum, startMi, endMi) {
  const out = [pointAt(coords, cum, startMi)];
  for (let i = 0; i < coords.length; i += 1) {
    if (cum[i] > startMi && cum[i] < endMi) out.push(coords[i]);
  }
  out.push(pointAt(coords, cum, endMi));
  return out;
}

export function boundsOf(coordLists) {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const list of coordLists) {
    for (const [x, y] of list) {
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
  }
  if (!Number.isFinite(minX)) return null;
  return [[minX, minY], [maxX, maxY]];
}
