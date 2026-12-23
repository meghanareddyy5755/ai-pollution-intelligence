"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity } from "lucide-react";
import { PredictResponse } from "@/types/pollution";

interface ForecastChartProps {
  data: PredictResponse;
}

interface ChartPoint {
  label: string;
  timeText: string;
  pm25: number;
  kind: "Current" | "Forecast";
  delta: number;
}

function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function CustomTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartPoint }>;
}) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0].payload;
  return (
    <div className="rounded-xl bg-[#0b1222]/95 border border-cyan-500/35 px-3.5 py-2.5 shadow-xl text-xs">
      <div className="flex items-center justify-between gap-4 mb-1">
        <span className="font-semibold text-slate-100">{pt.label}</span>
        <span
          className={`text-[10px] px-1.5 py-0.5 rounded font-medium ${
            pt.kind === "Current"
              ? "bg-emerald-500/20 text-emerald-300"
              : "bg-cyan-500/20 text-cyan-300"
          }`}
        >
          {pt.kind}
        </span>
      </div>
      <div className="font-mono text-base font-bold text-white">
        {pt.pm25.toFixed(1)} µg/m³
      </div>
      <div className="text-[11px] text-slate-400 mt-0.5 flex items-center justify-between gap-3">
        <span>{pt.timeText}</span>
        {pt.kind === "Forecast" && (
          <span className={pt.delta >= 0 ? "text-orange-300" : "text-emerald-300"}>
            {pt.delta >= 0 ? "+" : ""}
            {pt.delta.toFixed(1)} vs now
          </span>
        )}
      </div>
    </div>
  );
}

export function ForecastChart({ data }: ForecastChartProps) {
  // Strictly 3 data points from backend prediction — zero fabricated intermediate values
  const chartData: ChartPoint[] = [
    {
      label: "Now",
      timeText: formatClock(data.timestamp_iso),
      pm25: data.current_pm25,
      kind: "Current",
      delta: 0,
    },
    {
      label: "+30 min",
      timeText: formatClock(data.forecast_30m_iso),
      pm25: data.forecast_30m_pm25,
      kind: "Forecast",
      delta: data.forecast_30m_change,
    },
    {
      label: "+60 min",
      timeText: formatClock(data.forecast_60m_iso),
      pm25: data.forecast_60m_pm25,
      kind: "Forecast",
      delta: data.forecast_60m_change,
    },
  ];

  const vals = chartData.map((d) => d.pm25);
  const minVal = Math.max(0, Math.floor(Math.min(...vals) - 8));
  const maxVal = Math.ceil(Math.max(...vals) + 8);

  return (
    <div className="intel-card rounded-2xl p-4 sm:p-5 flex flex-col justify-between h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Pollution Forecast Trajectory
          </h2>
        </div>
        <div className="flex items-center gap-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
            Current
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full border-2 border-cyan-400 bg-[#0b1222]" />
            ML Forecast
          </span>
        </div>
      </div>

      <div className="h-[240px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={chartData}
            margin={{ top: 18, right: 24, left: -8, bottom: 8 }}
          >
            <defs>
              <linearGradient id="pm25Stroke" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#10b981" />
                <stop offset="50%" stopColor="#06b6d4" />
                <stop offset="100%" stopColor="#3b82f6" />
              </linearGradient>
            </defs>
            <CartesianGrid
              stroke="rgba(148,163,184,0.12)"
              strokeDasharray="3 4"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              stroke="#64748b"
              tick={{ fill: "#cbd5e1", fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: "rgba(148,163,184,0.2)" }}
            />
            <YAxis
              domain={[minVal, maxVal]}
              stroke="#64748b"
              tick={{ fill: "#94a3b8", fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              unit=" "
            />
            <Tooltip content={<CustomTooltip />} />
            <ReferenceLine
              y={data.current_pm25}
              stroke="#10b981"
              strokeDasharray="4 4"
              strokeOpacity={0.65}
              label={{
                value: `Current ${data.current_pm25.toFixed(1)}`,
                position: "insideTopRight",
                fill: "#6ee7b7",
                fontSize: 10,
              }}
            />
            <Line
              type="monotone"
              dataKey="pm25"
              stroke="url(#pm25Stroke)"
              strokeWidth={3}
              strokeDasharray="6 4"
              activeDot={{ r: 7, fill: "#38bdf8", stroke: "#0b1222", strokeWidth: 2 }}
              dot={(props: { cx?: number; cy?: number; index?: number; payload?: ChartPoint }) => {
                const { cx, cy, index, payload } = props;
                if (cx === undefined || cy === undefined) return <g key={index} />;
                const isCurrent = payload?.kind === "Current";
                return (
                  <g key={`dot-${index}`}>
                    <circle
                      cx={cx}
                      cy={cy}
                      r={isCurrent ? 6.5 : 6}
                      fill={isCurrent ? "#10b981" : "#0b1222"}
                      stroke={isCurrent ? "#a7f3d0" : "#38bdf8"}
                      strokeWidth={2.5}
                    />
                    <text
                      x={cx}
                      y={cy - 14}
                      textAnchor="middle"
                      fill="#f1f5f9"
                      fontSize={11}
                      fontWeight={600}
                    >
                      {payload?.pm25.toFixed(1)}
                    </text>
                  </g>
                );
              }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-2 pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
        <span>
          Displays exact model outputs: Current, +30m, and +60m (no interpolated points fabricated).
        </span>
        <span className="font-mono text-slate-300">
          {formatClock(data.timestamp_iso)} → {formatClock(data.forecast_60m_iso)}
        </span>
      </div>
    </div>
  );
}
