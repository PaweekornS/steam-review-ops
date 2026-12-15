# web

Next.js app for the sentiment API (ADR 0008): `/` (overview dashboard), `/models` and `/predict`.
Pages read the API on the server. For predictions the browser posts to the route handler
`/api/predict`, which forwards to `API_URL` (server-side only, default `http://localhost:8000`).

```bash
npm ci
API_URL=http://localhost:8000 npm run dev   # http://localhost:3000
npm run lint && npm run build
```
