export type TrendDirection = "increasing" | "decreasing" | "stable";

export interface LocationPreset {
  id: string;
  name: string;
  lat: number;
  lon: number;
  zone: string;
}

export interface LocationInfo {
  lat: number;
  lon: number;
  name: string;
  nearest_station_km: number;
  nearest_station_name: string;
  nearest_station_source: "openaq-live" | "synthetic-fallback";
}

export interface DriversInfo {
  temperature_c: number;
  humidity_pct: number;
  wind_speed_kmh: number;
  wind_direction_deg: number;
  traffic_multiplier: number;
  traffic_label: string;
}

export interface DataSourcesInfo {
  weather: string;
  pm25: string;
  traffic: string;
}

export interface ModelMetricsInfo {
  baseline_mae: number;
  model_mae: number;
  baseline_mae_60m: number;
  model_mae_60m: number;
  model_rmse: number;
  model_r2: number;
  selected_model: string;
  dataset_source: string;
}

export interface ConfidenceBreakdown {
  score: number;
  historical_data_pct: number;
  station_proximity_pct: number;
  weather_availability_pct: number;
  model_validation_pct: number;
  freshness_pct: number;
  disclosure: string;
}

export interface PredictResponse {
  location: LocationInfo;
  current_pm25: number;
  forecast_30m_pm25: number;
  forecast_60m_pm25: number;
  forecast_30m_change: number;
  forecast_60m_change: number;
  severity: string;
  trend: TrendDirection;
  confidence_pct: number;
  confidence_breakdown: ConfidenceBreakdown;
  drivers: DriversInfo;
  data_sources: DataSourcesInfo;
  explanation: string;
  model_metrics: ModelMetricsInfo;
  timestamp_iso: string;
  forecast_30m_iso: string;
  forecast_60m_iso: string;
  used_fallback_model: boolean;
  data_limitations: string[];
}

export interface Station {
  id: string;
  name: string;
  lat: number;
  lon: number;
  pm25: number;
  severity: string;
  source: "openaq-live" | "synthetic-fallback";
  is_synthetic: boolean;
  zone: string;
  observed_at: string;
  distance_km: number | null;
}

export interface StationsListResponse {
  source: string;
  count: number;
  is_synthetic_fallback: boolean;
  stations: Station[];
  note: string;
}

export interface HealthResponse {
  status: string;
  backend_version: string;
  ml_model_loaded: boolean;
  selected_models: Record<string, string>;
  dataset_source: string;
  xgboost_available: boolean;
  openaq_configured: boolean;
  google_routes_configured: boolean;
  timestamp_iso: string;
}

export interface GeocodingResult {
  display_name: string;
  lat: number;
  lon: number;
}

export const HYDERABAD_DEFAULT = {
  lat: 17.4065,
  lon: 78.4772,
  name: "Hyderabad, India",
};

export const HYDERABAD_PRESETS: LocationPreset[] = [
  { id: "gachibowli", name: "Gachibowli", lat: 17.4401, lon: 78.3489, zone: "IT / Green Belt" },
  { id: "hitec-city", name: "HITEC City", lat: 17.4435, lon: 78.3772, zone: "Tech Corridor" },
  { id: "madhapur", name: "Madhapur", lat: 17.4483, lon: 78.3915, zone: "Commercial Hub" },
  { id: "kukatpally", name: "Kukatpally", lat: 17.4849, lon: 78.4138, zone: "Dense Urban" },
  { id: "banjara-hills", name: "Banjara Hills", lat: 17.4156, lon: 78.4347, zone: "Residential" },
  { id: "ameerpet", name: "Ameerpet", lat: 17.4375, lon: 78.4483, zone: "Transit Junction" },
  { id: "secunderabad", name: "Secunderabad", lat: 17.4399, lon: 78.4983, zone: "Rail / Urban" },
  { id: "uppal", name: "Uppal", lat: 17.4058, lon: 78.5591, zone: "Eastern Industrial" },
];

export function getSeverityStyle(pm25: number): {
  label: string;
  color: string;
  bgClass: string;
  textClass: string;
  borderClass: string;
} {
  if (pm25 <= 12.0) {
    return {
      label: "Good",
      color: "#10b981",
      bgClass: "bg-emerald-500/15",
      textClass: "text-emerald-300",
      borderClass: "border-emerald-500/35",
    };
  }
  if (pm25 <= 35.4) {
    return {
      label: "Moderate",
      color: "#06b6d4",
      bgClass: "bg-cyan-500/15",
      textClass: "text-cyan-300",
      borderClass: "border-cyan-500/35",
    };
  }
  if (pm25 <= 55.4) {
    return {
      label: "Unhealthy for Sensitive",
      color: "#f59e0b",
      bgClass: "bg-amber-500/15",
      textClass: "text-amber-300",
      borderClass: "border-amber-500/35",
    };
  }
  if (pm25 <= 150.4) {
    return {
      label: "Unhealthy",
      color: "#f97316",
      bgClass: "bg-orange-500/15",
      textClass: "text-orange-300",
      borderClass: "border-orange-500/35",
    };
  }
  if (pm25 <= 250.4) {
    return {
      label: "Very Unhealthy",
      color: "#ef4444",
      bgClass: "bg-red-500/15",
      textClass: "text-red-300",
      borderClass: "border-red-500/35",
    };
  }
  return {
    label: "Hazardous",
    color: "#a855f7",
    bgClass: "bg-purple-500/15",
    textClass: "text-purple-300",
    borderClass: "border-purple-500/35",
  };
}
