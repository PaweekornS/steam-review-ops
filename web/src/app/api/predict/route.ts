import { API_URL } from "@/lib/api";

export async function POST(request: Request) {
  let text: unknown;
  let modelVersion: unknown;
  try {
    ({ text, model_version: modelVersion } = await request.json());
  } catch {
    return Response.json({ error: "Invalid JSON body" }, { status: 400 });
  }
  if (typeof text !== "string" || text.trim().length === 0) {
    return Response.json({ error: "Write a review first" }, { status: 400 });
  }
  if (text.length > 5000) {
    return Response.json({ error: "Reviews are limited to 5000 characters" }, { status: 400 });
  }
  if (modelVersion != null && !(typeof modelVersion === "string" && /^\d+$/.test(modelVersion))) {
    return Response.json({ error: "Unknown model version" }, { status: 400 });
  }

  try {
    const res = await fetch(`${API_URL}/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, model_version: modelVersion ?? null }),
      cache: "no-store",
    });
    if (res.status === 503) {
      return Response.json(
        { error: "The model is still loading. Try again in a few seconds." },
        { status: 503 },
      );
    }
    if (res.status === 404) {
      return Response.json({ error: `Model v${modelVersion} is not in the registry` }, { status: 404 });
    }
    if (!res.ok) {
      return Response.json({ error: "The prediction service failed" }, { status: 502 });
    }
    return Response.json(await res.json());
  } catch {
    return Response.json({ error: "Can't reach the prediction service" }, { status: 502 });
  }
}
