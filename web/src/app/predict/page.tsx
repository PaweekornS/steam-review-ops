import type { Metadata } from "next";
import { Suspense } from "react";

import { PredictForm } from "@/components/predict-form";
import { getVersions } from "@/lib/api";

export const metadata: Metadata = { title: "Try a review" };

export default function PredictPage({ searchParams }: PageProps<"/predict">) {
  return (
    <div className="rise mx-auto flex w-full max-w-3xl flex-col gap-8">
      <header>
        <h1 className="text-3xl font-medium tracking-tight">Try a review</h1>
        <p className="mt-3 text-[15px] leading-6 text-ink-2">
          Write a review the way a player would, in any language. The champion answers by
          default; pick an older version to see how it would have judged the same words.
        </p>
      </header>
      <Suspense fallback={<div className="h-96 rounded-xl border border-line bg-card" aria-busy />}>
        <Form searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function Form({ searchParams }: { searchParams: PageProps<"/predict">["searchParams"] }) {
  const [{ version }, versions] = await Promise.all([searchParams, getVersions()]);
  const options = (versions ?? []).map((v) => ({
    version: v.version,
    champion: v.champion,
    label: `${v.model_type ?? "model"}, F1 ${v.metrics.macro_f1?.toFixed(3) ?? "–"}`,
  }));
  const wanted = typeof version === "string" ? version : undefined;
  const initial = options.find((o) => o.version === wanted)?.version ?? options.find((o) => o.champion)?.version ?? null;
  return <PredictForm versions={options} initialVersion={initial} />;
}
