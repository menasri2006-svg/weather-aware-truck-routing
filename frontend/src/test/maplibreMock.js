// Minimal MapLibre fake: records calls so tests can verify that route switching and
// the forecast slider only change filters/paint (no data re-upload, no network).
export const calls = [];
export const instances = [];

class Source {
  constructor(id) { this.id = id; this.data = null; this.setDataCount = 0; }
  setData(d) { this.data = d; this.setDataCount += 1; }
}

class Map {
  constructor(opts) {
    this.opts = opts;
    this.sources = {};
    this.layers = {};
    this.handlers = {};
    this.paint = {};
    this.filters = {};
    instances.push(this);
    setTimeout(() => this.fire('style.load'), 0);
  }
  on(evt, layerOrFn, fn) {
    const key = fn ? `${evt}:${layerOrFn}` : evt;
    (this.handlers[key] ||= []).push(fn || layerOrFn);
    return this;
  }
  fire(key, arg) { (this.handlers[key] || []).forEach((h) => h(arg)); }
  addControl() {}
  addSource(id) { this.sources[id] = new Source(id); }
  getSource(id) { return this.sources[id]; }
  addLayer(l) { this.layers[l.id] = l; }
  setFilter(id, f) { this.filters[id] = f; calls.push(['setFilter', id]); }
  setPaintProperty(id, p, v) { this.paint[`${id}.${p}`] = v; calls.push(['setPaintProperty', id, p]); }
  setLayoutProperty(id, p, v) { this.paint[`${id}.layout.${p}`] = v; }
  setStyle() {}
  fitBounds(b) { this.lastFit = b; }
  easeTo() {}
  getBounds() { return { contains: () => true }; }
  getCanvas() { return { style: {} }; }
  queryRenderedFeatures() { return []; }
  resize() {}
  remove() {}
}

class Marker {
  constructor(o) { this.o = o; }
  setLngLat() { return this; }
  addTo() { return this; }
  remove() {}
}

class Popup {
  constructor() { this.h = {}; }
  setLngLat() { return this; }
  setDOMContent(n) { this.node = n; document.body.appendChild(n); return this; }
  addTo() { return this; }
  on(e, f) { this.h[e] = f; return this; }
  remove() { this.h.close?.(); this.node?.remove(); }
}

class NavigationControl {}
class ScaleControl {}

const maplibregl = { Map, Marker, Popup, NavigationControl, ScaleControl };
export default maplibregl;
