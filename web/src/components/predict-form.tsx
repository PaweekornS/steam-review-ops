"use client";

import { useState } from "react";

type Prediction = {
  label: "positive" | "negative";
  confidence: number;
  positive_probability: number;
  model_version: string;
};

const EXAMPLES = [
  "200 hours in and I still find new things. Worth every cent.",
  "Crashes on startup since the last patch. Refunded.",
  "เกมสนุกมาก เล่นกับเพื่อนได้ทั้งคืน",
  "Сервера лагают, матчмейкинг ужасный.",
];

export function PredictForm() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<Prediction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const res = await fetch("/api/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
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
    <section className="rounded-xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <label htmlFor="review" className="text-sm font-medium">
          Game review
        </label>
        <textarea
          id="review"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={5}
          maxLength={5000}
          placeholder="Write a review in any language…"
          className="w-full resize-y rounded-lg border border-zinc-300 bg-transparent p-3 text-base outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/30 dark:border-zinc-700"
        />
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setText(ex)}
              className="max-w-full truncate rounded-full border border-zinc-300 px-3 py-1 text-xs text-zinc-600 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-400 dark:hover:bg-zinc-800"
            >
              {ex}
            </button>
          ))}
        </div>
        <button
          type="submit"
          disabled={pending || text.trim().length === 0}
          className="self-start rounded-lg bg-indigo-600 px-5 py-2 font-medium text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {pending ? "Analyzing…" : "Analyze sentiment"}
        </button>
      </form>

      <div aria-live="polite" className="mt-5">
        {error && (
          <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">
            {error}
          </p>
        )}
        {result && <ResultCard result={result} />}
      </div>
    </section>
  );
}

function ResultCard({ result }: { result: Prediction }) {
  const positive = result.label === "positive";
  const pct = Math.round(result.positive_probability * 100);
  return (
    <div className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <div className="flex items-baseline justify-between">
        <p className={`text-2xl font-semibold ${positive ? "text-emerald-600" : "text-rose-600"}`}>
          {positive ? "Recommended" : "Not recommended"}
        </p>
        <p className="text-sm text-zinc-500">
          {Math.round(result.confidence * 100)}% confident
        </p>
      </div>
      <div
        className="mt-3 h-2 overflow-hidden rounded-full bg-rose-200 dark:bg-rose-900"
        role="img"
        aria-label={`${pct}% probability positive`}
      >
        <div className="h-full bg-emerald-500" style={{ width: `${pct}%` }} />
      </div>
      <div className="mt-1 flex justify-between text-xs text-zinc-500">
        <span>{pct}% positive</span>
        <span>{100 - pct}% negative</span>
      </div>
      <p className="mt-3 text-xs text-zinc-500">Model version {result.model_version}</p>
    </div>
  );
}
