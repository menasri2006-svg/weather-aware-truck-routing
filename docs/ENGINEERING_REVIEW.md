# Independent engineering review

This review was written against the assessment weights. Each claim cites the code or a test that was actually run. Test results come from the build environment (Python 3.13, Node 22):

- `backend: pytest` → **156 passed**, 3 live tests deselected.
- `frontend: npm test` → **35 passed**.
- `frontend: npm run build` → success.
- Browser journey (headless Chrome via Playwright, against the running Django and Vite servers with **mock providers**) → completed. See "End-to-end run".
- `python manage.py verify_integrations` → **FAILED in the build environment**. The sandbox network policy rejected every request to `router.project-osrm.org`, `photon.komoot.io` and `api.open-meteo.com` (HTTP 403 from its egress proxy). **The real APIs have therefore not been verified yet.** Run this command on a machine with internet access before submitting.

## Checklist

| Question | Verdict | Evidence |
|---|---|---|
| Are all three routes genuine? | Yes (logic) | Native alternatives come first. The fallbacks are routing-API calls (`exclude=toll`, via waypoint), each labelled. Overlap above 85 % or more than 1.6× the fastest time is rejected. Tests: `test_routing_service.py` (3 native, labelled fallback, a duplicate provider response returns 1 route plus a note) |
| Is checkpoint spacing correct? | Yes | Spacing is road distance along the geometry, built from k·interval with no accumulating drift. Tests: `test_checkpoints.py::test_distances_every_interval_plus_destination`, `test_checkpoints_follow_route_geometry_not_straight_line`, `test_api.py::test_sampling_interval[10/25/50]` |
| Are checkpoint ETAs correct? | Yes | Cumulative per-segment duration annotations, scaled to the provider total. Tests: `test_eta_uses_segment_durations` (a fast leg and a slow leg), `test_uniform_interpolation_when_only_total_duration`, `test_mismatched_annotations_fall_back_to_uniform` |
| Does weather correspond to arrival time? | Yes | `weather.valid_time == eta_utc` for every checkpoint (`test_analyze_happy_path_structure`). Interpolation rules are tested in `test_weather_service.py`. Beyond the horizon → unknown, never current weather |
| Are all thresholds correct? | Yes | 47 boundary tests in `test_thresholds.py`, including the float-noise and invalid-value cases |
| Are the load rules correct? | Yes | 19 tests in `test_load_rules.py`: exactly 30,000 and 40,000 lb don't trigger, rules never downgrade, weather and adjusted risk are both preserved. API-level test: `test_load_rule_visible_in_checkpoints` |
| Are risk miles correct? | Yes | Segment = worse endpoint, so no double counting, and the bands sum to the route length (`test_route_analysis.py`, plus the API-level sum check) |
| Is the recommendation lexicographically correct? | Yes | `test_ranking.py`: each key dominates the next, float noise is ignored, a full tie is deterministic, the No Travel gate holds, all-No-Travel gives `no_safe_option` |
| Is missing weather handled safely? | Yes | Missing → unknown miles, coverage %, recommendation confidence and qualifiers. Tests: `test_weather_outage_gives_unknown_risk_never_safe`, `test_quota_guard_spreads_unknowns_across_routes`, `test_missing_component_makes_checkpoint_unknown` |
| Does the heatmap use actual weather data? | Yes (from the provider). It is labelled as interpolated | The heatmap cube is sampled from the same forecast book as the checkpoints (`api/pipeline.py`), and the legend says it is not radar. `mapData.test.js` checks the properties come from the backend arrays |
| Does the forecast slider work? | Yes | It changes paint expressions only. `App.test.jsx` asserts `['get','r24']` is applied and that no fetch or `setData` happens. The browser run logged **0 API requests** during slider and mode changes |
| Does route switching update every component? | Yes | Cards (`aria-pressed`), map filters, the bottom panel and the truck readout all update. Data is not re-uploaded (`App.test.jsx`, browser screenshots) |
| Does the app work end to end? | Yes with mock providers. Real providers not yet verified | Browser journey below. The real-API run is still pending |
| Are API credentials secure? | Yes | Tokens are used only on the backend and redacted in logs (`test_mapbox_directions_sends_token_and_truck_weight`). The frontend has only the public base URL and style URL |
| Does it run from a clean setup? | Yes, locally | Fresh venv + `pip install -r requirements-dev.txt`, `npm install`, migrate, run. `check --deploy` passes except the intentional CSRF warning (stateless API) |

## End-to-end run (mock providers, headless Chrome)

These steps were run: autocomplete for both fields → Analyze → recommendation and 3 route cards → select Route A → slider to +18 h → Wind overlay → checkpoint table row → popup → Risk distribution tab → 390 px mobile viewport.

The API calls made were exactly: `geocode ×2`, `routes/analyze ×1`.

The CARTO basemap was blocked by the sandbox, and the blank-style fallback rendered the routes and overlays with a visible notice.

## Bugs found during review and fixed

1. **Map didn't fit all routes on the first result.** The slider and details panels mount at the same time and shrink the map after `fitBounds` has run. Fix: resize, then fit, once layout settles (`RouteMap.jsx`).
2. **Popup reselection cleared the new selection.** Removing the old popup fired its `close` handler while the ref still pointed at it. Fix: clear the ref before removing the popup.
3. **A quota cut-off starved the last route.** Checkpoint weather was requested route by route, so `MAX_WEATHER_LOCATIONS` cut the third route first and biased its ranking. Fix: interleave the routes. Test added.
4. **Duplicated phrase in ranking reasons** ("… while Route B has 100.0 compared with Route B"). The explanation builder was rewritten so every reason names the route it beats exactly once.
5. **Cache keys contained spaces** (memcached-unsafe). They are now slugged.
6. **Heatmap risk overlay looked beaded at mid zoom.** The radius now grows exponentially with zoom, matching point spacing.
7. **Test fakes dropped `;` in OSRM paths.** `urlparse` treats `;` as a path-parameter separator; switched to `urlsplit`. This affected the tests only.

## Scorecard (self-assessed; adjust after the live-API run)

| Weight | Area | Assessment |
|---|---|---|
| 40 % | Routes, weather, risk, recommendation | Strong. Every rule is exact and tested, boundary interpretations are documented, arrival-time weather is used, unknown is never treated as safe, and ranking is explainable. **Risk:** live provider behaviour (OSRM alternative count, Open-Meteo units) is verified only against documented formats until `verify_integrations` passes |
| 40 % | UI, map, heatmap, performance | Strong. Each analysis uploads its GeoJSON once, and route switching and the slider update paint and filters only. Batched and cached weather, gzip, a simplified geometry payload. Responsive layout, verified at 1600 px and 390 px. No dark mode |
| 15 % | Code quality | Modular services, thin views, typed provider errors, a single error envelope, env-driven settings |
| 5 % | Docs and walkthrough | README with methodology, deployment guide, Loom script |

## Requirement → test traceability

| Requirement | Implementation | Tests |
|---|---|---|
| Origin, destination, date, time, load inputs + validation | `TripForm.jsx`, `utils/validation.js`, `api/serializers.py` | `validation.test.js`, `TripForm.test.jsx`, `test_api.py::test_invalid_inputs_return_field_errors` (9 cases), `test_missing_fields`, `test_past_departure_rejected`, `test_far_future_departure_rejected` |
| Address autocomplete / geocoding | `useAutocomplete.js`, `geocoding/providers.py` | `TripForm.test.jsx::debounces…`, `test_geocode_autocomplete` (cache), `test_photon_parsing`, `test_mapbox_geocoder_parsing`, `test_label_only_locations_are_geocoded_server_side` |
| Duplicate-call prevention | `useTripAnalysis.js`, server caches | `test_batches_of_100_and_cache_reuse`, `test_geocode_autocomplete`, `App.test.jsx` (slider makes no fetch) |
| 3 real routes + fallback | `routing/service.py`, `routing/providers/osrm_like.py` | `test_routing_service.py` (3), `test_osrm_request_parameters_and_alternatives` |
| Checkpoints every 10/25/50 mi on road geometry | `geo/checkpoints.py` | `test_checkpoints.py` (10), `test_sampling_interval[10,25,50]` |
| Arrival-time calculation | `RouteTimeline` | `test_eta_uses_segment_durations`, `test_uniform_interpolation…`, `test_distance_at_time_inverse` |
| Weather at ETA, interpolation, horizon | `weather/service.py` | `test_wind_is_linearly_interpolated…`, `test_precipitation_uses_the_hour_bucket…`, `test_arrival_beyond_forecast_horizon…`, `test_missing_values_are_not_substituted` |
| Time zones | `geo/timezones.py`, `resolve_departure` | `test_departure_timezone_is_origin_local_time` |
| Unit conversion | `weather/open_meteo.py` | `test_open_meteo_unit_conversion_metric_to_assessment_units` |
| Wind / rain / snow thresholds | `risk_engine/thresholds.py` | `test_thresholds.py` (47) |
| Combined risk = most severe | `risk_engine/assess.py` | `test_assess.py` (5) |
| Load rules | `risk_engine/load_rules.py` | `test_load_rules.py` (19), `test_load_rule_visible_in_checkpoints` |
| Segment risk / risk miles / coverage / average | `risk_engine/route_analysis.py` | `test_route_analysis.py` (8) |
| Lexicographic ranking + explanations | `recommendations/ranking.py` | `test_ranking.py` (10), `test_calm_weather_all_low_and_fastest_route_wins` |
| No Travel handling | ranking gate, `recommend()` | `test_no_travel_route_never_beats_eligible_route`, `test_all_routes_no_travel_means_no_safe_option`, `test_extreme_wind_everywhere_means_no_safe_option`, `RouteCards.test.jsx` |
| Missing forecast data | assess/segment/recommend | `test_weather_outage_gives_unknown_risk_never_safe`, `test_failed_batch_only_affects_its_locations`, `test_quota_guard…`, `CheckpointDetails.test.jsx` |
| API failure handling | `core/http.py`, `api/errors.py` | `test_server_error_is_retried_once_then_raised`, `test_rate_limit_and_timeout_errors`, `test_routing_provider_outage_returns_clean_502`, `test_no_route_returns_422`, `App.test.jsx` (error display) |
| Map: routes, selection, popup | `RouteMap.jsx`, `layers.js` | `App.test.jsx` (filters, no re-upload, popup), `CheckpointDetails.test.jsx`, browser screenshots |
| Heatmap + 0–48 h slider | `mapData.js`, `layers.js`, `ForecastSlider.jsx` | `mapData.test.js`, `ForecastSlider.test.jsx`, `App.test.jsx` |
| Recommendation display | `RecommendationBanner.jsx`, `RouteCards.jsx` | `RouteCards.test.jsx` (5) |
| Secrets server-side | settings / providers | `test_mapbox_directions_sends_token_and_truck_weight` (redaction) |
| Real integrations | `verify_integrations`, `test_live_integrations.py` | **Not yet passed**: blocked by the build sandbox. Must be run with internet access |
