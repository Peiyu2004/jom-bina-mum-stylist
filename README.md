# Mum's Stylist

<p align="center">
  <img src="docs/assets/banner.png" alt="Mum's Stylist — Wardrobe & Outfit Matcher" width="100%">
</p>

A mobile-first wardrobe and outfit matching app. Keep a private catalogue of clothes, hijabs, shoes, and bags; upload a shopping screenshot to see how it might work with pieces you already own.

## What works in the MVP

- Email and password accounts, with a private wardrobe for each account.
- A shared demo login for trying the app without creating an account.
- Wardrobe photo uploads for clothing, hijabs, shoes, bags, hats, and bracelets, with colour, pattern, occasion, and formality tags.
- Upload up to four shopping photos per outfit check, label each item by category, optionally select several saved wardrobe pieces to assess together, and save the complete image set with the match.
- A stylized mannequin outfit visualization using locally background-removed shopping and wardrobe photos; it is an illustrative mockup, not a photorealistic virtual try-on.
- Responsive Vue interface, Flask API, and SQLite storage.
- ILMU image matching via its OpenAI-compatible Chat Completions API and `ilmu-vision-v1.3`.

## Run locally on Windows

You need Python 3.10+ and Node.js 20.19+ or 22.12+.

1. Start the Flask API in a PowerShell window:

   ```powershell
   cd server
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python app.py
   ```

2. In another PowerShell window, start the frontend:

   ```powershell
   cd server\client
   npm install
   npm run dev
   ```

3. Open the local Vite URL shown in the frontend terminal (normally `http://localhost:5173`), create an account, and add wardrobe items.

The API listens on `http://localhost:5000`. SQLite data and uploaded images are created under `server\data` and `server\uploads`.

The mannequin generates transparent foreground cutouts locally. It uses the `u2net` model (configurable via `CUTOUT_MODEL` in `server\.env`; `u2net` is full quality, `isnet-general-use` is a lighter alternative for low-memory hosts). Alpha matting is off by default and can be re-enabled with `CUTOUT_ALPHA_MATTING=true`; it produces softer edges but needs several hundred MB of extra memory. `CUTOUT_MAX_PIXELS` (default 1500) controls the output size. On the first cutout request, the model downloads once and is cached under `server\data\cutout-models`; Docker persists it in the `wardrobe-data` volume. Original uploads are unchanged. If background removal fails or runs out of memory, the cutout route falls back to serving the original photo so the mannequin still renders. This removes image backgrounds, but does not isolate a shirt from a person wearing it. Use the shopping-photo crop tool and close-up wardrobe photos for better placement. The result remains a visual approximation. Outfit matching itself continues to send images to ILMU as described below.

### Demo login

- Email: `demo@mumstylist.local`
- Password: `MumStylistDemo2026!`

The demo account is shared and its wardrobe and saved looks persist locally. Do not upload personal photos or private information to it. Set `ENABLE_DEMO_ACCOUNT=false` in `server\.env` before deployment to disable it.

### Enable AI outfit analysis

Outfit analysis requires an ILMU API key. Create one in the [ILMU Console](https://console.ilmu.ai/dashboard/keys) and add it to `server\.env` (preserve any existing local settings). On the match screen, select the garment type and optionally drag a crop around the item to reduce distractions from the model and background:

```env
ILMU_API_KEY=your-key
ILMU_BASE_URL=https://api.ilmu.ai/v1
ILMU_VISION_MODEL=ilmu-vision-v1.3
```

Restart Flask after configuration. The endpoint and model are confirmed against ILMU's published API docs, and a live match request was tested using synthetic images only. The backend sends up to four shopping images and up to 10 wardrobe images; selecting wardrobe pieces limits the analysis to those pieces. Consider model usage when checking a full outfit set. ILMU's `ilmu-vision-v1.3` accepts image input but does not support JSON mode, so the app requests and validates a JSON-shaped text response.

The backend sends `X-ILMU-No-Capture: true` to opt these image requests out of ILMU request-content capture. Check the Console usage dashboard and current [model pricing](https://console.ilmu.ai/pricing) when testing.

The match score is a weighted stylist assessment: colour harmony 25%, occasion/formality fit 20%, item role/category suitability 20%, coordination with owned wardrobe pieces and relevant accessories 25%, and pattern/style cohesion 10%. Each factor is rated from 0 to 100 and combined by the backend; accessories that are not needed or not owned do not count against the user. It is a recommendation, not an objective measurement.

## Live deployment

The app is deployed with a split setup:

- **Frontend (Vue):** [jom-bina-mum-stylist.vercel.app](https://jom-bina-mum-stylist.vercel.app) on Vercel (free Hobby plan, Vite build, root directory `server/client`).
- **Backend (Flask Docker):** [jom-bina-mum-stylist-api.onrender.com](https://jom-bina-mum-stylist-api.onrender.com) on Render (free plan, Docker runtime, root directory `server`, gunicorn serves `app:app`).

`server/client/vercel.json` rewrites `/api/*` and `/uploads/*` from the Vercel domain to the Render service, so the frontend keeps using same-origin paths. Pushes to `main` auto-deploy both services.

Render backend environment variables (set in the Render dashboard, never in git):

| Variable | Value |
| --- | --- |
| `SECRET_KEY` | generated random secret |
| `ILMU_API_KEY` | your ILMU key |
| `WARDROBE_DATA_DIR` | `/var/data` |
| `WARDROBE_UPLOAD_DIR` | `/var/data/uploads` |
| `ENABLE_DEMO_ACCOUNT` | `true` for the shared demo |

Free-tier limitations to know before a demo:

- The Render instance spins down after ~15 minutes of inactivity; the first request after that takes 50+ seconds. Warm it up beforehand with `curl https://jom-bina-mum-stylist.vercel.app/api/health` (or open `/api/health` in a browser) and wait for `{"status":"ok"}`.
- The free plan has no persistent disk, so the SQLite database and uploaded photos are wiped on every deploy and spin-down. Register a fresh account and re-add wardrobe items right before recording the demo.
- The mannequin preview renders its base figure without clothing overlays on the free instance. Background removal needs enough CPU/RAM to load the ONNX model within the request timeout; the free tier (0.1 CPU / 512 MB) cannot finish in time. Run the mannequin demo locally with Docker Compose, where cutouts generate in a few seconds.
- For durable data and a fully working mannequin on the live site, upgrade the Render service to a paid plan and attach a persistent disk mounted at `/var/data` (a `render.yaml` blueprint with this configuration is already in the repo).

### How to use the deployed links

- **App (open this one):** `https://jom-bina-mum-stylist.vercel.app` — sign in, then use Outfit match, My wardrobe, and Saved looks. The Vercel frontend proxies all `/api` and `/uploads` traffic to the Render backend, so no other address is needed.
- **Backend only (not the app):** `https://jom-bina-mum-stylist-api.onrender.com` — serves only JSON API routes such as `/api/health`. Its root page just prints "Connected to server". Use it to wake up or health-check the backend before a demo, or to test API endpoints directly.

## Run with Docker Compose

With Docker Desktop running:

```powershell
docker compose up --build
```

Open `http://localhost:5173`. SQLite and uploaded photos persist in Docker volumes. Add the ILMU environment variables to `server\.env` if you want to enable AI analysis.

To run the production backend image directly:

```powershell
docker build -t mum-stylist-api .\server
docker run --rm -p 5000:5000 -e PORT=5000 mum-stylist-api
```

The container starts gunicorn (single worker, `--timeout 600`) instead of the Flask development server. The long timeout and one-worker setup suit low-CPU hosts; the first background-removal request on such hosts can take a couple of minutes while the model loads and compiles.

## Tests and build

```powershell
cd server
python -m unittest discover -s tests -v
cd client
npm run build
```

## Privacy and configuration

Passwords are hashed. Wardrobe and match image routes require sign-in and verify image ownership. Do not commit `server\.env`; it may contain local credentials. The included development secret is for local use only and must be replaced before deployment.
