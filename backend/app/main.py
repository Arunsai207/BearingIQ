import os, json, uuid
from pathlib import Path
from typing import List
import numpy as np
import pandas as pd
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from .db import Base, engine, get_db
from .models import User, Dataset, Analysis
from .schemas import RegisterIn, LoginIn, TokenOut, UserOut
from .auth import hash_password, verify_password, create_access_token, get_current_user
from .analysis import extract_features, FEATURE_NAMES, rul_labels

Base.metadata.create_all(bind=engine)
app = FastAPI(title="BearingIQ API", version="1.0.0", description="Dataset-driven bearing health and RUL analysis")
origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "../uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

@app.get("/api/health")
def health(): return {"status": "ok", "service": "BearingIQ API"}

@app.post("/api/auth/register", response_model=TokenOut)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(full_name=payload.full_name.strip(), email=email, password_hash=hash_password(payload.password))
    db.add(user); db.commit(); db.refresh(user)
    return {"access_token": create_access_token(user.id), "user": user}

@app.post("/api/auth/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_access_token(user.id), "user": user}

@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)): return user

@app.post("/api/datasets/upload")
async def upload_dataset(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".txt", ".dat"}:
        raise HTTPException(400, "Upload a CSV, TXT or DAT vibration file")
    if not file.filename or len(file.filename) > 255: raise HTTPException(400, "Invalid filename")
    content = await file.read()
    if len(content) > 100 * 1024 * 1024: raise HTTPException(413, "Maximum upload size is 100 MB")
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    path = UPLOAD_DIR / stored_name
    path.write_bytes(content)
    try:
        frame = pd.read_csv(path, sep=None, engine="python", header=None, comment="#")
        frame = frame.apply(pd.to_numeric, errors="coerce").dropna(how="all").dropna(axis=1, how="all")
        if frame.empty: raise ValueError("No numeric vibration samples found")
        sample_count = int(frame.shape[0])
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not parse vibration data: {exc}")
    record = Dataset(owner_id=user.id, filename=file.filename, bearing_name=Path(file.filename).stem, sample_count=sample_count)
    db.add(record); db.commit(); db.refresh(record)
    (UPLOAD_DIR / f"dataset_{record.id}.json").write_text(json.dumps({"stored_name": stored_name}))
    return {"id": record.id, "filename": record.filename, "sample_count": sample_count, "columns": int(frame.shape[1]), "status": "uploaded", "message": "Dataset uploaded and numeric samples detected"}

def owned_dataset(dataset_id: int, user: User, db: Session):
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.owner_id == user.id).first()
    if not ds: raise HTTPException(404, "Dataset not found")
    return ds

@app.get("/api/datasets")
def list_datasets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Dataset).filter(Dataset.owner_id == user.id).order_by(Dataset.created_at.desc()).all()
    return [{"id": d.id, "filename": d.filename, "bearing_name": d.bearing_name, "sample_count": d.sample_count, "status": d.status, "created_at": d.created_at} for d in rows]

@app.post("/api/datasets/{dataset_id}/features")
def compute_features(dataset_id: int, sampling_rate: int = 25600, window_size: int = 2048, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = owned_dataset(dataset_id, user, db)
    # Resolve the server-generated stored filename from a sidecar; never trust a client path.
    sidecar = UPLOAD_DIR / f"dataset_{ds.id}.json"
    if not sidecar.exists(): raise HTTPException(404, "Stored dataset file reference is missing; upload the dataset again")
    stored = json.loads(sidecar.read_text())["stored_name"]
    source = UPLOAD_DIR / stored
    try:
        frame = pd.read_csv(source, sep=None, engine="python", header=None, comment="#")
        frame = frame.apply(pd.to_numeric, errors="coerce").dropna(how="all").dropna(axis=1, how="all")
        signals = frame.to_numpy(dtype=float)
        if signals.shape[1] > 1: signal = np.sqrt(np.mean(signals[:, :2] ** 2, axis=1))
        else: signal = signals[:, 0]
        if len(signal) < 8: raise ValueError("Not enough signal samples")
        size = max(8, min(window_size, len(signal)))
        rows = []
        for start in range(0, len(signal) - size + 1, size):
            rows.append(extract_features(signal[start:start + size], sampling_rate))
        if not rows: rows = [extract_features(signal, sampling_rate)]
        result = {"feature_names": FEATURE_NAMES, "windows": rows, "window_count": len(rows), "sample_count": len(signal), "sampling_rate": sampling_rate, "signal_preview": signal[:2000].tolist(), "rul_labels": rul_labels(len(rows)).tolist(), "label_note": "Relative window-count labels assume this uploaded run reaches observed failure. They are not hours or cycles unless the dataset timestamps and operating interval are mapped."}
        analysis = Analysis(dataset_id=ds.id, method="feature_extraction", result_json=json.dumps(result))
        db.add(analysis); db.commit()
        ds.status = "processed"; db.commit()
        return result
    except HTTPException: raise
    except Exception as exc: raise HTTPException(400, f"Feature extraction failed: {exc}")

@app.post("/api/datasets/{dataset_id}/baseline")
def train_baseline(dataset_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import mean_absolute_error, mean_squared_error
    from sklearn.model_selection import train_test_split
    ds = owned_dataset(dataset_id, user, db)
    sidecar = UPLOAD_DIR / f"dataset_{ds.id}.json"
    if not sidecar.exists(): raise HTTPException(404, "Run feature extraction first")
    stored = json.loads(sidecar.read_text())["stored_name"]
    frame = pd.read_csv(UPLOAD_DIR / stored, sep=None, engine="python", header=None, comment="#")
    frame = frame.apply(pd.to_numeric, errors="coerce").dropna(how="all").dropna(axis=1, how="all")
    signal = np.sqrt(np.mean(frame.to_numpy(dtype=float)[:, :2] ** 2, axis=1)) if frame.shape[1] > 1 else frame.to_numpy(dtype=float)[:, 0]
    size = min(2048, len(signal)); rows = [extract_features(signal[s:s+size]) for s in range(0, len(signal)-size+1, size)]
    if len(rows) < 5: raise HTTPException(400, "At least five complete signal windows are needed for a baseline train/test split")
    X = pd.DataFrame(rows)[FEATURE_NAMES]; y = rul_labels(len(rows))
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, shuffle=False)
    model = RandomForestRegressor(n_estimators=120, random_state=42, min_samples_leaf=2)
    model.fit(X_train, y_train); pred = model.predict(X_test)
    mae = float(mean_absolute_error(y_test, pred)); rmse = float(np.sqrt(mean_squared_error(y_test, pred)))
    result = {"model": "Random Forest baseline", "mae_windows": mae, "rmse_windows": rmse, "test_samples": len(y_test), "predictions": pred.tolist(), "actual": y_test.tolist(), "unit": "relative windows", "warning": "This is a baseline experiment on one uploaded run. For defensible generalization, train and test on separate bearing runs as required by the project methodology."}
    db.add(Analysis(dataset_id=ds.id, method="random_forest_baseline", mae=mae, rmse=rmse, result_json=json.dumps(result))); db.commit()
    return result

@app.get("/api/history")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Analysis).join(Dataset).filter(Dataset.owner_id == user.id).order_by(Analysis.created_at.desc()).limit(100).all()
    return [{"id": a.id, "dataset": a.dataset.filename, "method": a.method, "mae": a.mae, "rmse": a.rmse, "created_at": a.created_at} for a in rows]
