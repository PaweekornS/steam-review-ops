import { Suspense } from "react";

import { ModelInfoCard, ModelInfoSkeleton } from "@/components/model-info-card";
import { PredictForm } from "@/components/predict-form";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-12">
      <header className="mb-8">
        <h1 className="text-3xl font-semibold tracking-tight">Game review sentiment</h1>
        <p className="mt-2 max-w-2xl text-zinc-600 dark:text-zinc-400">
          Paste a game review in any language. The model is retrained automatically from fresh
          Steam reviews when monitoring detects drift.
        </p>
      </header>
      <div className="grid gap-6 md:grid-cols-[1fr_320px]">
        <PredictForm />
        <Suspense fallback={<ModelInfoSkeleton />}>
          <ModelInfoCard />
        </Suspense>
      </div>
    </main>
  );
}
