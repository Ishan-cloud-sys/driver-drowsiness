# SWACHETAN · frontend

React 18 + Vite. New computer? Follow the [main README](../README.md) first: the UI needs the backend running.

**Needs Node.js 20 or 22+.** In Windows PowerShell write `npm.cmd` instead of `npm`.

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173, proxies /api and /ws to http://127.0.0.1:8000
npm test         # unit tests (vitest)
npm run build    # static files in dist/
```

**Backend on another port** (development):

```bash
VITE_BACKEND=http://127.0.0.1:8001 npm run dev                       # macOS / Linux
$env:VITE_BACKEND="http://127.0.0.1:8001"; npm.cmd run dev           # Windows PowerShell
```

**Production build on another origin:** copy `.env.example` to `.env`, set `VITE_API_URL` to the backend's public URL, run
`npm run build`, serve `dist/` with any static server, and add that site's origin to `FATIGUE_CORS` on the backend.
`VITE_BACKEND` affects only the dev server, `VITE_API_URL` only what the browser calls. The camera needs HTTPS or localhost.

**Structure:** `src/pages/` (one file per page), `src/components/` (Gauge, Eye, HeadPose, Trace, Ribbon, CabinMap, Charts,
Ui), `src/hooks/` (`useLive` and `usePretrip` own the WebSockets), `src/api.js` (REST client), `src/styles.css` (design
tokens at the top). `src/pages/Evaluation.jsx` exists but is not linked in the navigation.

**Design notes:** the only runtime dependencies besides React are two self-hosted fonts; charts are hand-written SVG. Level
is always shown by colour **and** shape or word; `prefers-reduced-motion` is respected; Space acknowledges an alert;
synthetic data is labelled on every page that shows it.
