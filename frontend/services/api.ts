import {
  GeocodingResult,
  HealthResponse,
  PredictResponse,
  StationsListResponse,
} from "@/types/pollution";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

async function handleResponse<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (data?.detail) {
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return resp.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const resp = await fetch(`${API_BASE_URL}/api/health`, {
    cache: "no-store",
  });
  return handleResponse<HealthResponse>(resp);
}

export async function fetchStations(
  lat: number,
  lon: number
): Promise<StationsListResponse> {
  const params = new URLSearchParams({
    lat: lat.toString(),
    lon: lon.toString(),
  });
  const resp = await fetch(`${API_BASE_URL}/api/stations?${params.toString()}`, {
    cache: "no-store",
  });
  return handleResponse<StationsListResponse>(resp);
}

export async function fetchPrediction(
  lat: number,
  lon: number,
  locationName?: string
): Promise<PredictResponse> {
  const resp = await fetch(`${API_BASE_URL}/api/predict`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      lat,
      lon,
      location_name: locationName || undefined,
    }),
    cache: "no-store",
  });
  return handleResponse<PredictResponse>(resp);
}

export async function searchLocations(query: string): Promise<GeocodingResult[]> {
  const trimmed = query.trim();
  if (!trimmed) return [];

  const params = new URLSearchParams({
    q: trimmed,
    format: "json",
    limit: "5",
    addressdetails: "0",
  });

  const resp = await fetch(
    `https://nominatim.openstreetmap.org/search?${params.toString()}`,
    {
      headers: {
        Accept: "application/json",
      },
    }
  );

  if (!resp.ok) {
    throw new Error("Location search service is temporarily unavailable.");
  }

  const raw = (await resp.json()) as Array<{
    display_name: string;
    lat: string;
    lon: string;
  }>;

  return raw
    .map((item) => ({
      display_name: item.display_name,
      lat: Number.parseFloat(item.lat),
      lon: Number.parseFloat(item.lon),
    }))
    .filter((item) => Number.isFinite(item.lat) && Number.isFinite(item.lon));
}
