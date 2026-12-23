"use client";

import { Car, Droplets, Navigation2, Thermometer, Wind } from "lucide-react";
import { PredictResponse } from "@/types/pollution";
import { SourceBadge } from "./SourceBadge";

interface DriversPanelProps {
  data: PredictResponse;
}

function compassLabel(deg: number): string {
  const dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  return dirs[Math.round(((deg % 360) + 360) % 360 / 45) % 8];
}

export function DriversPanel({ data }: DriversPanelProps) {
  const { drivers, data_sources } = data;
  const windCardinal = compassLabel(drivers.wind_direction_deg);

  const metrics = [
    {
      label: "Temperature",
      value: `${drivers.temperature_c.toFixed(1)}°C`,
      sub: "Ambient thermal level",
      Icon: Thermometer,
      color: "text-amber-300 bg-amber-500/12 border-amber-500/25",
    },
    {
      label: "Humidity",
      value: `${Math.round(drivers.humidity_pct)}%`,
      sub: drivers.humidity_pct >= 68 ? "High particle retention" : "Normal moisture band",
      Icon: Droplets,
      color: "text-blue-300 bg-blue-500/12 border-blue-500/25",
    },
    {
      label: "Wind Speed",
      value: `${drivers.wind_speed_kmh.toFixed(1)} km/h`,
      sub: drivers.wind_speed_kmh < 7.5 ? "Low dispersion" : drivers.wind_speed_kmh >= 14 ? "Good ventilation" : "Moderate breeze",
      Icon: Wind,
      color: "text-cyan-300 bg-cyan-500/12 border-cyan-500/25",
    },
    {
      label: "Wind Direction",
      value: `${Math.round(drivers.wind_direction_deg)}° ${windCardinal}`,
      sub: "Bearing from north",
      Icon: Navigation2,
      color: "text-emerald-300 bg-emerald-500/12 border-emerald-500/25",
      rotateDeg: drivers.wind_direction_deg,
    },
  ];

  const trafficColor =
    drivers.traffic_multiplier >= 1.55
      ? "text-red-300 border-red-500/35 bg-red-500/12"
      : drivers.traffic_multiplier >= 1.3
      ? "text-orange-300 border-orange-500/35 bg-orange-500/12"
      : drivers.traffic_multiplier >= 1.08
      ? "text-amber-300 border-amber-500/35 bg-amber-500/12"
      : "text-emerald-300 border-emerald-500/35 bg-emerald-500/12";

  return (
    <div className="intel-card rounded-2xl p-4 sm:p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-100">
          Environmental &amp; Traffic Drivers
        </h2>
        <div className="flex items-center gap-1.5">
          <SourceBadge source={data_sources.weather} compact />
          <SourceBadge source={data_sources.traffic} compact />
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {metrics.map((m) => {
          const Icon = m.Icon;
          return (
            <div
              key={m.label}
              className="rounded-xl bg-slate-900/75 border border-slate-800/90 p-3.5 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="text-[11px] text-slate-400 font-medium">
                  {m.label}
                </span>
                <div className={`h-7 w-7 rounded-lg border flex items-center justify-center ${m.color}`}>
                  <Icon
                    className="h-3.5 w-3.5"
                    style={
                      m.rotateDeg !== undefined
                        ? { transform: `rotate(${m.rotateDeg}deg)` }
                        : undefined
                    }
                  />
                </div>
              </div>
              <div className="text-lg font-bold font-mono text-slate-100 tabular-nums">
                {m.value}
              </div>
              <div className="text-[10px] text-slate-500 mt-1">{m.sub}</div>
            </div>
          );
        })}

        {/* Traffic multiplier card */}
        <div className="col-span-2 lg:col-span-1 rounded-xl bg-slate-900/75 border border-slate-800/90 p-3.5 flex flex-col justify-between">
          <div className="flex items-center justify-between gap-2 mb-2">
            <span className="text-[11px] text-slate-400 font-medium">Traffic Index</span>
            <div className={`h-7 w-7 rounded-lg border flex items-center justify-center ${trafficColor}`}>
              <Car className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-lg font-bold font-mono text-slate-100 tabular-nums">
            {drivers.traffic_multiplier.toFixed(2)}×
          </div>
          <div className="text-[10px] text-slate-400 mt-1 truncate">
            {drivers.traffic_label}
            {data_sources.traffic === "rush-hour-proxy" ? " (proxy)" : ""}
          </div>
        </div>
      </div>
    </div>
  );
}
