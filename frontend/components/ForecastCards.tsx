"use client";

import { Clock, Minus, TrendingDown, TrendingUp } from "lucide-react";
import { PredictResponse, getSeverityStyle } from "@/types/pollution";

interface ForecastCardsProps {
  data: PredictResponse;
}

function ForecastCard({
  title,
  value,
  delta,
  timestampIso,
  accentLabel,
}: {
  title: string;
  value: number;
  delta: number;
  timestampIso: string;
  accentLabel: string;
}) {
  const sev = getSeverityStyle(value);
  const absDelta = Math.abs(delta);
  const direction =
    delta >= 1.5 ? "increasing" : delta <= -1.5 ? "decreasing" : "stable";

  const deltaStyle =
    direction === "increasing"
      ? {
          cls: "text-orange-300 bg-orange-500/12 border-orange-500/30",
          Icon: TrendingUp,
          text: `+${delta.toFixed(1)} µg/m³`,
          label: "Rising",
        }
      : direction === "decreasing"
      ? {
          cls: "text-emerald-300 bg-emerald-500/12 border-emerald-500/30",
          Icon: TrendingDown,
          text: `${delta.toFixed(1)} µg/m³`,
          label: "Easing",
        }
      : {
          cls: "text-cyan-300 bg-cyan-500/12 border-cyan-500/30",
          Icon: Minus,
          text: `${delta >= 0 ? "+" : ""}${delta.toFixed(1)} µg/m³`,
          label: absDelta < 0.2 ? "Flat" : "Stable",
        };

  const Icon = deltaStyle.Icon;
  const formattedTime = new Date(timestampIso).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="intel-card rounded-2xl p-5 flex flex-col justify-between relative overflow-hidden">
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] font-semibold tracking-widest text-cyan-300/90 uppercase">
            {title}
          </span>
          <span className="rounded-md bg-slate-800/80 border border-slate-700/60 px-2 py-0.5 text-[10px] font-mono text-slate-300">
            {accentLabel}
          </span>
        </div>

        <div className="flex items-baseline gap-2">
          <span className="text-3xl sm:text-4xl font-bold font-mono text-slate-50 tabular-nums">
            {value.toFixed(1)}
          </span>
          <span className="text-xs font-medium text-slate-400">µg/m³</span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${deltaStyle.cls}`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{deltaStyle.text}</span>
            <span className="opacity-75">· {deltaStyle.label}</span>
          </span>
        </div>
      </div>

      <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
        <div className="flex items-center gap-1.5">
          <Clock className="h-3.5 w-3.5 text-slate-500" />
          <span className="font-mono">{formattedTime}</span>
        </div>
        <span className="text-[11px]" style={{ color: sev.color }}>
          {sev.label}
        </span>
      </div>
    </div>
  );
}

export function ForecastCards({ data }: ForecastCardsProps) {
  return (
    <>
      <ForecastCard
        title="30-Minute Forecast"
        value={data.forecast_30m_pm25}
        delta={data.forecast_30m_change}
        timestampIso={data.forecast_30m_iso}
        accentLabel="T + 30m"
      />
      <ForecastCard
        title="60-Minute Forecast"
        value={data.forecast_60m_pm25}
        delta={data.forecast_60m_change}
        timestampIso={data.forecast_60m_iso}
        accentLabel="T + 60m"
      />
    </>
  );
}
