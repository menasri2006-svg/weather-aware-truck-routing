// Risk palette and labels. The backend is the source of truth for every risk
// classification; the frontend only maps keys to colours and text.

export const RISK_LEVELS = ['low', 'moderate', 'high', 'severe', 'no_travel'];

export const RISK_META = {
  low: { label: 'Low', color: '#1a9850', text: '#ffffff', score: 0 },
  moderate: { label: 'Moderate', color: '#f2c200', text: '#2b2300', score: 1 },
  high: { label: 'High', color: '#f47230', text: '#2b1100', score: 2 },
  severe: { label: 'Severe', color: '#d7263d', text: '#ffffff', score: 3 },
  no_travel: { label: 'No Travel', color: '#7a0019', text: '#ffffff', score: 4 },
  unknown: { label: 'Unknown', color: '#9aa0a6', text: '#1d2125', score: -1 },
};

// Numeric score (heatmap arrays use -1 for unknown) -> key.
export const SCORE_TO_KEY = ['low', 'moderate', 'high', 'severe', 'no_travel'];
export const scoreKey = (s) => (s == null || s < 0 ? 'unknown' : SCORE_TO_KEY[s]);

export const riskMeta = (key) => RISK_META[key] || RISK_META.unknown;

// Route identity colours (validated categorical palette: blue, magenta, teal).
export const ROUTE_COLORS = ['#257de0', '#b03aa8', '#00a088'];

export const routeColor = (route) => ROUTE_COLORS[route.provider_order % ROUTE_COLORS.length];

export const RISK_EXPLANATIONS = {
  wind: '<25 Low · 25–34 Moderate · 35–44 High · 45–54 Severe · ≥55 No Travel (mph)',
  rain: '<0.10 Low · 0.10–0.25 Moderate · 0.25–0.50 High · 0.50–1.00 Severe · >1.00 No Travel (in/hr)',
  snow: '<0.5 Low · 0.5–1.0 Moderate · 1.0–2.0 High · 2.0–3.0 Severe · >3.0 No Travel (in/hr)',
};

export const STATUS_TEXT = {
  ok: 'Forecast available',
  beyond_forecast_horizon: 'Beyond forecast horizon',
  before_forecast_coverage: 'Before forecast coverage',
  provider_error: 'Weather provider error',
  skipped_quota_guard: 'Not requested (quota guard)',
  missing_value: 'Provider returned no value',
};
