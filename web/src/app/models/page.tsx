import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { VersionTag } from "@/components/version-tag";
import { getVersions, type ModelVersion } from "@/lib/api";
import { fmtDay, fmtInt, fmtPct, fmtRange, fmtScore } from "@/lib/format";

export const metadata: Metadata = { title: "Models" };

export default function ModelsPage() {
  return (
    <div className="rise flex flex-col gap-8">
      <header className="max-w-3xl">
        <h1 className="text-3xl font-medium tracking-tight">Model versions</h1>
        <p className="mt-3 text-[15px] leading-6 text-ink-2">
          Each retrain fits both candidates on the previous week of reviews and registers the
          better one. It becomes champion only if it beats the current champion on the same
          held-out day, so a version can exist without ever serving.
        </p>
      </header>
      <Suspense fallback={<div className="h-80 rounded-xl border border-line bg-card" aria-busy />}>
        <Versions />
      </Suspense>
    </div>
  );
}

async function Versions() {
  const versions = await getVersions();
  if (!versions) {
    return <Notice>Can&apos;t reach the prediction API to list models.</Notice>;
  }
  if (versions.length === 0) {
    return <Notice>No model registered yet. The bootstrap job trains the first one.</Notice>;
  }
  const champion = versions.find((v) => v.champion);
  return (
    <>
      {champion && <ChampionCard v={champion} />}
      <section className="overflow-x-auto rounded-xl border border-line bg-card">
        <table className="w-full min-w-[880px] text-sm tabular-nums">
          <thead className="text-left text-ink-3">
            <tr className="border-b border-line">
              <th className="px-5 py-3 font-normal">Version</th>
              <th className="px-3 py-3 font-normal">Model</th>
              <th className="px-3 py-3 font-normal">Trained on</th>
              <th className="px-3 py-3 text-right font-normal">Train reviews</th>
              <th className="px-3 py-3 font-normal">Held out</th>
              <th className="w-48 px-3 py-3 font-normal">Macro F1</th>
              <th className="px-3 py-3 text-right font-normal">Accuracy</th>
              <th className="px-3 py-3 text-right font-normal">F1 not recommended</th>
              <th className="px-5 py-3" />
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => (
              <tr key={v.version} className={`border-b border-line last:border-0 ${v.champion ? "bg-raised/60" : ""}`}>
                <td className="px-5 py-3"><VersionTag version={v.version} champion={v.champion} /></td>
                <td className="px-3 py-3">{v.model_type ?? "–"}</td>
                <td className="px-3 py-3 text-ink-2">{fmtRange(v.train_start, v.train_end)}</td>
                <td className="px-3 py-3 text-right font-mono">{fmtInt(v.n_train)}</td>
                <td className="px-3 py-3 text-ink-2">
                  {fmtDay(v.holdout_day)} <span className="font-mono text-ink-3">({fmtInt(v.n_holdout)})</span>
                </td>
                <td className="px-3 py-3">
                  <div className="flex items-center gap-3">
                    <span className="w-12 font-mono">{fmtScore(v.metrics.macro_f1)}</span>
                    <span className="h-1 flex-1 rounded-full bg-raised">
                      <span
                        className={`block h-full rounded-full ${v.champion ? "bg-ink" : "bg-ink-3"}`}
                        style={{ width: `${(v.metrics.macro_f1 ?? 0) * 100}%` }}
                      />
                    </span>
                  </div>
                </td>
                <td className="px-3 py-3 text-right font-mono">{fmtScore(v.metrics.accuracy)}</td>
                <td className="px-3 py-3 text-right font-mono">{fmtScore(v.metrics.f1_negative)}</td>
                <td className="px-5 py-3 text-right">
                  <Link
                    href={`/predict?version=${v.version}`}
                    className="text-xs text-ink-2 underline underline-offset-2 transition-colors hover:text-ink"
                  >
                    Try it
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <p className="text-xs text-ink-3">
        Scores come from each version&apos;s own held-out day, so compare versions trained on the
        same day for a fair read. Promotion compares them on the same day.
      </p>
    </>
  );
}

function ChampionCard({ v }: { v: ModelVersion }) {
  const facts: [string, string][] = [
    ["Model", v.model_type ?? "–"],
    ["Trained on", `${fmtInt(v.n_train)} reviews, ${fmtRange(v.train_start, v.train_end)}`],
    ["Recommended in training", fmtPct(v.positive_rate_train)],
    ["Held-out day", `${fmtDay(v.holdout_day)}, ${fmtInt(v.n_holdout)} reviews`],
    ["Registered", new Date(v.created_at).toISOString().slice(0, 16).replace("T", " ") + " UTC"],
  ];
  return (
    <section className="grid gap-6 rounded-xl border border-line bg-card p-6 md:grid-cols-[auto_1fr]">
      <div className="md:border-r md:border-line md:pr-10">
        <p className="flex items-center gap-2 text-sm text-ink-2">
          Serving now <VersionTag version={v.version} champion />
        </p>
        <p className="mt-4 font-mono text-5xl leading-none font-medium tabular-nums">{fmtScore(v.metrics.macro_f1)}</p>
        <p className="mt-2 text-sm text-ink-3">macro F1 on its held-out day</p>
      </div>
      <dl className="grid content-center gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
        {facts.map(([k, val]) => (
          <div key={k}>
            <dt className="text-ink-3">{k}</dt>
            <dd className="mt-0.5">{val}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return <p className="rounded-xl border border-line bg-card p-6 text-sm text-ink-2">{children}</p>;
}
