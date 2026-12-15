"use client";

import { useEffect, useRef, useState } from "react";

import { fmtDay, fmtInt, fmtPct, fmtScore } from "@/lib/format";

export type ChartDay = {
  day: string;
  reviews: number;
  positiveRate: number | null;
  f1: number | null;
  drift: number | null;
  retrain: boolean;
  version: string | null;
};

const M = { left: 44, right: 16 };
const TOP = 10;
const F1_H = 240;
const GAP = 28;
const VOL_H = 88;
const AXIS_H = 24;
const HEIGHT = TOP + F1_H + GAP + VOL_H + AXIS_H;

function isPromotion(days: ChartDay[], i: number): boolean {
  const [prev, day] = [days[i - 1]?.version, days[i]?.version];
  return prev != null && day != null && prev !== day;
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

/**
 * Two panels on one time axis (never two y-scales): champion macro F1 per monitored day
 * on top, review volume per day below. Hover shows the day's numbers in both.
 */
export function DailyChart({ days, f1Threshold }: { days: ChartDay[]; f1Threshold: number }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);

  const plotW = Math.max(0, width - M.left - M.right);
  const band = days.length ? plotW / days.length : 0;
  const cx = (i: number) => M.left + band * (i + 0.5);

  const f1s = days.map((d) => d.f1).filter((v): v is number => v != null);
  const lo = Math.min(0.5, Math.floor((Math.min(...f1s, 1) - 0.05) * 10) / 10);
  const yF1 = (v: number) => TOP + ((1 - v) / (1 - lo)) * F1_H;
  const f1Ticks = Array.from({ length: Math.round((1 - lo) / 0.1) + 1 }, (_, k) => lo + k * 0.1);

  const maxVol = Math.max(...days.map((d) => d.reviews), 1);
  const volTop = TOP + F1_H + GAP;
  const yVol = (v: number) => volTop + VOL_H - (v / maxVol) * VOL_H;
  const barW = Math.max(2, Math.min(14, band - 2));

  // Line segments break where a day was not monitored.
  const segments: string[] = [];
  let seg = "";
  days.forEach((d, i) => {
    if (d.f1 == null) {
      if (seg) segments.push(seg);
      seg = "";
      return;
    }
    seg += `${seg ? "L" : "M"}${cx(i).toFixed(1)},${yF1(d.f1).toFixed(1)}`;
  });
  if (seg) segments.push(seg);

  const labelEvery = Math.max(1, Math.ceil(days.length / Math.max(1, Math.floor(plotW / 72))));
  const h = hover != null ? days[hover] : null;

  function onMove(e: React.PointerEvent<SVGRectElement>) {
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
    setHover(Math.min(days.length - 1, Math.max(0, Math.floor(x / band))));
  }

  return (
    <div ref={ref} className="relative">
      {width > 0 && (
        <svg width={width} height={HEIGHT} role="img" aria-label="Champion macro F1 and reviews per day">
          {f1Ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={width - M.right} y1={yF1(t)} y2={yF1(t)} stroke="var(--color-line)" />
              <text x={M.left - 10} y={yF1(t)} dy="0.32em" textAnchor="end" className="fill-ink-3 font-mono text-[11px]">
                {t.toFixed(1)}
              </text>
            </g>
          ))}
          <line
            x1={M.left} x2={width - M.right} y1={yF1(f1Threshold)} y2={yF1(f1Threshold)}
            stroke="var(--color-ink-3)" strokeDasharray="4 4"
          />
          <text x={width - M.right} y={yF1(f1Threshold) + 14} textAnchor="end" className="fill-ink-3 text-[11px]">
            Retrain below {f1Threshold.toFixed(2)}
          </text>

          {segments.map((d) => (
            <path key={d} d={d} fill="none" stroke="var(--color-ink)" strokeWidth={2} strokeLinejoin="round" />
          ))}
          {days.map((d, i) => {
            if (d.f1 == null) return null;
            const prev = days.slice(0, i).reverse().find((p) => p.version != null);
            const newChampion = d.version != null && prev != null && prev.version !== d.version;
            // Consecutive promotions sit too close for two labels side by side.
            const below = newChampion && isPromotion(days, i - 1) && cx(i) - cx(i - 1) < 24;
            return (
              <g key={d.day}>
                {d.retrain && (
                  <circle cx={cx(i)} cy={yF1(d.f1)} r={5} fill="var(--color-ink)" stroke="var(--color-card)" strokeWidth={2} />
                )}
                {newChampion && (
                  <text x={cx(i)} y={yF1(d.f1) + (below ? 20 : -12)} textAnchor="middle" className="fill-ink-2 font-mono text-[11px]">
                    v{d.version}
                  </text>
                )}
              </g>
            );
          })}
          {f1s.length === 0 && (
            <text x={M.left + plotW / 2} y={TOP + F1_H / 2} textAnchor="middle" className="fill-ink-3 text-[13px]">
              No monitored days yet
            </text>
          )}

          <line x1={M.left} x2={width - M.right} y1={volTop + VOL_H} y2={volTop + VOL_H} stroke="var(--color-line)" />
          {days.length > 0 && (
            <text x={M.left - 10} y={volTop} dy="0.32em" textAnchor="end" className="fill-ink-3 font-mono text-[11px]">
              {maxVol >= 1000 ? `${(maxVol / 1000).toFixed(1)}k` : maxVol}
            </text>
          )}
          {days.map((d, i) => {
            // One bar per day, split into recommended (base) and not recommended (top).
            const base = volTop + VOL_H;
            const total = base - yVol(d.reviews);
            const posH = total * (d.positiveRate ?? 0);
            const negH = Math.max(0, total - posH - (posH > 0 ? 2 : 0));
            const x = cx(i) - barW / 2;
            const dim = hover != null && hover !== i ? 0.45 : 1;
            return (
              <g key={d.day} opacity={dim}>
                <rect x={x} y={base - posH} width={barW} height={posH} fill="var(--color-pos)" />
                {negH > 0 && (
                  <rect x={x} y={base - total} width={barW} height={negH} rx={Math.min(2, barW / 2)} fill="var(--color-neg)" />
                )}
              </g>
            );
          })}

          {days.map((d, i) =>
            i % labelEvery === 0 ? (
              <text key={d.day} x={cx(i)} y={HEIGHT - 6} textAnchor="middle" className="fill-ink-3 font-mono text-[11px]">
                {fmtDay(d.day)}
              </text>
            ) : null,
          )}

          {h && hover != null && (
            <line x1={cx(hover)} x2={cx(hover)} y1={0} y2={volTop + VOL_H} stroke="var(--color-ink-3)" strokeWidth={1} />
          )}
          {h?.f1 != null && hover != null && (
            <circle cx={cx(hover)} cy={yF1(h.f1)} r={4} fill="var(--color-ink)" stroke="var(--color-card)" strokeWidth={2} />
          )}
          <rect
            x={M.left} y={0} width={plotW} height={volTop + VOL_H} fill="transparent"
            onPointerMove={onMove} onPointerLeave={() => setHover(null)}
          />
        </svg>
      )}

      {h && hover != null && (
        <div
          className="pointer-events-none absolute top-2 z-10 w-52 rounded-lg border border-line bg-raised p-3 text-xs shadow-lg"
          style={cx(hover) > width / 2 ? { right: width - cx(hover) + 12 } : { left: cx(hover) + 12 }}
        >
          <p className="mb-2 font-medium text-ink">{fmtDay(h.day)}</p>
          <dl className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 tabular-nums">
            <dt className="text-ink-2">Reviews</dt>
            <dd className="text-right font-mono">{fmtInt(h.reviews)}</dd>
            <dt className="text-ink-2">Recommended</dt>
            <dd className="text-right font-mono">{fmtPct(h.positiveRate)}</dd>
            {h.f1 != null && (
              <>
                <dt className="text-ink-2">Champion</dt>
                <dd className="text-right font-mono">v{h.version}</dd>
                <dt className="text-ink-2">Macro F1</dt>
                <dd className="text-right font-mono">{fmtScore(h.f1)}</dd>
                <dt className="text-ink-2">Drift share</dt>
                <dd className="text-right font-mono">{fmtScore(h.drift)}</dd>
              </>
            )}
          </dl>
          {h.f1 != null && (
            <p className={`mt-2 ${h.retrain ? "font-medium text-ink" : "text-ink-3"}`}>
              {h.retrain ? "Retrain triggered" : "Champion kept"}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
