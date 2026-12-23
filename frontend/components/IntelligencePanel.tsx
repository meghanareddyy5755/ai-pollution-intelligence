"use client";

import {
  AlertTriangle,
  BarChart3,
  BrainCircuit,
  CheckCircle2,
  Info,
  ShieldCheck,
} from "lucide-react";
import { PredictResponse } from "@/types/pollution";
import { SourceBadge } from "./SourceBadge";

interface IntelligencePanelProps {
  data: PredictResponse;
}

function MeterBar({ label, pct }: { label: string; pct: number }) {
  const color =
    pct >= 80
      ? "from-emerald-500 to-cyan-400"
      : pct >= 60
      ? "from-cyan-500 to-blue-400"
      : "from-amber-500 to-orange-400";

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-slate-400">{label}</span>
        <span className="font-mono text-slate-200">{pct}%</span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
        <div
          className={`h-full rounded-full bg-gradient-to-r ${color} transition-all duration-500`}
          style={{ width: `${Math.max(0, Math.min(100, pct))}%` }}
        />
      </div>
    </div>
  );
}

export function IntelligencePanel({ data }: IntelligencePanelProps) {
  const cb = data.confidence_breakdown;
  const mm = data.model_metrics;
  const maeGain30 = mm.baseline_mae - mm.model_mae;
  const maeGain60 = mm.baseline_mae_60m - mm.model_mae_60m;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
      {/* 1. Explanation Insight Box */}
      <div className="intel-card rounded-2xl p-5 flex flex-col justify-between space-y-4">
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-cyan-400" />
              <h2 className="text-sm font-semibold text-slate-100">
                Explanation Insight
              </h2>
            </div>
            {data.used_fallback_model && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 border border-amber-400/35 px-2 py-0.5 text-[10px] font-medium text-amber-200">
                <AlertTriangle className="h-3 w-3" />
                Fallback Model
              </span>
            )}
          </div>

          <p className="text-sm leading-relaxed text-slate-200 bg-slate-900/65 border border-slate-800/80 rounded-xl p-3.5">
            {data.explanation}
          </p>

          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            <span className="text-[10px] uppercase tracking-wider text-slate-500 mr-1">
              Sources
            </span>
            <SourceBadge source={data.data_sources.weather} compact />
            <SourceBadge source={data.data_sources.pm25} compact />
            <SourceBadge source={data.data_sources.traffic} compact />
          </div>
        </div>

        {data.data_limitations.length > 0 && (
          <div className="rounded-xl bg-amber-500/8 border border-amber-500/20 p-3 space-y-1">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-amber-200">
              <Info className="h-3.5 w-3.5 shrink-0" />
              Data Transparency &amp; Limitations
            </div>
            <ul className="list-disc list-inside text-[11px] text-amber-100/80 space-y-0.5">
              {data.data_limitations.map((note, idx) => (
                <li key={idx}>{note}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* 2. Confidence Score Card */}
      <div className="intel-card rounded-2xl p-5 flex flex-col justify-between space-y-4">
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                <h2 className="text-sm font-semibold text-slate-100">
                  Confidence Score
                </h2>
              </div>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Internal reliability estimate
              </p>
            </div>
            <div className="text-right">
              <div className="text-3xl font-bold font-mono text-cyan-300 tabular-nums">
                {data.confidence_pct}%
              </div>
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                Reliability
              </div>
            </div>
          </div>

          <div className="space-y-2.5">
            <MeterBar label="Historical Data Availability" pct={cb.historical_data_pct} />
            <MeterBar label="Nearest Station Proximity" pct={cb.station_proximity_pct} />
            <MeterBar label="Weather Feed Availability" pct={cb.weather_availability_pct} />
            <MeterBar label="ML Validation Performance" pct={cb.model_validation_pct} />
            <MeterBar label="Observation Freshness" pct={cb.freshness_pct} />
          </div>
        </div>

        <p className="text-[11px] text-slate-400 leading-relaxed pt-3 border-t border-slate-800/80">
          {cb.disclosure}
        </p>
      </div>

      {/* 3. Model Transparency Card */}
      <div className="intel-card rounded-2xl p-5 flex flex-col justify-between space-y-4">
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-blue-400" />
              <h2 className="text-sm font-semibold text-slate-100">
                Model Transparency
              </h2>
            </div>
            <span className="rounded-full bg-blue-500/15 border border-blue-400/30 px-2.5 py-0.5 text-[10px] font-semibold text-blue-200 capitalize">
              {mm.selected_model.replaceAll("_", " ")}
            </span>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div className="rounded-xl bg-slate-900/75 border border-slate-800/90 p-2.5">
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                MAE (30m)
              </div>
              <div className="text-sm font-mono font-bold text-emerald-300 mt-1 tabular-nums">
                {mm.model_mae.toFixed(2)}
              </div>
              <div className="text-[9px] text-slate-500">µg/m³</div>
            </div>
            <div className="rounded-xl bg-slate-900/75 border border-slate-800/90 p-2.5">
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                RMSE (30m)
              </div>
              <div className="text-sm font-mono font-bold text-cyan-300 mt-1 tabular-nums">
                {mm.model_rmse.toFixed(2)}
              </div>
              <div className="text-[9px] text-slate-500">µg/m³</div>
            </div>
            <div className="rounded-xl bg-slate-900/75 border border-slate-800/90 p-2.5">
              <div className="text-[10px] uppercase tracking-wider text-slate-500">
                R² Score
              </div>
              <div className="text-sm font-mono font-bold text-blue-300 mt-1 tabular-nums">
                {mm.model_r2.toFixed(3)}
              </div>
              <div className="text-[9px] text-slate-500">Chrono split</div>
            </div>
          </div>

          {/* Persistence Baseline Comparison Table */}
          <div className="rounded-xl bg-slate-900/65 border border-slate-800/80 overflow-hidden">
            <div className="px-3 py-1.5 border-b border-slate-800/80 text-[10px] tracking-wider text-slate-400 font-medium">
              VS PERSISTENCE BASELINE (MAE µg/m³)
            </div>
            <div className="divide-y divide-slate-800/60 text-xs">
              <div className="px-3 py-2 flex items-center justify-between gap-2">
                <span className="text-slate-300">+30 min</span>
                <span className="font-mono text-slate-400">
                  {mm.baseline_mae.toFixed(2)} →{" "}
                  <span className="text-emerald-300 font-semibold">
                    {mm.model_mae.toFixed(2)}
                  </span>
                </span>
                <span
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                    maeGain30 >= 0
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-amber-500/15 text-amber-300"
                  }`}
                >
                  {maeGain30 >= 0 ? `-${maeGain30.toFixed(2)}` : `+${Math.abs(maeGain30).toFixed(2)}`}
                </span>
              </div>
              <div className="px-3 py-2 flex items-center justify-between gap-2">
                <span className="text-slate-300">+60 min</span>
                <span className="font-mono text-slate-400">
                  {mm.baseline_mae_60m.toFixed(2)} →{" "}
                  <span className="text-emerald-300 font-semibold">
                    {mm.model_mae_60m.toFixed(2)}
                  </span>
                </span>
                <span
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                    maeGain60 >= 0
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-amber-500/15 text-amber-300"
                  }`}
                >
                  {maeGain60 >= 0 ? `-${maeGain60.toFixed(2)}` : `+${Math.abs(maeGain60).toFixed(2)}`}
                </span>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-start gap-1.5 text-[11px] text-slate-400 pt-3 border-t border-slate-800/80">
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
          <span>
            Evaluated on chronological holdout split. Training dataset:{" "}
            <span className="font-mono text-slate-300">{mm.dataset_source}</span>
          </span>
        </div>
      </div>
    </div>
  );
}
