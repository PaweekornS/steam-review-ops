import { getModelInfo } from "@/lib/api";

export async function ModelInfoCard() {
  const info = await getModelInfo();
  if (!info) {
    return (
      <aside className="self-start rounded-xl border border-amber-300 bg-amber-50 p-5 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-300">
        No champion model yet. The first training run may still be in progress.
      </aside>
    );
  }
  const t = info.tags;
  const rows: [string, string | undefined][] = [
    ["Version", `v${info.version} (@${info.alias})`],
    ["Model", t.model_type],
    ["Holdout macro F1", t.holdout_macro_f1],
    ["Trained on", t.train_start && t.train_end ? `${t.train_start} → ${t.train_end}` : undefined],
    ["Holdout day", t.holdout_day],
  ];
  return (
    <aside className="self-start rounded-xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
        Production model
      </h2>
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        {rows
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-zinc-500">{k}</dt>
              <dd className="font-mono">{v}</dd>
            </div>
          ))}
      </dl>
    </aside>
  );
}

export function ModelInfoSkeleton() {
  return (
    <aside className="h-40 self-start animate-pulse rounded-xl border border-zinc-200 bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900" />
  );
}
