"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchHealth, fetchPrediction, fetchStations } from "@/services/api";
import {
  HYDERABAD_DEFAULT,
  HealthResponse,
  PredictResponse,
  StationsListResponse,
} from "@/types/pollution";

export interface SelectedCoords {
  lat: number;
  lon: number;
  name?: string;
}

export function usePollutionData() {
  const [selected, setSelected] = useState<SelectedCoords>({
    lat: HYDERABAD_DEFAULT.lat,
    lon: HYDERABAD_DEFAULT.lon,
    name: HYDERABAD_DEFAULT.name,
  });

  const [prediction, setPrediction] = useState<PredictResponse | null>(null);
  const [stationsData, setStationsData] = useState<StationsListResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  const loadForCoords = useCallback(
    async (coords: SelectedCoords, isManualRefresh = false) => {
      if (isManualRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError(null);

      try {
        const [predRes, stationRes, healthRes] = await Promise.all([
          fetchPrediction(coords.lat, coords.lon, coords.name),
          fetchStations(coords.lat, coords.lon),
          fetchHealth().catch(() => null),
        ]);
        setPrediction(predRes);
        setStationsData(stationRes);
        if (healthRes) setHealth(healthRes);
        setLastUpdated(new Date());
      } catch (err) {
        const msg =
          err instanceof Error
            ? err.message
            : "Unable to connect to the pollution intelligence backend.";
        setError(msg);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    []
  );

  useEffect(() => {
    void loadForCoords(selected, false);
  }, [selected, loadForCoords]);

  const selectLocation = useCallback((lat: number, lon: number, name?: string) => {
    setSelected({ lat, lon, name });
  }, []);

  const refresh = useCallback(() => {
    void loadForCoords(selected, true);
  }, [selected, loadForCoords]);

  return {
    selected,
    selectLocation,
    prediction,
    stationsData,
    health,
    loading,
    refreshing,
    error,
    lastUpdated,
    refresh,
  };
}
