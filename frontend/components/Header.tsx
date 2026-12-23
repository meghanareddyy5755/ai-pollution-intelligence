"use client";

import { RefreshCw, Wind } from "lucide-react";
import { DataSourcesInfo } from "@/types/pollution";
import { SourceBadge } from "./SourceBadge";

interface HeaderProps {
  lastUpdated: Date | null;
  refreshing: boolean;
  onRefresh: () => void;
  sources?: DataSourcesInfo;
  backendHealthy?: boolean;
}

export function Header({
  lastUpdated,
  refreshing,
  onRefresh,
  sources,
  backendHealthy = true,
}: HeaderProps) {
  const formattedTime = lastUpdated
    ? lastUpdated.toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })
    : "—";

  return (
    <header className="border-b border-slate-800/80 bg-[#070d1b]/85 backdrop-blur-md sticky top-0 z-[500]">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-3.5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        {/* Brand */}
        <div className="flex items-center gap-3.5">
          <div className="relative h-10 w-10 rounded-xl bg-gradient-to-br from-cyan-500/25 via-blue-500/20 to-emerald-500/25 border border-cyan-400/35 flex items-center justify-center shadow-lg shadow-cyan-950/40">
            <Wind className="h-5 w-5 text-cyan-300" />
            <span
              className={`absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-[#070d1b] ${
                backendHealthy ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
          </div>
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-base sm:text-lg font-semibold tracking-wider text-slate-50">
                AI POLLUTION INTELLIGENCE
              </h1>
              <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-emerald-500/12 border border-emerald-500/30 px-2 py-0.5 text-[10px] font-medium text-emerald-300 uppercase tracking-wider">
                <span className="relative flex h-1.5 w-1.5">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                  <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-emerald-400" />
                </span>
                Live Engine
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Location-Based Pollution Estimation &amp; Forecasting
            </p>
          </div>
        </div>

        {/* Status & Controls */}
        <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
          {sources && (
            <div className="hidden md:flex items-center gap-1.5 pr-2 border-r border-slate-800">
              <SourceBadge source={sources.weather} compact />
              <SourceBadge source={sources.pm25} compact />
              <SourceBadge source={sources.traffic} compact />
            </div>
          )}

          <div className="text-right leading-tight">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">
              Last Updated
            </div>
            <div className="text-xs font-mono text-slate-300 tabular-nums">
              {formattedTime}
            </div>
          </div>

          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/35 px-3 py-1.5 text-xs font-medium text-cyan-200 transition-colors disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>
    </header>
  );
}
