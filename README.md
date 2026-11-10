# saferoute-backend

Django + DRF API for **SafeRoute**, weather-aware truck routing. It finds up to three truck routes, forecasts the weather
at the moment the truck reaches each checkpoint, scores risk with fixed thresholds and load-weight rules, and recommends a route.

The web app lives in its own repository, [`saferoute-frontend`](../saferoute-frontend), and talks to this service over HTTP.
The two run and deploy independently.

## Run it locally

Python 3.10+ and a free [OpenRouteService](https://openrouteservice.org/dev/#/signup) key. Weather (Open-Meteo) needs no key.

```bash
make setup      # once: .venv, dependencies, .env
# edit .env  →  ORS_API_KEY=...
make dev        # http://localhost:8000
```

Without `make`: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && cp .env.example .env && .venv/bin/python manage.py runserver 0.0.0.0:8000`.

| Variable | Purpose |
|---|---|
| `ORS_API_KEY` | OpenRouteService truck routing |
| `DJANGO_SECRET_KEY` | Django secret (any random string in production) |
| `DJANGO_DEBUG` | `1` for local development, `0` in production |
| `ALLOWED_ORIGINS` | Comma-separated browser origins allowed by CORS (the frontend URL) |

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/health/` | Liveness check |
| `POST /api/routes/` | Candidate routes only (no weather), cached 15 minutes |
| `POST /api/plan/` | Full plan: routes, checkpoints, risk, recommendation, 0-48 h heatmap grid |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the request flow and layering.

## How the logic works

**Routes.** OpenRouteService `driving-hgv` (truck profile). Its public API only offers alternative routes for trips
under ~100 km, so for longer trips SafeRoute routes through waypoints placed beside the fastest route and keeps the
results that differ enough ([`detours.py`](planner/domain/detours.py)). If fewer than three distinct routes
exist the UI says so.

**Checkpoints and ETAs.** A checkpoint every 10, 25 or 50 miles (always including start and end). Each checkpoint's
ETA comes from the route's cumulative drive time, and that ETA picks the forecast hour
([`geometry.py`](planner/domain/geometry.py)).

**Risk** ([`risk.py`](planner/domain/risk.py)). Wind, rain and snow are classified independently and the worst wins.

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | <25 | 25–34 | 35–44 | 45–54 | ≥55 |
| Rain (in/hr) | <0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow (in/hr) | <0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules: ≥55 mph → No Travel for any load · 45–54 mph with a load **over** 30,000 lb → No Travel ·
35–44 mph with a load **over** 40,000 lb → Severe. A value equal to a band's lower bound belongs to the higher band
(25 mph is Moderate); the rain/snow top band includes its upper limit (1.00 in/hr is Severe, 1.01 is No Travel).

**Recommendation** ([`scoring.py`](planner/domain/scoring.py)). Each checkpoint stands for the road halfway to its
neighbours, which turns checkpoint risk into *miles* per level. Routes are ranked by: No Travel miles → Severe miles →
High miles → mile-weighted average risk → travel time. Mile counts are compared in 5-mile buckets so a 2-mile
difference doesn't beat a 40-minute time saving — that is where "balancing risk and time" lives.
No Travel is ranked above Severe; if every route has No Travel miles the app says "Do not depart as planned".

**Why this route.** The results show every ranking criterion route by route, in the order applied (No Travel miles when any exist, then Severe, High, average risk, time), with a check on the best route in each row and a sentence saying which criterion decided it.

**Heatmap and the truck.** Weather-only risk (load rules applied) at points every 15 miles along the routes for hours 0–48 after
departure; each point records which routes pass through it, so the map shows only the selected route's weather. It is sent
once; the slider only repoints two MapLibre paint expressions at another hour's property. The weather card names the
selected route and, as the hour moves, follows the truck: its position is interpolated from the checkpoint ETAs and the
conditions shown (icon, wind, rain, snow, risk) are those of the nearest checkpoint in time. Playing the forecast follows
the trip and loops after arrival.

**Live route preview.** As soon as both places are chosen the web app calls `POST /api/routes/` (routing only, no weather) and
draws the candidate routes on the map, zooming to fit them. Route lookups are cached for 15 minutes
([`cached_routing.py`](planner/providers/cached_routing.py)), so previewing and then planning costs one upstream call.

## Extending

- **Another routing/weather vendor:** implement the protocol in [`planner/providers/base.py`](planner/providers/base.py) and register it in [`planner/providers/__init__.py`](planner/providers/__init__.py). Nothing else changes.
- **A new weather factor (e.g. visibility, ice):** add a threshold table in `risk.py`, a field on `WeatherSample`, and the field in the weather provider. Ranking and the API pick it up through `RiskLevel`.

## Tests

```bash
make test        # or: .venv/bin/python -m pytest -q
```

Covers risk boundaries, geometry, ranking, providers (HTTP mocked) and the API.

## Known limits

- Tuned for the US (mph and in/hr thresholds); place search is worldwide, and trips with no road link (e.g. across an ocean) are rejected up front with a clear message.
- Sustained wind (not gusts); no ice/visibility.
- Free-tier quotas: ORS ~2,000 directions/day and 40/min; Open-Meteo is free for non-commercial use.
- Forecasts reach 7 days out, so departures are limited to the next 7 days. Trips longer than ~4 days of driving
  reuse the last forecast hour (flagged in the UI).
- Public ORS gives truck-legal routing but not live traffic, and it ignores the load weight for legal restrictions (bridge limits).
- Open-Meteo weights big multi-point requests against its free rate limit: a 3,000-mile trip at 10-mile spacing costs roughly 100 "calls", so a few such searches per minute is the ceiling.

## Deploying (Render)

[`render.yaml`](render.yaml) defines the service. Set `ORS_API_KEY` and `ALLOWED_ORIGINS` (your web URL).
