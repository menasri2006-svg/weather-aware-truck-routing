import '@testing-library/jest-dom/vitest';
import { vi } from 'vitest';

// jsdom has no WebGL: replace MapLibre with a recording fake so map wiring can be asserted.
vi.mock('maplibre-gl', () => import('./maplibreMock.js'));
vi.mock('maplibre-gl/dist/maplibre-gl.css', () => ({}));

class RO {
  observe() {}
  disconnect() {}
  unobserve() {}
}
globalThis.ResizeObserver = globalThis.ResizeObserver || RO;
