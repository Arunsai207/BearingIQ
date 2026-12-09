# BearingIQ — Dataset-driven bearing health & RUL research platform

BearingIQ is a full-stack starter implementation based on the supplied Batch-241 PPT, **“A Deep Reinforcement Learning Method Applied to Remaining Useful Life Prediction of Rolling Bearings.”** It follows the presentation's data path: bearing vibration data → preprocessing → feature/state representation → learning/evaluation.

## Included in this ZIP

- React + Vite + TypeScript frontend with **Create Account**, **Login**, protected workspace, dataset upload, dataset list, feature view, evaluation, history and settings.
- FastAPI backend with JWT authentication, password hashing, dataset upload, numeric-file validation, feature extraction and a Random Forest baseline endpoint.
- MySQL schema/bootstrap script and `.env.example`. SQLite is the default for a quick local smoke test; configure MySQL in `backend/.env` for the intended database deployment.
- Vibration features: RMS, standard deviation, peak-to-peak, kurtosis, crest factor, skewness and three normalized FFT energy bands.

## Important research limitations — read before interpreting results

1. The PPT names PRONOSTIA / FEMTO-ST and calls for separate bearing runs for train/validation/test. Upload one numeric CSV/TXT/DAT bearing-run file at a time. This starter does **not** download or bundle the dataset.
2. Current upload parser supports numeric CSV, tab/whitespace-delimited TXT and DAT files. It assumes a two-column vibration file can be combined as the RMS magnitude of its first two channels; a single-column file is used directly. Confirm the exact data format and sampling metadata of your downloaded dataset before formal experiments.
3. Feature extraction is real and computed from the uploaded file. The current Random Forest endpoint is a **baseline demonstration** that creates relative window-count labels from one uploaded sequence. Its MAE/RMSE are in relative windows, not hours/cycles, and its random split is not a substitute for a bearing-run-wise evaluation. Do not report these as final research results.
4. A validated DRL agent is **not yet implemented** in this starter. The PPT requires a defined state, action, reward and evaluation on held-out bearing runs. The UI deliberately does not fabricate DRL predictions or RUL values. This must be the next research implementation step, after confirming dataset format and RUL label/time units.
5. This is a research prototype, not a safety-certified industrial monitoring system.

## Requirements

- Windows 10/11
- Node.js 20+ and npm
- Python 3.10–3.12 recommended
- MySQL 8.0+ (optional for quick trial; recommended for the intended persistent database)

## 1. Start the backend (PowerShell)

```powershell
cd bearingiq-project\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

API: `http://127.0.0.1:8000`  
Interactive API docs: `http://127.0.0.1:8000/docs`

SQLite is used by default and creates `backend/bearingiq.db` automatically. For MySQL, first run `database/schema.mysql.sql` in MySQL Workbench after changing the example password, then edit `backend/.env`:

```env
DATABASE_URL=mysql+pymysql://bearingiq_user:YOUR_PASSWORD@localhost:3306/bearingiq_db
JWT_SECRET=use-a-long-random-secret-here
ACCESS_TOKEN_MINUTES=1440
UPLOAD_DIR=../uploads
CORS_ORIGINS=http://localhost:5173
```

Restart the backend after changing `.env`. Keep `.env` and real credentials private; do not commit them to GitHub.

## 2. Start the frontend (second PowerShell window)

```powershell
cd bearingiq-project\frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

If the backend runs at a different address, create `frontend/.env`:

```env
VITE_API_URL=http://127.0.0.1:8000/api
```

Restart Vite after changing environment variables.

## 3. First use

1. Open the frontend and select **Create account**.
2. Register with your name, email and a password of at least 8 characters.
3. Sign in. The dashboard is protected by the API's JWT authentication.
4. Upload one numeric bearing vibration file (`.csv`, `.txt` or `.dat`, max 100 MB).
5. Select the uploaded run and click **Extract features**.
6. Review the computed feature values and signal preview.
7. Optionally run the Random Forest baseline. Interpret metrics only as relative-window baseline metrics with the limitations above.

## Dataset guidance

Use the PRONOSTIA / FEMTO-ST dataset named in the PPT. Preserve the original bearing/run identity and chronological order. For formal model evaluation, construct a run manifest and split **by bearing run**, not by randomly splitting windows from the same run. Record sampling frequency, measurement interval, operating condition, and the failure definition. Map remaining windows to time/cycles only when the acquisition interval is known and documented.

## Main API routes

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `POST /api/datasets/upload`
- `GET /api/datasets`
- `POST /api/datasets/{id}/features`
- `POST /api/datasets/{id}/baseline`
- `GET /api/history`
- `GET /api/health`

## Project structure

```text
bearingiq-project/
├── backend/
│   ├── app/                 # FastAPI, auth, database, signal features
│   ├── requirements.txt
│   ├── .env.example
│   └── run.py
├── frontend/
│   ├── src/App.tsx          # Auth + application screens
│   ├── src/styles.css
│   └── package.json
├── database/schema.mysql.sql
├── ml-engine/               # Reserved for the next DRL research module
└── uploads/                 # Uploaded vibration files (not committed)
```

## Troubleshooting

- **CORS / Network Error:** make sure the backend is running on port 8000 and `CORS_ORIGINS` includes the frontend URL.
- **Email validation dependency:** `email-validator` is included in backend requirements.
- **Dataset parse error:** ensure the file contains numeric vibration values separated by commas, tabs or whitespace; remove metadata/header rows if they are not numeric.
- **No feature windows:** upload a file with enough samples. The default feature window is 2048 samples.
- **Baseline requires more windows:** upload a longer run; the baseline requires at least five complete windows.
- **MySQL connection failure:** verify MySQL80 is running, the database/user exist, and the `.env` URL/password are correct.

## Appearance

The frontend includes a Light/Dark theme switch on the login/register screen and in the authenticated workspace header. The selected theme is saved in the browser and restored on the next visit.
