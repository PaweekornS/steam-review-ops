import { Suspense } from "react";

import { DailyChart, type ChartDay } from "@/components/daily-chart";
import { VersionTag } from "@/components/version-tag";
import { getOverview, getVersions } from "@/lib/api";
import { fmtDay, fmtInt, fmtPct, fmtScore } from "@/lib/format";

export default function OverviewPage() {
  return (
    <div className="rise flex flex-col gap-10">
      <header className="max-w-3xl">
        <h1 className="text-3xl font-medium tracking-tight">Steam review sentiment, retrained when it drifts</h1>
        <p className="mt-3 text-[15px] leading-6 text-ink-2">
          Every night Airflow pulls yesterday&apos;s reviews for eight Steam games, in whatever
          language players wrote them. Evidently compares them with the champion&apos;s training
          data, and a challenger replaces the champion only if it scores higher on the same day.
        </p>
      </header>
      <Suspense fallback={<Placeholder />}>
        <Dashboard />
      </Suspense>
      <Pipeline />
    </div>
  );
}

async function Dashboard() {
  const [overview, versions] = await Promise.all([getOverview(), getVersions()]);
  if (!overview) {
    return (
      <p className="rounded-xl border border-line bg-card p-6 text-sm text-ink-2">
        Can&apos;t reach the prediction API, so there is nothing to show yet. Start the stack with{" "}
        <code className="font-mono text-ink">docker compose up -d</code>.
      </p>
    );
  }

  const { days, games, thresholds } = overview;
  const monitored = days.filter((d) => d.monitoring);
  const latest = monitored.at(-1)?.monitoring ?? null;
  const champion = versions?.find((v) => v.champion) ?? null;
  const total = days.reduce((n, d) => n + d.reviews, 0);
  const retrains = monitored.filter((d) => d.monitoring!.retrain).length;
  const chartDays: ChartDay[] = days.map((d) => ({
    day: d.day,
    reviews: d.reviews,
    positiveRate: d.positive_rate,
    f1: d.monitoring?.champion_macro_f1 ?? null,
    drift: d.monitoring?.drift_share ?? null,
    retrain: d.monitoring?.retrain ?? false,
    version: d.monitoring?.champion_version ?? null,
  }));
  const topGame = Math.max(...games.map((g) => g.reviews), 1);

  return (
    <>
      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Reviews in the lake" value={fmtInt(total)}>
          {days.length ? `${days.length} days, ${fmtDay(days[0].day)} – ${fmtDay(days.at(-1)!.day)}` : "No data yet"}
        </Stat>
        <Stat label="Champion macro F1" value={fmtScore(champion?.metrics.macro_f1)}>
          {champion ? (
            <span className="flex items-center gap-2">
              <VersionTag version={champion.version} champion /> {champion.model_type}, held out{" "}
              {fmtDay(champion.holdout_day)}
            </span>
          ) : (
            "Training the first model"
          )}
        </Stat>
        <Stat label="Retrains triggered" value={fmtInt(retrains)}>
          out of {monitored.length} monitored days
        </Stat>
        <Stat label="Latest drift share" value={fmtScore(latest?.drift_share)}>
          retrain above {thresholds.drift.toFixed(2)}
        </Stat>
      </section>

      <section className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="rounded-xl border border-line bg-card p-5">
          <h2 className="text-[15px] font-medium">Champion on each new day</h2>
          <p className="mt-1 text-sm text-ink-2">
            Macro F1 of the serving model on reviews it has never seen. Dots mark days that
            triggered a retrain. Below, each day&apos;s reviews by verdict.
          </p>
          <Legend />
          <div className="mt-6">
            <DailyChart days={chartDays} f1Threshold={thresholds.f1} />
          </div>
        </div>

        <div className="rounded-xl border border-line bg-card p-5">
          <h2 className="text-[15px] font-medium">Reviews by game</h2>
          <p className="mt-1 text-sm text-ink-2">Count and share recommended</p>
          <ul className="mt-4 flex flex-col gap-3">
            {games.map((g) => (
              <li key={g.app_id} className="text-sm">
                <div className="flex justify-between gap-4">
                  <span className="truncate">{g.name}</span>
                  <span className="font-mono text-ink-2 tabular-nums">
                    {fmtInt(g.reviews)} <span className="text-ink-3">· {fmtPct(g.positive_rate)}</span>
                  </span>
                </div>
                <div className="mt-1.5 flex h-1.5 gap-0.5" style={{ width: `${(g.reviews / topGame) * 100}%` }}>
                  <div className="rounded-l-full bg-pos" style={{ width: `${g.positive_rate * 100}%` }} />
                  <div className="flex-1 rounded-r-full bg-neg" />
                </div>
              </li>
            ))}
            {games.length === 0 && <li className="text-sm text-ink-3">No reviews ingested yet</li>}
          </ul>
        </div>
      </section>

      <section className="rounded-xl border border-line bg-card">
        <h2 className="px-5 pt-5 text-[15px] font-medium">Recent monitoring decisions</h2>
        {monitored.length === 0 ? (
          <p className="p-5 text-sm text-ink-3">
            Nothing monitored yet. Unpause the <code className="font-mono">steam_daily</code> DAG or
            replay past days with an Airflow backfill.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="mt-3 w-full text-sm tabular-nums">
              <thead className="text-left text-ink-3">
                <tr className="border-b border-line">
                  <th className="px-5 py-2 font-normal">Day</th>
                  <th className="px-3 py-2 font-normal">Champion</th>
                  <th className="px-3 py-2 text-right font-normal">Reviews</th>
                  <th className="px-3 py-2 text-right font-normal">Macro F1</th>
                  <th className="px-3 py-2 text-right font-normal">Drift share</th>
                  <th className="px-5 py-2 font-normal">Decision</th>
                </tr>
              </thead>
              <tbody>
                {monitored.slice(-8).reverse().map((d) => {
                  const m = d.monitoring!;
                  return (
                    <tr key={d.day} className="border-b border-line last:border-0">
                      <td className="px-5 py-2.5 font-mono text-ink-2">{fmtDay(d.day)}</td>
                      <td className="px-3 py-2.5"><VersionTag version={m.champion_version} /></td>
                      <td className="px-3 py-2.5 text-right font-mono">{fmtInt(d.reviews)}</td>
                      <td className={`px-3 py-2.5 text-right font-mono ${m.champion_macro_f1 < thresholds.f1 ? "font-semibold text-ink" : "text-ink-2"}`}>
                        {fmtScore(m.champion_macro_f1)}
                      </td>
                      <td className={`px-3 py-2.5 text-right font-mono ${m.drift_share > thresholds.drift ? "font-semibold text-ink" : "text-ink-2"}`}>
                        {fmtScore(m.drift_share)}
                      </td>
                      <td className="px-5 py-2.5 text-ink-2">
                        {m.retrain ? (
                          <span className="text-ink">Retrain: {m.reasons.join(", ")}</span>
                        ) : (
                          "Keep champion"
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

function Legend() {
  return (
    <div className="mt-3 flex gap-4 text-xs text-ink-2">
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 rounded-full bg-ink" />Champion macro F1</span>
      <span className="flex items-center gap-1.5"><span className="size-2 rounded-sm bg-pos" />Recommended</span>
      <span className="flex items-center gap-1.5"><span className="size-2 rounded-sm bg-neg" />Not recommended</span>
    </div>
  );
}

function Stat({ label, value, children }: { label: string; value: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-line bg-card p-5">
      <p className="text-sm text-ink-2">{label}</p>
      <p className="mt-3 font-mono text-[28px] leading-none font-medium tabular-nums">{value}</p>
      <div className="mt-3 text-xs text-ink-3">{children}</div>
    </div>
  );
}

function Placeholder() {
  return (
    <div className="flex flex-col gap-4" aria-busy>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => <div key={i} className="h-[118px] rounded-xl border border-line bg-card" />)}
      </div>
      <div className="h-[480px] rounded-xl border border-line bg-card" />
    </div>
  );
}

const STEPS = [
  { name: "Ingest", tool: "Airflow", href: "http://localhost:8080", text: "Pages through the Steam reviews API one game at a time, a second apart, and writes a parquet file per game and day." },
  { name: "Prepare", tool: "pandas, Pandera", text: "Checks the schema, strips BBCode and links, drops duplicates and labels each review by its thumbs up." },
  { name: "Monitor", tool: "Evidently", text: "Scores the champion on the new day and measures drift in length, language, label and model score." },
  { name: "Train", tool: "MLflow", href: "http://localhost:5000", text: "On drift or low F1, fits TF-IDF with logistic regression and XGBoost on the last week and registers the winner." },
  { name: "Serve", tool: "Grafana", href: "http://localhost:3001", text: "Answers predictions from the champion, picks up a new one within 15 seconds and exports Prometheus metrics." },
];

function Pipeline() {
  return (
    <section>
      <h2 className="text-[15px] font-medium">What runs behind this page</h2>
      <ol className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {STEPS.map((s, i) => (
          <li key={s.name} className="flex flex-col rounded-xl border border-line bg-card p-5">
            <p className="font-mono text-xs text-ink-3">0{i + 1}</p>
            <p className="mt-2 font-medium">{s.name}</p>
            <p className="mt-2 flex-1 text-sm leading-5 text-ink-2">{s.text}</p>
            {s.href ? (
              <a href={s.href} className="mt-4 text-xs text-ink-2 underline underline-offset-2 transition-colors hover:text-ink">
                Open {s.tool}
              </a>
            ) : (
              <p className="mt-4 text-xs text-ink-3">{s.tool}</p>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
