"use client";

import { useEffect } from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { Layers, Radio } from "lucide-react";
import { Station, getSeverityStyle } from "@/types/pollution";

interface PollutionMapProps {
  selectedLat: number;
  selectedLon: number;
  selectedName?: string;
  currentPm25?: number;
  nearestStationName?: string;
  nearestStationKm?: number;
  stations: Station[];
  isSyntheticFallback?: boolean;
  onSelectLocation: (lat: number, lon: number, name?: string) => void;
}

function MapClickHandler({
  onSelectLocation,
}: {
  onSelectLocation: (lat: number, lon: number, name?: string) => void;
}) {
  useMapEvents({
    click(e) {
      onSelectLocation(
        Number(e.latlng.lat.toFixed(5)),
        Number(e.latlng.lng.toFixed(5)),
        `Map Pin (${e.latlng.lat.toFixed(4)}, ${e.latlng.lng.toFixed(4)})`
      );
    },
  });
  return null;
}

function RecenterMap({ lat, lon }: { lat: number; lon: number }) {
  const map = useMap();
  useEffect(() => {
    map.setView([lat, lon], map.getZoom(), { animate: true });
  }, [lat, lon, map]);
  return null;
}

const LEGEND_ITEMS = [
  { label: "Good (0–12)", color: "#10b981" },
  { label: "Moderate (12–35)", color: "#06b6d4" },
  { label: "Sensitive (35–55)", color: "#f59e0b" },
  { label: "Unhealthy (55–150)", color: "#f97316" },
  { label: "Very Unhealthy (150–250)", color: "#ef4444" },
  { label: "Hazardous (250+)", color: "#a855f7" },
];

export function PollutionMap({
  selectedLat,
  selectedLon,
  selectedName,
  currentPm25,
  nearestStationName,
  nearestStationKm,
  stations,
  isSyntheticFallback = true,
  onSelectLocation,
}: PollutionMapProps) {
  const nearestStation =
    stations.find((s) => s.name === nearestStationName) || stations[0] || null;

  const selectedStyle = getSeverityStyle(currentPm25 ?? 50);

  return (
    <div className="intel-card rounded-2xl overflow-hidden flex flex-col h-full min-h-[420px]">
      <div className="px-4 sm:px-5 py-3 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Interactive Pollution Map
          </h2>
          <span className="text-[11px] text-slate-400 hidden sm:inline">
            · Click anywhere to inspect
          </span>
        </div>

        <div className="flex items-center gap-2 text-[11px]">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 border ${
              isSyntheticFallback
                ? "bg-amber-500/12 text-amber-200 border-amber-400/30"
                : "bg-emerald-500/15 text-emerald-300 border-emerald-500/35"
            }`}
          >
            <Radio className="h-3 w-3" />
            {isSyntheticFallback ? "Dashed ring = Synthetic Station" : "Solid ring = Live OpenAQ"}
          </span>
        </div>
      </div>

      <div className="relative flex-1 min-h-[340px]">
        <MapContainer
          center={[selectedLat, selectedLon]}
          zoom={12}
          scrollWheelZoom={true}
          className="h-full w-full min-h-[340px] z-10"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            className="dark-map-tiles"
          />

          <MapClickHandler onSelectLocation={onSelectLocation} />
          <RecenterMap lat={selectedLat} lon={selectedLon} />

          {/* Dashed tether to nearest monitoring station */}
          {nearestStation && (
            <Polyline
              positions={[
                [selectedLat, selectedLon],
                [nearestStation.lat, nearestStation.lon],
              ]}
              pathOptions={{
                color: "#38bdf8",
                weight: 1.5,
                dashArray: "5 6",
                opacity: 0.7,
              }}
            />
          )}

          {/* Monitoring station markers */}
          {stations.map((station) => {
            const st = getSeverityStyle(station.pm25);
            return (
              <CircleMarker
                key={station.id}
                center={[station.lat, station.lon]}
                radius={station.is_synthetic ? 9 : 11}
                pathOptions={{
                  color: station.is_synthetic ? "#fbbf24" : "#34d399",
                  weight: 2,
                  dashArray: station.is_synthetic ? "3 3" : undefined,
                  fillColor: st.color,
                  fillOpacity: 0.75,
                }}
              >
                <Popup>
                  <div className="min-w-[180px] space-y-1.5 text-xs">
                    <div className="font-semibold text-slate-100 flex items-center justify-between gap-2">
                      <span>{station.name}</span>
                      <span
                        className="text-[10px] px-1.5 py-0.5 rounded font-medium"
                        style={{
                          backgroundColor: `${st.color}25`,
                          color: st.color,
                        }}
                      >
                        {station.is_synthetic ? "Synthetic" : "Live"}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400">{station.zone}</div>
                    <div className="text-base font-bold font-mono" style={{ color: st.color }}>
                      {station.pm25.toFixed(1)} µg/m³
                    </div>
                    <div className="text-[11px] text-slate-300">
                      Category: <span className="font-medium">{station.severity}</span>
                    </div>
                    {station.distance_km !== null && (
                      <div className="text-[11px] text-slate-400">
                        Distance: {station.distance_km.toFixed(2)} km from selection
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        onSelectLocation(station.lat, station.lon, `${station.name}, Hyderabad`)
                      }
                      className="mt-1 w-full rounded-md bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400/40 px-2 py-1 text-[11px] text-cyan-200 font-medium cursor-pointer"
                    >
                      Predict Here
                    </button>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}

          {/* Selected target location marker */}
          <CircleMarker
            center={[selectedLat, selectedLon]}
            radius={14}
            pathOptions={{
              color: "#38bdf8",
              weight: 3,
              fillColor: selectedStyle.color,
              fillOpacity: 0.35,
            }}
          >
            <Popup>
              <div className="space-y-1 text-xs min-w-[170px]">
                <div className="font-semibold text-cyan-300">Selected Location</div>
                <div className="text-slate-100">{selectedName || "Target Point"}</div>
                <div className="font-mono text-[11px] text-slate-400">
                  {selectedLat.toFixed(4)}°N, {selectedLon.toFixed(4)}°E
                </div>
                {currentPm25 !== undefined && (
                  <div className="text-sm font-bold font-mono text-white pt-0.5">
                    Est. PM2.5: {currentPm25.toFixed(1)} µg/m³
                  </div>
                )}
                {nearestStationName && nearestStationKm !== undefined && (
                  <div className="text-[11px] text-slate-400">
                    Nearest: {nearestStationName} ({nearestStationKm.toFixed(1)} km)
                  </div>
                )}
              </div>
            </Popup>
          </CircleMarker>
        </MapContainer>

        {/* Nearest station floating readout */}
        {nearestStationName && nearestStationKm !== undefined && (
          <div className="absolute top-3 right-3 z-[400] rounded-xl bg-[#070d1b]/90 border border-slate-700/70 backdrop-blur-md px-3 py-2 text-[11px] shadow-lg pointer-events-none">
            <div className="text-slate-400 uppercase tracking-wider text-[9px]">
              Nearest Station
            </div>
            <div className="text-slate-100 font-medium">{nearestStationName}</div>
            <div className="text-cyan-300 font-mono">{nearestStationKm.toFixed(2)} km away</div>
          </div>
        )}
      </div>

      {/* Severity legend */}
      <div className="px-4 py-2.5 border-t border-slate-800/80 bg-[#070c18]/80 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px]">
        <span className="text-slate-500 tracking-wider text-[10px] font-medium">
          PM2.5 (µg/m³)
        </span>
        {LEGEND_ITEMS.map((item) => (
          <div key={item.label} className="flex items-center gap-1.5 text-slate-300">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: item.color }}
            />
            <span>{item.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
