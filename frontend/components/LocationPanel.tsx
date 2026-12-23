"use client";

import { FormEvent, useEffect, useState } from "react";
import { Compass, Loader2, MapPin, Navigation, Search } from "lucide-react";
import { searchLocations } from "@/services/api";
import { GeocodingResult, HYDERABAD_PRESETS } from "@/types/pollution";

interface LocationPanelProps {
  selectedLat: number;
  selectedLon: number;
  selectedName?: string;
  onSelect: (lat: number, lon: number, name?: string) => void;
}

export function LocationPanel({
  selectedLat,
  selectedLon,
  selectedName,
  onSelect,
}: LocationPanelProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<GeocodingResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  const [manualLat, setManualLat] = useState(selectedLat.toFixed(4));
  const [manualLon, setManualLon] = useState(selectedLon.toFixed(4));
  const [coordError, setCoordError] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);

  useEffect(() => {
    setManualLat(selectedLat.toFixed(4));
    setManualLon(selectedLon.toFixed(4));
  }, [selectedLat, selectedLon]);

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setSearchError(null);
    try {
      const hits = await searchLocations(query);
      setResults(hits);
      if (hits.length === 0) {
        setSearchError("No matching locations found.");
      }
    } catch (err) {
      setSearchError(
        err instanceof Error ? err.message : "Search failed. Try selecting a preset."
      );
    } finally {
      setSearching(false);
    }
  };

  const handleManualSubmit = (e: FormEvent) => {
    e.preventDefault();
    const lat = Number.parseFloat(manualLat);
    const lon = Number.parseFloat(manualLon);
    if (
      !Number.isFinite(lat) ||
      !Number.isFinite(lon) ||
      lat < -90 ||
      lat > 90 ||
      lon < -180 ||
      lon > 180
    ) {
      setCoordError("Enter valid latitude (−90 to 90) and longitude (−180 to 180).");
      return;
    }
    setCoordError(null);
    onSelect(lat, lon, `Custom (${lat.toFixed(4)}, ${lon.toFixed(4)})`);
  };

  const handleUseCurrentLocation = () => {
    if (!navigator.geolocation) {
      setCoordError("Geolocation is not supported by your browser.");
      return;
    }
    setLocating(true);
    setCoordError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        onSelect(pos.coords.latitude, pos.coords.longitude, "My Current Location");
      },
      () => {
        setLocating(false);
        setCoordError("Location permission denied or unavailable.");
      },
      { enableHighAccuracy: false, timeout: 8000 }
    );
  };

  return (
    <section className="intel-card rounded-2xl p-4 sm:p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex items-center gap-2">
          <MapPin className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-slate-100 tracking-wide">
            Location Selection
          </h2>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-400 font-mono">
          <Compass className="h-3.5 w-3.5 text-emerald-400" />
          <span>
            {selectedName ? `${selectedName} · ` : ""}
            {selectedLat.toFixed(4)}°N, {selectedLon.toFixed(4)}°E
          </span>
        </div>
      </div>

      {/* Search + Use GPS */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
        <div className="lg:col-span-6 relative">
          <form onSubmit={handleSearch} className="flex gap-2">
            <div className="relative flex-1">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search any city, area, or landmark…"
                className="w-full rounded-xl bg-slate-900/90 border border-slate-700/70 pl-9 pr-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-cyan-400/70"
              />
            </div>
            <button
              type="submit"
              disabled={searching}
              className="rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-200 transition-colors cursor-pointer disabled:opacity-60"
            >
              {searching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Search"}
            </button>
          </form>

          {searchError && (
            <p className="mt-1.5 text-[11px] text-amber-300">{searchError}</p>
          )}

          {results.length > 0 && (
            <div className="absolute left-0 right-0 mt-1.5 z-[600] rounded-xl bg-slate-900 border border-slate-700 shadow-2xl overflow-hidden">
              {results.map((r, idx) => (
                <button
                  key={`${r.lat}-${r.lon}-${idx}`}
                  type="button"
                  onClick={() => {
                    onSelect(r.lat, r.lon, r.display_name.split(",")[0]);
                    setResults([]);
                    setQuery(r.display_name.split(",")[0]);
                  }}
                  className="w-full text-left px-3.5 py-2.5 text-xs text-slate-200 hover:bg-cyan-500/15 border-b border-slate-800 last:border-b-0 transition-colors cursor-pointer"
                >
                  <div className="truncate font-medium">{r.display_name}</div>
                  <div className="text-[10px] font-mono text-slate-400">
                    {r.lat.toFixed(4)}, {r.lon.toFixed(4)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Manual lat/lon */}
        <form onSubmit={handleManualSubmit} className="lg:col-span-4 flex gap-2">
          <input
            type="text"
            inputMode="decimal"
            value={manualLat}
            onChange={(e) => setManualLat(e.target.value)}
            aria-label="Latitude"
            placeholder="Lat"
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700/70 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-cyan-400/70"
          />
          <input
            type="text"
            inputMode="decimal"
            value={manualLon}
            onChange={(e) => setManualLon(e.target.value)}
            aria-label="Longitude"
            placeholder="Lon"
            className="w-full rounded-xl bg-slate-900/90 border border-slate-700/70 px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-cyan-400/70"
          />
          <button
            type="submit"
            className="rounded-xl bg-blue-500/20 hover:bg-blue-500/30 border border-blue-400/40 px-3 py-2 text-xs font-medium text-blue-200 whitespace-nowrap transition-colors cursor-pointer"
          >
            Go
          </button>
        </form>

        <div className="lg:col-span-2">
          <button
            type="button"
            onClick={handleUseCurrentLocation}
            disabled={locating}
            className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-400/35 px-3 py-2 text-xs font-medium text-emerald-200 transition-colors cursor-pointer disabled:opacity-60"
          >
            {locating ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Navigation className="h-3.5 w-3.5" />
            )}
            Use GPS
          </button>
        </div>
      </div>

      {coordError && <p className="text-[11px] text-amber-300">{coordError}</p>}

      {/* Preset Hyderabad neighborhoods */}
      <div className="flex flex-wrap items-center gap-2 pt-1">
        <span className="text-[11px] text-slate-500 uppercase tracking-wider mr-1">
          Hyderabad Presets
        </span>
        {HYDERABAD_PRESETS.map((preset) => {
          const isActive =
            Math.abs(selectedLat - preset.lat) < 0.002 &&
            Math.abs(selectedLon - preset.lon) < 0.002;
          return (
            <button
              key={preset.id}
              type="button"
              onClick={() => onSelect(preset.lat, preset.lon, `${preset.name}, Hyderabad`)}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium border transition-all cursor-pointer ${
                isActive
                  ? "bg-cyan-500/20 text-cyan-200 border-cyan-400/50 shadow-sm shadow-cyan-500/20"
                  : "bg-slate-900/70 text-slate-300 border-slate-700/60 hover:border-slate-500 hover:text-white"
              }`}
              title={`${preset.zone} (${preset.lat.toFixed(4)}, ${preset.lon.toFixed(4)})`}
            >
              {preset.name}
            </button>
          );
        })}
      </div>
    </section>
  );
}
