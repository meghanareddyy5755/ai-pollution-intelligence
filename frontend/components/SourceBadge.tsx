"use client";

import { Activity, Database, Radio, ShieldAlert } from "lucide-react";

interface SourceBadgeProps {
  source: string;
  label?: string;
  compact?: boolean;
}

export function SourceBadge({ source, label, compact = false }: SourceBadgeProps) {
  const normalized = source.toLowerCase();

  let style = "bg-slate-500/15 text-slate-300 border-slate-500/30";
  let display = label || source;
  let Icon = Database;

  if (normalized.includes("live")) {
    style = "bg-emerald-500/15 text-emerald-300 border-emerald-500/35";
    Icon = Radio;
    if (!label) {
      if (normalized === "open-meteo-live") display = "Open-Meteo Live";
      else if (normalized === "openaq-live") display = "OpenAQ Live";
      else if (normalized === "mappls-live") display = "Mappls Live";
      else if (normalized === "tomtom-live") display = "TomTom Live";
      else if (normalized === "google-routes-live") display = "Google Routes Live";
    }
  } else if (normalized.includes("cached")) {
    style = "bg-amber-500/15 text-amber-300 border-amber-500/35";
    Icon = Activity;
    if (!label) display = "Cached Weather";
  } else if (normalized.includes("proxy")) {
    style = "bg-cyan-500/15 text-cyan-300 border-cyan-500/35";
    Icon = Activity;
    if (!label) display = "Rush-Hour Proxy";
  } else if (normalized.includes("synthetic") || normalized.includes("fallback")) {
    style = "bg-amber-500/12 text-amber-200 border-amber-400/30";
    Icon = ShieldAlert;
    if (!label) {
      display =
        normalized === "weather-unavailable-fallback"
          ? "Weather Fallback"
          : "Synthetic Fallback";
    }
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium whitespace-nowrap ${style} ${
        compact ? "px-2 py-0.5 text-[10px]" : "px-2.5 py-1 text-[11px]"
      }`}
      title={`Data source: ${source}`}
    >
      <Icon className={compact ? "h-2.5 w-2.5" : "h-3 w-3"} />
      <span>{display}</span>
    </span>
  );
}
