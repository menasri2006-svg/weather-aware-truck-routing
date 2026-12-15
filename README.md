# RouteCast: Weather-Aware Truck Routing

A React + Django application that helps a truck driver choose the safest route. It compares three real driving routes by the **forecast weather at the time the truck reaches each point**, the truck's **load weight**, and **travel time**.

> **Verification status (be explicit):** every feature below is implemented and covered by automated tests that use deterministic, provider-format HTTP fakes. The build environment could not reach external APIs, so the live integrations (OSRM, Photon, Open-Meteo, Mapbox) still have to be confirmed on a machine with internet access with `python manage.py verify_integrations` (see [Testing](#14-testing)).

---

## 1. Project overview

Enter an origin, a destination, a departure date and time, and a load weight. The app then:

1. Geocodes the addresses (autocomplete).
2. Requests **three genuine route alternatives** from a routing API.
3. Places weather checkpoints every **10, 25 or 50 miles** along each route's actual road geometry.
4. Calculates each checkpoint's **ETA** from the routing API's per-segment travel times.
5. Fetches the hourly **forecast valid at that ETA**.
6. Classifies wind, rain and snow risk using the exact assessment thresholds, then applies the **load rules**.
7. Converts the checkpoint risks into **risk miles** per route and ranks the routes lexicographically: Severe miles → High miles → average risk → travel time.
8. Shows everything on an interactive map, with a **weather heatmap** along the corridor and a **0–48 h forecast slider**.

## 2. Business problem

Wind, heavy rain and snow are leading causes of truck rollovers, jackknifes and delays. A heavily loaded truck reacts differently to crosswinds than a light one. The fastest route is not always the safest. A dispatcher needs to know **which roads will be dangerous when the truck is actually on them**, not what the weather is now. They also need a recommendation they can explain and defend.

## 3. Features

| Area | What is implemented |
|---|---|
| Input | Debounced address autocomplete (backend proxy, cached), date/time in the origin's local time, load weight, sampling interval (10/25/50 mi). Client-side and server-side validation with field-level messages. Loading and error states. Duplicate-request suppression |
| Routes | Up to 3 real routes per trip: native provider alternatives, then (only if needed) a **toll-free variant** and **via-point detours** from the same routing API. Overlap and detour checks reject duplicates. The source of every route is labelled. Distance, duration, summary, geometry and turn-by-turn steps |
| Checkpoints | Placed along the cumulative road distance of the full-resolution geometry. ETAs come from the provider's per-segment **duration annotations** |
| Weather | Open-Meteo hourly forecast, batched (100 locations per request, 4 requests in parallel), cached per location. Wind is interpolated to the ETA. Rain and snow come from the hourly bucket containing the ETA. Data beyond the forecast horizon is marked **unknown** |
| Risk | Exact thresholds and load rules. Weather risk and load-adjusted risk are kept separately. The most severe condition wins. Missing data is unknown, never safe |
| Ranking | Deterministic lexicographic ranking with a No Travel safety gate. Every route gets a plain-English reason, and the recommendation says how confident it is |
| Map | MapLibre GL, all 3 routes. The selected route is drawn as risk-coloured segments with its identity colour as a casing. Risk-coloured checkpoints, click popups, origin/destination markers, fit-to-route, zoom controls. Falls back to a blank style if the basemap fails to load |
| Heatmap and slider | Risk overlay plus wind/rain/snow intensity heatmaps along the corridor, for departure + 0…48 h. Shows the truck's position at that hour. Uses **zero network calls** (paint-expression updates only) |
| Panels | Recommendation, ranked route cards, weather timeline charts, checkpoint table, risk distribution and full comparison table, directions |

## 4. Technology stack

- **Frontend:** React 18, Vite 5, MapLibre GL JS 4 (an open-source fork of Mapbox GL; no token needed), Vitest and Testing Library.
- **Backend:** Python 3.12+, Django 5.2, Django REST Framework, `requests`, `timezonefinder` (offline time zone lookup), WhiteNoise, Gunicorn.
- **Data:** SQLite in development, PostgreSQL in production. Used for Django internals and an optional shared cache table; the app needs no domain tables.
- **Third-party APIs (none need a key by default):**

| Purpose | Default | Optional | Why |
|---|---|---|---|
| Routing | **OSRM** (`router.project-osrm.org`) | **Mapbox Directions** (`MAPBOX_ACCESS_TOKEN`) | Both return real alternatives plus per-segment `distance`/`duration` annotations, in the same response schema |
| Geocoding | **Photon** (komoot, OpenStreetMap) | **Mapbox Geocoding v6** | Photon is built for search-as-you-type. Nominatim's usage policy forbids autocomplete |
| Weather | **Open-Meteo** forecast API | Open-Meteo commercial key | Hourly forecast up to 16 days, multi-location batch requests, wind in mph and precipitation in inches |
| Basemap | CARTO Positron style | Any MapLibre style URL | No key needed. The app still works if it fails to load |

## 5. System architecture

```mermaid
flowchart LR
  subgraph Browser [React frontend]
    F[TripForm + autocomplete] -->|POST /api/routes/analyze/| API
    M[RouteMap - MapLibre] --- S[ForecastSlider]
    C[Route cards / Recommendation] --- B[Bottom panel: timeline, checkpoints, comparison]
  end
  subgraph Django [Django REST backend]
    API[api.views - thin] --> P[api.pipeline - orchestration]
    P --> R[routing.service - alternatives + fallback]
    P --> G[geo.checkpoints - distance and ETA]
    P --> W[weather.service - batch, cache, interpolate]
    P --> K[risk_engine - thresholds, load rules, risk miles]
    P --> RC[recommendations.ranking - lexicographic]
    API --> GC[geocoding.providers]
  end
  R --> OSRM[(OSRM / Mapbox)]
  GC --> PH[(Photon / Mapbox)]
  W --> OM[(Open-Meteo)]
```

```
backend/
  config/            settings (env-driven), urls, wsgi, settings_test
  core/http.py       shared HTTP client: timeouts, one retry, 429 detection, token redaction
  routing/           NormalizedRoute model, OSRM + Mapbox providers, alternatives/fallback service
  geocoding/         Photon + Mapbox geocoders, cached search
  geo/               geodesy (haversine, Douglas-Peucker, overlap), checkpoints and ETAs, time zones
  weather/           Open-Meteo client (unit normalisation), forecast book (cache, batching, interpolation)
  risk_engine/       levels, thresholds, load rules, checkpoint assessment, route risk summary
  recommendations/   lexicographic ranking + recommendation and explanations
  api/               serializers, views, error envelope, pipeline, verify_integrations command
  devtools/          SYNTHETIC mock providers (offline dev/tests only)
  tests/             pytest suite (unit + provider-format HTTP fakes + opt-in live tests)
frontend/src/
  components/        Map, ForecastSlider, RouteOptions, RiskSummary, WeatherPanel, CheckpointList, TripForm, Layout
  hooks/             useAutocomplete (debounce + abort + memo), useTripAnalysis (dedupe + abort + memo)
  services/api.js    fetch wrapper with a typed ApiError
  utils/             risk palette, formatting, validation, map GeoJSON builders, geometry
```

The backend is the single source of truth for risk and ranking. The frontend only maps risk keys to colours.

## 6. Data flow

1. `POST /api/routes/analyze/` with `{origin:{label,lat,lon}, destination, departure_date, departure_time, load_lb, interval_mi}`. A label without coordinates is geocoded on the server.
2. The departure time is interpreted in the **origin's local time zone** (`timezonefinder`) and converted to UTC. It must be no more than 1 h in the past and no more than 14 days ahead.
3. `routing.service` returns up to 3 distinct `NormalizedRoute`s (cached for 1 h).
4. `geo.checkpoints` builds a `RouteTimeline` (cumulative miles and seconds) and generates the checkpoints.
5. `weather.service` snaps every checkpoint, plus ±20 mi corridor points, to a 0.02° grid. It reuses cached hourly series and fetches the rest in batches.
6. Every checkpoint is sampled at its ETA, then assessed: weather risk → load adjustment.
7. `risk_engine.route_analysis` builds the segments, risk miles, coverage and average risk. `recommendations.ranking` ranks the routes and explains the order.
8. The response also contains a **heatmap cube**: points × 49 hours × (risk, wind, rain, snow), and the truck position for each hour. The slider indexes into it locally.

## 7. Risk calculation methodology

Exact assessment thresholds, unchanged:

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

**How boundaries are applied.** Every value is unit-tested in `tests/test_thresholds.py`.
- Every explicit `<`, `≥` and `>` is implemented literally. Wind 55.0 is **No Travel**. Rain 1.00 is **Severe** (No Travel is `>1.00`). Snow 3.0 is **Severe**. Rain 0.10 and snow 0.5 are **Moderate**.
- **Wind bands** are written in whole mph, but forecasts are fractional. The bands are applied as half-open intervals [25,35), [35,45), [45,55), so 34.9 mph is Moderate and 35.0 is High. No threshold value moves.
- **Rain and snow bands share interior endpoints**: 0.25 and 0.50 for rain, 1.0 and 2.0 for snow each appear in two bands. A value exactly on a shared endpoint goes to the **more severe** band, to stay on the safe side: rain 0.25 → High, 0.50 → Severe; snow 1.0 → High, 2.0 → Severe.
- Values are normalised to the provider's precision (0.1 mph, 0.001 in/hr) before comparison. This stops unit-conversion float noise from flipping a band; for example, 2.54 mm becomes 0.09999… in, which still counts as 0.10.

**Combined checkpoint risk = the most severe of wind, rain and snow.** Risks are never averaged. If any of the three values is missing, the checkpoint is **unknown**. The exception is when a known component is already No Travel: nothing missing could make that safer, so it stays No Travel.

## 8. Load adjustment methodology

| Rule | Result |
|---|---|
| Wind ≥55 mph | No Travel for any load |
| Wind 45–54 mph **and** load **>30,000 lb** | No Travel |
| Wind 35–44 mph **and** load **>40,000 lb** | Severe |

Load comparisons are strict, so exactly 30,000 lb and exactly 40,000 lb do **not** trigger a rule. Adjustments run after the weather classification and use `max(weather_risk, rule_level)`, so they can never lower a risk. The API returns `weather_risk`, `adjusted_risk`, `load_adjusted`, `load_rule` and a readable `load_rule_description` for every checkpoint.

## 9. Route ranking methodology

**Segment risk miles.** The road between two adjacent checkpoints is one segment, `d[i+1] − d[i]` miles long. Every mile is counted exactly once, and the per-band miles sum to the route length (tested).
- A segment takes the **more severe of its two endpoints**. We don't know where between two forecasts conditions change, so the worse condition is assumed for the whole segment.
- If either endpoint is unknown, the segment counts as **unknown miles**, unless the known endpoint is No Travel. Unknown miles are reported separately, along with forecast coverage %.
- **Average risk** is the distance-weighted mean score over known miles (Low = 0 … No Travel = 4).

**Ranking.** Strictly lexicographic, with no weighted score:

0. *Safety gate:* any route with No Travel miles ranks below every route without them. Within that tier, fewer No Travel miles ranks higher.
1. Fewest **Severe** miles
2. Fewest **High** miles
3. Lowest **average risk**
4. Shortest **travel time**

Values are compared at 0.1 mi, 0.001 risk and 1 s, so float noise can't decide a winner. The provider's route order is the final, deterministic tie-break. Each route's explanation names the criteria it tied on and the one that decided its place. For example: *"Tied with Route B on Severe miles and High miles. Route C has a lower average risk than Route B (0.21 vs 0.35)."*

**Recommendation status.**
- `recommended`: the top route has no No Travel miles.
- `no_safe_option`: every route crosses No Travel conditions. The least-bad route is shown but is **not** recommended.
- Confidence is `high` at 100 % forecast coverage, `medium` at ≥75 % and `low` below that. Qualifiers explain any unknown miles and which routes were excluded.

## 10. Weather checkpoint methodology

- **Placement:** the first checkpoint is at the origin, then one every N miles of **cumulative road distance** along the provider's full-resolution geometry, plus the destination. Positions are interpolated inside geometry segments, which are only metres long. Straight lines between origin and destination are never used. Distances are scaled so the destination equals the provider's reported distance.
- **ETA:** the departure time plus the cumulative provider **duration annotations** (per coordinate pair), scaled so arrival equals the provider's total duration. If a provider returns only a total, time is spread in proportion to distance, and the route is flagged `eta_method = uniform_speed_interpolation`.
- **Forecast at the ETA (never current weather):**
  - *Wind, gusts, temperature* are instantaneous values, linearly interpolated between the two surrounding model hours.
  - *Rain and snow* are Open-Meteo "preceding-hour sums", i.e. average in/hr over that hour. The value used is from the bucket that contains the ETA, labelled `ceil(ETA)`. Rain intensity is `rain + showers`.
  - Units are normalised from the provider's `hourly_units` (mph, in/hr, °F), whatever it returns.
- **Missing or out-of-range data:** ETAs beyond the 16-day horizon, provider errors, quota-guard skips and missing values all get an explicit `status`. Their risk is **unknown**.
- **Time zones:** each checkpoint has its own IANA zone. The UI shows times in the trip (origin) zone, plus local time in the popup when it differs.
- **Departure in the past:** rejected if more than 1 h ago, because this is forecast routing and the app won't present past conditions as a forecast.

## 11. API integrations

| Endpoint | Description |
|---|---|
| `POST /api/routes/analyze/` | Full analysis (see the data flow above). Errors use the shape `{"error": {"code", "message", "fields"}}`: 400 invalid input, 422 no route, 502/503/504 provider error/rate limit/timeout, 429 throttled |
| `GET /api/geocode/autocomplete/?q=` | Up to 6 places `{label, lat, lon}` (min 3 chars, cached 24 h) |
| `GET /api/weather/forecast/?lat=&lon=&hours=` | Hourly forecast for one point, served from the same cache |
| `GET /api/health/` | Status, DB check, configured providers, whether mock mode is on |

**Reliability:**
- Every outbound call has a 12 s timeout and **one** retry on timeout, 5xx or 429.
- Errors are typed (`ProviderTimeout`, `ProviderRateLimited`, `NoRouteFound`) and map to clean user messages.
- Tokens are redacted from logs.
- DRF scoped throttles (20 analyses/min, 120 autocompletes/min per client) protect the free upstream quotas.
- `MAX_WEATHER_LOCATIONS` caps a single analysis. Checkpoints are interleaved across routes, so a cut-off never starves just one route.

**Secrets** stay on the backend. The browser only knows the API base URL and a public map style URL.

## 12. Environment setup

```bash
cp .env.example .env              # defaults work with no keys
cp frontend/.env.example frontend/.env
```
Optional: set `MAPBOX_ACCESS_TOKEN` to use Mapbox routing and geocoding. For routing, the app also sends the gross weight as `max_weight` (load + `TRUCK_TARE_WEIGHT_LB`).

## 13. Local execution

```bash
# Backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && python manage.py migrate && python manage.py runserver   # http://127.0.0.1:8000

# Frontend (second terminal)
cd frontend && npm install && npm run dev                              # http://localhost:5173 (proxies /api)
```

**Offline demo (synthetic data):**

```bash
DJANGO_DEBUG=true ROUTING_PROVIDER=mock WEATHER_PROVIDER=mock GEOCODING_PROVIDER=mock python manage.py runserver
```

The UI shows a "SYNTHETIC DATA" banner. Mock providers are refused when `DJANGO_DEBUG=false`.

## 14. Testing

```bash
cd backend && pytest                    # 156 tests: unit + provider-format HTTP fakes (no network)
cd frontend && npm test                 # 35 tests: validation, form, cards, slider, popup, App journey
# Real APIs (needs internet; NOT part of the default suite):
cd backend && python manage.py verify_integrations
cd backend && pytest -m live
```

- **Mocked tests:** these run the real provider client code against OSRM-, Photon- and Open-Meteo-format JSON (including metric units, to test conversion). They prove the parsing, units, batching, caching and error handling work. They are **not** proof that the live APIs are reachable.
- **Live verification:** `verify_integrations` calls each configured provider once and prints what came back. Results from the build environment are recorded in [`docs/ENGINEERING_REVIEW.md`](docs/ENGINEERING_REVIEW.md): it failed there because the network policy blocked the hosts.

## 15. Deployment instructions

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). In short: deploy the backend to **Render** with `render.yaml` (Gunicorn, WhiteNoise, PostgreSQL, shared DB cache, `/api/health/` health check). Deploy the frontend to **Vercel** or **Netlify** with `VITE_API_BASE_URL` pointing at the API, then set `CORS_ALLOWED_ORIGINS` to the frontend URL.

## 16. Known limitations

- **Car routing profile.** OSRM's public server and Mapbox `driving` don't model truck restrictions such as bridge heights, hazmat or truck-only bans. Mapbox's `max_weight` avoids roads with lower weight limits; OSRM has no equivalent. A HERE or PTV truck-routing provider would slot in behind the same `NormalizedRoute` interface.
- **ETAs are driving time only.** No hours-of-service breaks, fuel stops or live traffic (OSRM) are included. Long trips will in reality arrive later than shown.
- **Fallback alternatives.** When the provider returns fewer than 3 distinct routes, the extra ones are a toll-free variant or a via-point detour. Both are real routes from the routing API, but the detour is *forced* through a waypoint, and both are labelled as such. If no third distinct route exists within 1.6× the fastest time, fewer are shown.
- **Point forecasts, not radar.** The heatmap smooths provider forecasts at checkpoint and corridor points. Forecast skill falls with lead time, and only the hourly interpolation is shown.
- **Risk miles depend on the sampling interval.** The worse-endpoint rule is conservative, so a coarser interval assigns more miles to a single hazard.
- **Free public endpoints** (the OSRM demo server, Photon, Open-Meteo free tier) have fair-use limits and no SLA. For production, use self-hosted OSRM/Photon or paid keys; base URLs are configurable.
- Dark mode is not implemented.

## Screenshots

These were taken during the automated browser run with the **synthetic mock providers**: the routes and weather shown are not real. The CARTO basemap was blocked in the build sandbox, so the blank-style fallback is visible.

![Desktop: corridor risk overlay at departure +18 h](docs/screenshots/desktop-synthetic-data.png)
![Checkpoint popup and table](docs/screenshots/checkpoint-popup-synthetic-data.png)
