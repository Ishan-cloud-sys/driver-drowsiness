# SWACHETAN · Driver Fatigue Monitoring

Camera-based fatigue monitoring for vehicles that have **no OEM driver-monitoring system** (goods trucks, ambulances,
buses, cabs). It reads eyes, blinks, yawns, posture and head movement, and gives graded warnings that depend on who is
in the cabin.

```
backend/    Python: the `fatigue` package (perception, model, alerts, reports, CLI) and `fatigue_api` (FastAPI)
frontend/   React + Vite web UI. Talks to the backend only through /api and /ws
```

## 1. What you need

| | Version | Check with |
|---|---|---|
| Python | **3.11 or newer; 3.12 recommended** (3.10 and older will not install) | `python3 --version` (Windows: `py --version`) |
| Node.js | **20 or 22+** (LTS) | `node --version` |
| Disk / network | about 2 GB free; internet for the first install only | |
| Webcam | optional; the simulated driver needs none | |

- **Windows:** install Python from [python.org](https://www.python.org/downloads/) and Node from
  [nodejs.org](https://nodejs.org/). Use 64-bit Python.
- **macOS:** the same installers, or `brew install python@3.12 node`. On an Intel Mac use Python 3.11 or 3.12
  (MediaPipe has no newer build there).
- **Ubuntu / Debian:** `sudo apt install python3-venv python3-pip libgl1 libglib2.0-0 libegl1 libgles2 make`, and a
  current Node from [nodejs.org](https://nodejs.org/en/download) (the one in apt is often too old).

No GPU is needed. The trained model and the two MediaPipe model files are already in `backend/models/`.

## 2. Copy the project

Copy or unzip the whole folder, but **leave out `.venv/`, `node_modules/` and `__pycache__/`**: they only work on the
computer that made them and are recreated below. These files must be present:

```
backend/models/bundle.joblib
backend/models/face_landmarker.task
backend/models/pose_landmarker_lite.task
backend/src/fatigue/data/default.yaml
backend/src/fatigue/data/vehicle_profiles.yaml
```

## 3. Install (once)

### macOS / Linux

```bash
cd path/to/Driver-drowsiness-detection-main
make setup                         # if python3 is older than 3.11:  make setup PYTHON=python3.12
```

<details><summary>Without make</summary>

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[api,dev]"
cd ../frontend
npm install
```
</details>

### Windows (PowerShell)

```powershell
cd path\to\Driver-drowsiness-detection-main\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[api,dev]"
cd ..\frontend
npm.cmd install
```

## 4. Run (two terminals, both stay open)

| | macOS / Linux, from the project folder | Windows (PowerShell) |
|---|---|---|
| **Terminal 1: backend** | `make backend` | `cd backend` then `.\.venv\Scripts\python.exe -m fatigue_api --port 8000` |
| **Terminal 2: frontend** | `make frontend` | `cd frontend` then `npm.cmd run dev` |

Wait until terminal 1 prints `Uvicorn running on http://127.0.0.1:8000`, then open **<http://localhost:5173>**.
The top-right corner should say **model ready**. Stop either one with `Ctrl+C`.

Start the backend from inside `backend/` (the commands above do): session logs go to `var/` in the folder it is started from.

## 5. Check that it works

1. **No camera:** Drive → *Simulated driver* → scenario *Head nods and turns* → speed 30× → **Start monitoring**. It should
   report nods, a look-away, and a SEVERE head-down alert, then offer a shift report.
2. **With a camera:** Drive → *My camera* → **Start monitoring** → allow access. Look straight ahead for about 25 s while
   it learns your neutral pose; nothing is scored before that. Then nod, turn or tilt your head.
3. **Automated tests** (about a minute):
   - macOS / Linux: `make test`
   - Windows: in `backend`, `.\.venv\Scripts\python.exe -m pytest`; in `frontend`, `npm.cmd test`

## Troubleshooting

| Problem | Fix |
|---|---|
| `requires a different Python` or no matching `scikit-learn` | Python is too old. Delete `backend/.venv` and repeat step 3 with 3.11 or newer. |
| `No module named 'fatigue'` or `'fatigue_api'` | Use `make`, or set the path and retry from `backend/`: macOS / Linux `export PYTHONPATH=src`; PowerShell `$env:PYTHONPATH="src"`. On macOS this happens when the installer's `.pth` file gets marked hidden (seen with a project on the Desktop). |
| `FileNotFoundError: ... data/default.yaml` | `backend/src/fatigue/data/` was not copied. See step 2. |
| "backend offline" in the UI | Terminal 1 is not running, or is on another port. Open <http://localhost:8000/api/health>. |
| "model error" in the UI | The reason is on the **About** page. Usually a missing or damaged `backend/models/bundle.joblib`. |
| `address already in use` (port 8000) | Use another port, and tell the frontend. macOS / Linux: `cd backend && PYTHONPATH=src .venv/bin/python -m fatigue_api --port 8001`, then `VITE_BACKEND=http://127.0.0.1:8001 make frontend`. PowerShell: `--port 8001`, then `$env:VITE_BACKEND="http://127.0.0.1:8001"` before `npm.cmd run dev`. |
| Port 5173 is taken | Vite prints the port it chose instead (such as 5174). Open that one. |
| Camera denied or unavailable | Allow the camera for the site, close other apps using it, and use `http://localhost:5173`. Browsers block cameras on plain `http://` addresses that are not localhost. macOS also: System Settings → Privacy & Security → Camera. |
| Linux: `libGL.so.1` / `libEGL` / `libGLESv2` not found | Install the apt packages from step 1. |
| Windows: "running scripts is disabled" | Use `.\.venv\Scripts\python.exe` and `npm.cmd` as written above; no activation is needed. |
| `npm install` fails | Check the Node version, delete `frontend/node_modules`, and retry. Keep `package-lock.json`. |

## Pages

| Page | What it shows |
|---|---|
| **Drive** | Live monitor: fatigue dial, eye and head pose, what the cabin hears, timeline, alert log. Simulated driver (6 scenarios) or your browser camera. |
| **Pre-trip** | 60 s check against the driver's own history (simulated here; a real camera works through the CLI). Advisory, never a lock-out. |
| **Shift report** | Score chart, alert episodes, head movements, coverage, lead time. |
| **Depot** | Aggregate heatmap (time slot × route). Small groups are hidden; no per-driver table. |
| **Cabin** | Who hears what, for every vehicle profile and alert level. |
| **About** | What was tested, limits, ethics, system status. |

## Settings (environment variables, all optional)

| Variable | Used by | Default |
|---|---|---|
| `FATIGUE_MODEL` | backend: model file to load | `models/bundle.joblib`; if none is found, a synthetic demo model is trained at first start (about a minute) |
| `FATIGUE_VAR_DIR` | backend: session logs and pre-trip history | `var/` in the current folder |
| `FATIGUE_RESULTS_DIR` | backend: evaluation results | `results/` |
| `FATIGUE_CORS` | backend: allowed browser origins, comma separated | `http://localhost:5173,http://127.0.0.1:5173` |
| `VITE_BACKEND` | frontend dev server: where to proxy to | `http://127.0.0.1:8000` |
| `VITE_API_URL` | frontend build: API address if hosted elsewhere | empty (same origin) |

Only load model files you trust: `.joblib` files can run code.

## Honest status

* Automated tests use **synthetic** drivers. A real face photo has also been streamed through MediaPipe and the camera
  WebSocket; that shows the path works, not how accurate it is.
* **The included model is weak on real data.** The out-of-fold scores stored in `bundle.joblib` (one alert-vs-drowsy
  dataset) give an AUC of 0.586, and 0.446 for the head-and-posture fallback, where 0.5 is chance. Do not rely on it.
* Head-movement rules have been checked on simulated drivers only; the thresholds are unvalidated on real ones.
* **No login and no TLS.** Keep it on localhost or put it behind your own gateway.
* No face recognition. Camera frames are analysed and discarded; score logs and pre-trip history are saved.
* An academic prototype, not a certified safety system.

## API (summary)

`GET /api/health · /api/config · /api/profiles · /api/scenarios · /api/sessions · /api/sessions/{id}/report · /api/depot · /api/evaluation`,
`POST /api/cabin/route · /api/sessions/demo`, `GET|DELETE /api/pretrip/history/{driver}`,
`WS /ws/live` (start message, then `tick`/`update`/`acked`/`ended`; client sends `ack`, `stop`, `speed` or JPEG bytes),
`WS /ws/pretrip`. Interactive docs: <http://localhost:8000/docs>.

More: [backend/README.md](backend/README.md) (CLI, training, design) · [frontend/README.md](frontend/README.md)
