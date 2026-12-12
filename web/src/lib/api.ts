import "server-only";

// Server-side only: the browser never sees the API URL (ADR 0008).
export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export type Prediction = {
  label: "positive" | "negative";
  confidence: number;
  positive_probability: number;
  model_version: string;
};

export type ModelInfo = {
  name: string;
  alias: string;
  version: string;
  tags: Record<string, string>;
};

export async function getModelInfo(): Promise<ModelInfo | null> {
  try {
    const res = await fetch(`${API_URL}/model-info`, { cache: "no-store" });
    return res.ok ? ((await res.json()) as ModelInfo) : null;
  } catch {
    return null;
  }
}
