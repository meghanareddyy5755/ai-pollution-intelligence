"use client";

import { MapPin, Minus, TrendingDown, TrendingUp } from "lucide-react";
import { PredictResponse, getSeverityStyle } from "@/types/pollution";
import { SourceBadge } from "./SourceBadge";

interface CurrentPollutionCardProps {
  data: PredictResponse;
}

export function CurrentPollutionCard({ data }: CurrentPollutionCardProps) {
  const sev = getSeverityStyle(data.current_pm25);

  const trendConfig =
    data.trend === "increasing"
      ? {
          label: "Increasing",
          Icon: TrendingUp,
          cls: "bg-orange-500/15 text-orange-300 border-orange-500/35",
        }
      : data.trend === "decreasing"
      ? {
          label: "Decreasing",
          Icon: TrendingDown,
          cls: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
        }
      : {
          label: "Stable",
          Icon: Minus,
          cls: "bg-cyan-500/15 text-cyan-300 border-cyan-500/35",
        };

  const TrendIcon = trendConfig.Icon;

  return (
    <div className="intel-card rounded-2xl p-5 flex flex-col justify-between relative overflow-hidden">
      {/* Subtle accent glow tied to current severity */}
      <div
        className="pointer-events-none absolute -top-14 -right-14 h-36 w-36 rounded-full blur-3xl opacity-20"
        style={{ backgroundColor: sev.color }}
      />

      <div className="space-y-3 relative z-10">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="text-[11px] font-semibold tracking-widest text-slate-400 uppercase">
              Current PM2.5
            </div>
            <div className="text-xs text-slate-500 mt-0.5 truncate max-w-[200px]">
              {data.location.name}
            </div>
          </div>
          <SourceBadge source={data.data_sources.pm25} compact />
        </div>

        <div className="flex items-baseline gap-2.5 pt-1">
          <span
            className="text-4xl sm:text-5xl font-bold font-mono tracking-tight tabular-nums"
            style={{ color: sev.color }}
          >
            {data.current_pm25.toFixed(1)}
          </span>
          <span className="text-sm font-medium text-slate-400">µg/m³</span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${sev.bgClass} ${sev.textClass} ${sev.borderClass}`}
          >
            {data.severity}
          </span>
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${trendConfig.cls}`}
          >
            <TrendIcon className="h-3.5 w-3.5" />
            {trendConfig.label}
          </span>
        </div>
      </div>

      <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between gap-2 text-xs text-slate-400 relative z-10">
        <div className="flex items-center gap-1.5 min-w-0">
          <MapPin className="h-3.5 w-3.5 text-cyan-400 shrink-0" />
          <span className="truncate">
            Nearest: <span className="text-slate-200">{data.location.nearest_station_name}</span>
          </span>
        </div>
        <span className="font-mono text-cyan-300 shrink-0">
          {data.location.nearest_station_km.toFixed(1)} km
        </span>
      </div>
    </div>
  );
}
