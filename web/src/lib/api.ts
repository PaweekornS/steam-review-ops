import "server-only";

// Server-side only: the browser never sees the API URL (ADR 0008).
export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export type ModelVersion = {
  version: string;
  champion: boolean;
  created_at: number;
  model_type: string | null;
  train_start: string | null;
  train_end: string | null;
  holdout_day: string | null;
  n_train: number | null;
  n_holdout: number | null;
  positive_rate_train: number | null;
  metrics: { macro_f1?: number; accuracy?: number; f1_negative?: number };
};

export type DayMonitoring = {
  champion_version: string;
  champion_macro_f1: number;
  drift_share: number;
  drifted_columns: string[];
  retrain: boolean;
  reasons: string[];
};

export type Overview = {
  days: { day: string; reviews: number; positive_rate: number | null; monitoring: DayMonitoring | null }[];
  games: { app_id: number; name: string; reviews: number; positive_rate: number }[];
  thresholds: { f1: number; drift: number };
};

async function getJson<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}

export async function getVersions(): Promise<ModelVersion[] | null> {
  const body = await getJson<{ versions: ModelVersion[] }>("/models");
  return body?.versions ?? null;
}

export function getOverview(): Promise<Overview | null> {
  return getJson<Overview>("/overview");
}
