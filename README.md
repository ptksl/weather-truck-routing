# Weather-Aware Truck Routing

A React + Django app that helps a truck driver pick the safest route. It compares three routes, checks the forecast at the time the truck reaches each checkpoint, scores the risk with the given weather and load rules, and recommends a route.

**Live app:** https://weather-truck-routing-h08a.onrender.com

![Screenshot](docs/screenshot.jpg)

## What it does

- You enter origin, destination, departure time and load weight.
- It gets 3 route options from OSRM.
- It places a weather checkpoint every 10, 25 or 50 miles (your choice) and computes the truck's ETA at each one.
- It reads the hourly forecast (Open-Meteo, or MET Norway as a fallback) for that place at that ETA: wind, rain and snow.
- It classifies each checkpoint as Low, Moderate, High, Severe or No Travel using the risk table and the load rules.
- It ranks the routes: fewest No Travel miles, then fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.
- The map shows all routes, checkpoints (hover for ETA, readings and risk), route summary labels, and the selected route colored by risk.
- A heatmap shows the risk across the trip corridor for every hour from 0 to 48 hours after departure. A slider and a play button step through the hours, and a dot shows where the truck is at that hour.

## Run it locally

Needs Python 3.12+ and Node 20+. No API keys are needed.

```bash
# Backend (http://127.0.0.1:8000)
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py runserver
```

```bash
# Frontend (http://localhost:5173, proxies /api to Django)
cd frontend
npm install
npm run dev
```

Tests:

```bash
cd backend && .venv/bin/python manage.py test routing
```

Production-style run (Django serves the built React app):

```bash
cd frontend && npm run build
cd ../backend && DJANGO_DEBUG=0 DJANGO_SECRET_KEY=dev .venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000
```

## Deploy

The repo has a `Dockerfile` and a `render.yaml`. On Render: New → Blueprint (or Web Service with the Docker runtime) → pick this repo. It builds the React app, then serves the app and the API from one gunicorn process. The free plan sleeps when idle, so the first request after a while takes about a minute.

## Architecture

```
frontend/ (React + TypeScript + Leaflet)         backend/ (Django + DRF)
  TripForm ─┐                                     routing/views.py      POST /api/plan, POST /api/heatmap
  RouteList ├─ App ── lib/api.ts ── /api ───────▶ routing/serializers.py  input validation
  TripMap  ─┤                                     routing/services/
  ForecastControl                                   planner.py    routes → checkpoints → forecast → risk → ranking
  RiskHeatLayer (canvas)                            routes.py     OSRM + extra "via" routes + truck speed cap
                                                    weather.py    Open-Meteo, MET Norway fallback
                                                    risk.py       the risk table and load rules
                                                    geocoding.py  Nominatim, or "lat, lon"
                                                    http.py       retries + response cache
```

Two endpoints, same input:

- `POST /api/plan` returns the three routes with checkpoints, per-route summaries, the recommended route and a one-line reason.
- `POST /api/heatmap` returns a grid of points around the corridor and a 0–4 risk score per point per hour (49 frames).

The frontend asks for the plan first, so routes show quickly, then loads the heatmap.

## Decisions and trade-offs

- **Free APIs, no keys.** OSRM, Open-Meteo and Nominatim are free and need no signup, so reviewers can run it as is. Their URLs are env vars, so you can point them at self-hosted or paid instances.
- **Weather fallback.** Open-Meteo limits free use per IP, and cloud hosts share IPs. When it answers 429, the server switches to MET Norway's forecast for two minutes. That source is one request per point, so it is slower (about 10 s for a long trip).
- **Three routes.** OSRM often returns only one or two alternatives. When that happens the backend asks for routes forced through a point left and right of the direct line. This gives real alternative corridors. Detours more than 1.5x the fastest route, and near-duplicates, are skipped.
- **Truck timing.** OSRM's driving profile is for cars, so each road segment is capped at 65 mph (configurable). ETAs don't include rest breaks or hours-of-service limits yet.
- **Weather at ETA.** Each checkpoint uses the forecast hour nearest to the truck's arrival there. Rain includes convective showers. Wind is sustained 10 m wind speed, not gusts.
- **Thresholds.** Lower bounds are inclusive (25 mph is Moderate). Rain above 1.00 in/hr and snow above 3.0 in/hr are No Travel, exactly as written. The load rules can only raise the level, never lower it.
- **Miles per level.** Each checkpoint stands for the road halfway to its neighbors, so the miles add up to the route length at any interval.
- **No Travel before Severe.** The brief ranks by Severe miles first. No Travel is worse than Severe, so No Travel miles are compared first.
- **Average risk** is the mile-weighted mean of levels (Low = 0 … No Travel = 4).
- **Heatmap.** The corridor is a grid of up to 320 points, a band about two sample-spacings wide on each side of every route. All 49 hours come in one response, so the slider only repaints a canvas and never waits on the network. Each point is drawn as a soft disc, and the discs are blended once at a fixed opacity, so overlaps don't look riskier than they are. The heatmap uses a continuous 0–4 score, so colors shade smoothly; its whole number part always equals the checkpoint level.
- **Stateless backend.** No database. Upstream responses are cached in memory (forecasts 30 min, routes 6 h, geocoding 24 h). One gunicorn process with threads keeps that cache shared.
- **Departure window.** From now up to 7 days ahead, since forecasts get unreliable beyond that.

## What I'd do next

- Hours-of-service breaks in the ETA model (30-minute break after 8 hours, 10 hours off after 11 hours of driving).
- A truck routing provider (HERE, PC*Miler) for height, weight and hazmat restrictions.
- Use wind gusts and visibility, and road temperature for ice.
- Re-plan with live updates while driving.
- Frontend tests with Vitest and React Testing Library, and Playwright for the main flow.
- Redis cache and rate limiting if more than one instance runs.
