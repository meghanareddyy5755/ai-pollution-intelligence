"use client";

import dynamic from "next/dynamic";
import { AlertCircle, Loader2, RefreshCw } from "lucide-react";
import { Header } from "@/components/Header";
import { LocationPanel } from "@/components/LocationPanel";
import { CurrentPollutionCard } from "@/components/CurrentPollutionCard";
import { ForecastCards } from "@/components/ForecastCards";
import { ForecastChart } from "@/components/ForecastChart";
import { DriversPanel } from "@/components/DriversPanel";
import { IntelligencePanel } from "@/components/IntelligencePanel";
import { usePollutionData } from "@/hooks/usePollutionData";

// Leaflet requires browser window object
const PollutionMap = dynamic(
  () => import("@/components/PollutionMap").then((mod) => mod.PollutionMap),
  {
    ssr: false,
    loading: () => (
      <div className="intel-card rounded-2xl h-full min-h-[420px] flex items-center justify-center text-slate-400 text-xs gap-2">
        <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
        Loading interactive map…
      </div>
    ),
  }
);

export default function DashboardPage() {
  const {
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
  } = usePollutionData();

  return (
    <div className="min-h-screen flex flex-col">
      <Header
        lastUpdated={lastUpdated}
        refreshing={refreshing}
        onRefresh={refresh}
        sources={prediction?.data_sources}
        backendHealthy={health ? health.status === "healthy" : !error}
      />

      <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 lg:px-8 py-5 space-y-5">
        {/* Vision Banner */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-1">
          <p className="text-xs sm:text-sm text-slate-300">
            <span className="text-cyan-300 font-medium">
              &ldquo;We don&apos;t just tell users what the pollution is. We predict where it is heading.&rdquo;
            </span>
          </p>
          {stationsData?.is_synthetic_fallback && (
            <span className="text-[11px] text-amber-200/90 bg-amber-500/10 border border-amber-400/25 rounded-full px-3 py-0.5 self-start sm:self-auto">
              Station readings: Synthetic Hyderabad Fallback (set OPENAQ_API_KEY for live stations)
            </span>
          )}
        </div>

        {/* Location Controls */}
        <LocationPanel
          selectedLat={selected.lat}
          selectedLon={selected.lon}
          selectedName={prediction?.location.name || selected.name}
          onSelect={selectLocation}
        />

        {/* Error banner */}
        {error && (
          <div className="rounded-2xl bg-red-500/12 border border-red-500/35 px-4 py-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="flex items-start gap-2.5 text-sm text-red-200">
              <AlertCircle className="h-4 w-4 text-red-400 mt-0.5 shrink-0" />
              <div>
                <div className="font-medium">Could not load pollution forecast</div>
                <div className="text-xs text-red-200/80 mt-0.5">
                  {error}. Ensure the FastAPI backend is running on port 8000.
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={refresh}
              className="inline-flex items-center gap-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-400/40 px-3 py-1.5 text-xs font-medium text-red-100 cursor-pointer self-start sm:self-auto"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        )}

        {/* Loading skeleton */}
        {loading && !prediction && (
          <div className="intel-card rounded-2xl p-12 flex flex-col items-center justify-center gap-3 text-slate-400">
            <Loader2 className="h-7 w-7 animate-spin text-cyan-400" />
            <div className="text-sm font-medium text-slate-200">
              Gathering weather, station, and traffic signals…
            </div>
            <div className="text-xs text-slate-500">
              Running ML short-term PM2.5 forecast model
            </div>
          </div>
        )}

        {/* Primary KPI + Forecasts */}
        {prediction && (
          <div
            className={`space-y-5 transition-opacity duration-200 ${
              loading ? "opacity-65" : "opacity-100"
            }`}
          >
            <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <CurrentPollutionCard data={prediction} />
              <ForecastCards data={prediction} />
            </section>

            {/* Map + Forecast Chart */}
            <section className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch">
              <div className="xl:col-span-7">
                <PollutionMap
                  selectedLat={selected.lat}
                  selectedLon={selected.lon}
                  selectedName={prediction.location.name}
                  currentPm25={prediction.current_pm25}
                  nearestStationName={prediction.location.nearest_station_name}
                  nearestStationKm={prediction.location.nearest_station_km}
                  stations={stationsData?.stations || []}
                  isSyntheticFallback={stationsData?.is_synthetic_fallback ?? true}
                  onSelectLocation={selectLocation}
                />
              </div>
              <div className="xl:col-span-5">
                <ForecastChart data={prediction} />
              </div>
            </section>

            {/* Environmental & Traffic Drivers */}
            <DriversPanel data={prediction} />

            {/* Explanation, Metrics, Confidence & Provenance */}
            <IntelligencePanel data={prediction} />
          </div>
        )}
      </main>

      <footer className="border-t border-slate-800/70 py-4 px-4 sm:px-6 lg:px-8 mt-6">
        <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row items-center justify-between gap-2 text-[11px] text-slate-500">
          <span>
            AI-Powered Pollution Intelligence · Solving the Location Gap, Time Gap &amp; Data Gap
          </span>
          <span>
            Weather: Open-Meteo · Maps: OpenStreetMap · ML: Random Forest / XGBoost
          </span>
        </div>
      </footer>
    </div>
  );
}
