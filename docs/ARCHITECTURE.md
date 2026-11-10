# Architecture

## Request flow

```mermaid
sequenceDiagram
  participant UI as React app
  participant API as Django /api/plan/
  participant ORS as OpenRouteService
  participant WX as Open-Meteo
  UI->>API: origin, destination, departure, load, interval
  API->>ORS: truck directions (+ detour waypoints for long trips)
  ORS-->>API: up to 3 routes with per-step durations
  API->>API: checkpoints every N miles, ETA per checkpoint
  API->>WX: ONE batched forecast call (checkpoints + heatmap points)
  WX-->>API: hourly wind / rain / snow
  API->>API: risk per checkpoint → miles per level → rank routes
  API-->>UI: routes, checkpoints, recommendation, heatmap grid (49 hours)
  UI->>UI: draw routes + checkpoints; slider scrubs the heatmap locally
```

## Backend (`planner/`)

| Layer | Responsibility | Knows about |
|---|---|---|
| `domain/` | Risk rules, route geometry/ETA, scoring and ranking, detour geometry, simplification | Nothing but Python — no Django, no I/O |
| `providers/` | `RoutingProvider`, `WeatherProvider` protocols and their vendor implementations; `build_providers()` wires them | `domain/` |
| `services/` | `TripPlanner` orchestrates a plan; `heatmap` builds the corridor grid | `domain/`, provider *protocols* |
| `api/` | Request validation, time-zone handling, error shape, JSON presenters, views | `services/` |

Tests mirror the layers: domain tests are pure, provider tests mock HTTP with `respx`, service tests use in-memory
fakes (`tests/fakes.py`), API tests drive the real views with fake providers.

## Frontend (`frontend/src/`)

| Folder | Responsibility |
|---|---|
| `api/` | Typed client, response types, dev-only mock data |
| `lib/` | `risk.ts` (the single source of risk colours/labels/icons), formatting, geo helpers |
| `features/trip-form/` | The input form: place autocomplete, departure presets, load helper, interval |
| `features/results/` | Recommendation banner, route cards, risk bar, checkpoint timeline |
| `features/map/` | MapLibre layers (routes, risk-coloured segments, checkpoints, heatmap) and the forecast slider |
| `features/shell/` | Responsive layout (side panel on desktop, bottom sheet on phones), loading state |

Performance choices: the map is created once and updated with `setData`; the heatmap ships all 49 hours in one
GeoJSON so scrubbing only changes a paint expression; slider state lives next to the map so scrubbing never re-renders
the results list; MapLibre is code-split so the form appears before the map code loads.
