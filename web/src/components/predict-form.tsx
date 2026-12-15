"use client";

import { useState } from "react";

import { VersionTag } from "@/components/version-tag";

type Prediction = {
  label: "positive" | "negative";
  confidence: number;
  positive_probability: number;
  model_version: string;
  champion: boolean;
};

export type VersionOption = { version: string; champion: boolean; label: string };

const EXAMPLES = [
  "200 hours in and I still find new things. Worth every cent.",
  "Crashes on startup since the last patch. Refunded.",
  "เกมสนุกมาก เล่นกับเพื่อนได้ทั้งคืน",
  "Сервера лагают, матчмейкинг ужасный.",
];

export function PredictForm({
  versions,
  initialVersion,
}: {
  versions: VersionOption[];
  initialVersion: string | null;
}) {
  const [text, setText] = useState("");
  const [version, setVersion] = useState(initialVersion);
  const [result, setResult] = useState<Prediction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const selected = versions.find((v) => v.version === version);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const res = await fetch("/api/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // The champion is asked for by alias, so a promotion mid-session is picked up.
        body: JSON.stringify({ text, model_version: selected?.champion ? null : version }),
      });
      const body = await res.json();
      if (!res.ok) {
        setResult(null);
        setError(body.error ?? "Something went wrong");
      } else {
        setResult(body as Prediction);
      }
    } catch {
      setError("Network error. Check your connection.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="rounded-xl border border-line bg-card p-6">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div className="flex flex-col gap-2">
          <label htmlFor="review" className="text-sm text-ink-2">
            Review
          </label>
          <textarea
            id="review"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={5}
            maxLength={5000}
            placeholder="What did you think of the game?"
            className="w-full resize-y rounded-lg border border-line bg-page p-3 text-[15px] leading-6 placeholder:text-ink-3 focus:border-ink-3 focus:outline-none"
          />
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => setText(ex)}
                className="max-w-full truncate rounded-md border border-line px-2.5 py-1 text-xs text-ink-2 transition-colors duration-150 hover:bg-raised hover:text-ink"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-4 border-t border-line pt-4">
          <div className="flex flex-col gap-2">
            <label htmlFor="version" className="text-sm text-ink-2">
              Model
            </label>
            <select
              id="version"
              value={version ?? ""}
              onChange={(e) => setVersion(e.target.value)}
              disabled={versions.length === 0}
              className="h-9 min-w-64 rounded-lg border border-line bg-page px-3 font-mono text-sm focus:border-ink-3 focus:outline-none"
            >
              {versions.length === 0 && <option value="">No model yet</option>}
              {versions.map((v) => (
                <option key={v.version} value={v.version}>
                  v{v.version} {v.champion ? "· champion · " : "· "}
                  {v.label}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={pending || text.trim().length === 0}
            className="h-10 rounded-lg bg-ink px-5 text-sm font-medium text-page transition-[background-color,transform] duration-150 hover:bg-ink/85 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {pending ? "Reading…" : "Read the review"}
          </button>
        </div>
      </form>

      <div aria-live="polite">
        {error && (
          <p className="mt-6 rounded-lg border border-neg/30 bg-neg/10 p-3 text-sm text-ink">{error}</p>
        )}
        {result && <Verdict result={result} />}
      </div>
    </section>
  );
}

function Verdict({ result }: { result: Prediction }) {
  const positive = result.label === "positive";
  const pct = Math.round(result.positive_probability * 100);
  return (
    <div className="rise mt-6 rounded-lg border border-line bg-raised/50 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className={`text-2xl font-medium ${positive ? "text-pos" : "text-neg"}`}>
          {positive ? "Recommended" : "Not recommended"}
        </p>
        <p className="font-mono text-sm text-ink-2 tabular-nums">
          {Math.round(result.confidence * 100)}% sure
        </p>
      </div>
      <div className="mt-4 flex h-2 gap-0.5" role="img" aria-label={`${pct}% recommended, ${100 - pct}% not recommended`}>
        {pct > 0 && <div className="rounded-l-full bg-pos" style={{ width: `${pct}%` }} />}
        {pct < 100 && <div className="flex-1 rounded-r-full bg-neg" />}
      </div>
      <div className="mt-2 flex justify-between font-mono text-xs text-ink-3 tabular-nums">
        <span>{pct}% recommended</span>
        <span>{100 - pct}% not</span>
      </div>
      <p className="mt-4 flex items-center gap-2 text-xs text-ink-3">
        Answered by <VersionTag version={result.model_version} champion={result.champion} />
      </p>
    </div>
  );
}
