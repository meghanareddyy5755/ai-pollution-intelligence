# AI-Powered Pollution Intelligence

> **"We don't just tell users what the pollution is. We predict where it is heading."**

A production-style, end-to-end hackathon MVP that estimates current PM2.5 pollution levels for **any geographical location** and forecasts **+30 min and +60 min** pollution changes by combining live weather/wind, monitoring station observations, traffic congestion, and machine learning.

---

## Key Problems Solved

1. **Location Gap** — Monitoring stations don't cover every neighborhood. We combine geospatial proximity (Haversine distance), inverse-distance weighting, and spatial-temporal ML modeling.
2. **Time Gap** — Static AQI displays only describe the past. We forecast PM2.5 **30 and 60 minutes ahead** using forecast weather and traffic changes.
3. **Data Gap** — Weather, wind, traffic, and pollution live in disconnected silos. Our FastAPI pipeline fuses all signals into one transparent prediction engine with explicit source attribution.

---

## Monorepo Architecture

```
├── ml/
│   ├── data_collection.py       # Open-Meteo archive + OpenAQ v3 + physics-grounded synthetic generator
│   ├── feature_engineering.py   # Cyclic encodings, ventilation index, strict past lags (no leakage)
│   ├── train.py                 # Trains & compares Random Forest vs XGBoost vs persistence baseline
│   ├── evaluate.py              # Standalone chronological evaluation report
│   ├── predict.py               # Joblib model loader & multi-horizon inference engine
│   ├── model/                   # Saved pm25_forecaster.joblib + metadata + evaluation report
│   ├── datasets/                # Saved training dataset + provenance metadata
│   └── requirements.txt
│
├── backend/
│   ├── main.py                  # FastAPI app (/, /api/health, /api/stations, /api/predict)
│   ├── config.py                # Env settings & Hyderabad preset stations
│   ├── models/domain.py         # Internal dataclasses
│   ├── schemas/pollution.py     # Strict Pydantic request/response contracts
│   ├── services/
│   │   ├── cache.py             # Thread-safe TTL + stale fallback cache
│   │   ├── location_service.py  # Haversine distance, preset matching, PM2.5 severity bands
│   │   ├── weather_service.py   # Live Open-Meteo forecast & minutely_15/hourly interpolation
│   │   ├── pollution_service.py # OpenAQ API v3 + clearly labeled synthetic Hyderabad fallback
│   │   ├── traffic_service.py   # Google Routes API + deterministic IST rush-hour proxy
│   │   └── prediction_service.py# Signal fusion, ML inference, trend, confidence & explanation
│   ├── tests/test_api.py        # Automated ML, service, and FastAPI endpoint tests
│   ├── .env.example
│   └── requirements.txt
│
├── frontend/                    # Next.js App Router + TypeScript + Tailwind CSS + Leaflet + Recharts
│   ├── app/
│   ├── components/
│   ├── hooks/
│   ├── services/
│   └── types/
│
├── README.md
└── .gitignore
```

---

## Zero-API-Key Reliability

The application works immediately out of the box without any paid subscriptions, while transparently labeling every data source:

| Signal | Primary Source (Live) | Zero-Key Fallback | Explicit Label |
| --- | --- | --- | --- |
| Weather & Wind | **Open-Meteo Forecast API** (free, no key) | Cached value or climatological fallback | `open-meteo-live` / `open-meteo-cached` / `weather-unavailable-fallback` |
| PM2.5 Stations | **OpenAQ API v3** (`OPENAQ_API_KEY`) | 8 Hyderabad synthetic stations (Gachibowli, HITEC City, Madhapur, Kukatpally, Banjara Hills, Ameerpet, Secunderabad, Uppal) | `openaq-live` / `synthetic-fallback` |
| Traffic Congestion | **Mappls Routing API** (`MAPPLS_API_KEY`) → **TomTom Flow API** (`TOMTOM_API_KEY`) → **Google Routes API** (`GOOGLE_ROUTES_API_KEY`) | Deterministic time-of-day IST rush-hour proxy | `mappls-live` / `tomtom-live` / `google-routes-live` / `rush-hour-proxy` |
| Maps & Search | **OpenStreetMap + Nominatim** (free, no key) | Manual lat/lon, GPS, Hyderabad presets | No API key required |

> Synthetic fallback stations and the rush-hour traffic proxy are **always explicitly badged** in the UI and API responses and are never represented as live real-world measurements.

---

## Machine Learning Pipeline Results

Evaluated on a **strict chronological 80/20 split** (`9,184` train / `2,304` test rows across 8 Hyderabad stations, `synthetic-fallback` physics-grounded 30-min time series):

| Horizon | Selected Model | Model MAE | Baseline MAE | RMSE | R² |
| --- | --- | ---: | ---: | ---: | ---: |
| Current PM2.5 | `xgboost` | **1.886** | 2.888 | 2.348 | 0.9899 |
| +30 min Forecast | `xgboost` | **2.562** | 2.891 | 3.202 | 0.9813 |
| +60 min Forecast | `xgboost` | **3.072** | 5.027 | 3.830 | 0.9732 |
| Fallback (no history) | `random_forest` | **6.213** | 19.449 | 7.649 | 0.8928 |

If XGBoost is not installed in an environment, `ml/train.py` automatically falls back to Random Forest.

---

## Quick Start

### 1. Train & Evaluate ML Models (optional — pre-trained artifacts included)

```bash
python -m pip install -r ml/requirements.txt
python -m ml.train
python -m ml.evaluate
```

### 2. Run FastAPI Backend

```bash
python -m pip install -r backend/requirements.txt
# Optional: copy backend/.env.example to backend/.env and add OPENAQ_API_KEY / GOOGLE_ROUTES_API_KEY
uvicorn backend.main:app --reload --port 8000
```

Interactive Swagger docs: `http://localhost:8000/docs`

### 3. Run Next.js Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 4. Run Automated Tests

```bash
python -m pytest backend/tests/test_api.py -v
```

---

## Deploy (Render + Vercel)

### Backend — Render (`render.yaml`)
1. Connect your GitHub repository in Render and create a **Blueprint** (auto-detects `render.yaml`) or a **Web Service**:
   - **Build Command**: `pip install -r backend/requirements.txt`
   - **Start Command**: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/api/health`
2. Set these environment variables in Render:
   - `OPENAQ_API_KEY` — live OpenAQ v3 PM2.5 stations
   - `MAPPLS_API_KEY` — live Mappls traffic routing (Priority 1)
   - `TOMTOM_API_KEY` — live TomTom traffic flow fallback (Priority 2)
   - `GOOGLE_ROUTES_API_KEY` — optional Google Routes fallback (Priority 3)
   - `CORS_ORIGINS` — your deployed Vercel URL (e.g., `https://your-app.vercel.app`)

### Frontend — Vercel
1. Import the same GitHub repository in Vercel.
2. Set **Root Directory** to `frontend`.
3. Add the environment variable:
   - `NEXT_PUBLIC_API_URL` — your deployed Render backend URL (e.g., `https://ai-pollution-intelligence-api.onrender.com`)
4. Deploy. Update `CORS_ORIGINS` on Render if your Vercel URL changes.

---

## API Endpoints

- `GET /` — Service status & tagline
- `GET /api/health` — Backend health, ML model status, configured providers
- `GET /api/stations?lat=17.4065&lon=78.4772` — Nearby monitoring stations & coordinates
- `POST /api/predict` — Body: `{ "lat": 17.4065, "lon": 78.4772 }` → returns current estimate, +30m/+60m forecasts, trend, reliability score breakdown, drivers, data sources, explanation, and validation metrics
