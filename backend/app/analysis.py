import numpy as np
from scipy.stats import kurtosis, skew
from scipy.fft import rfft, rfftfreq

FEATURE_NAMES = ["rms", "std", "peak_to_peak", "kurtosis", "crest_factor", "skewness", "band_energy_low", "band_energy_mid", "band_energy_high"]

def _safe_float(x):
    return float(x) if np.isfinite(x) else 0.0

def extract_features(signal, sampling_rate=25600):
    x = np.asarray(signal, dtype=float).reshape(-1)
    x = x[np.isfinite(x)]
    if len(x) < 8:
        raise ValueError("Each vibration signal must contain at least 8 numeric samples")
    x = x - np.mean(x)
    rms = np.sqrt(np.mean(x ** 2))
    std = np.std(x)
    peak_to_peak = np.ptp(x)
    peak = np.max(np.abs(x))
    crest = peak / (rms + 1e-12)
    spectrum = np.abs(rfft(x)) ** 2
    freqs = rfftfreq(len(x), d=1.0 / sampling_rate)
    nyquist = sampling_rate / 2
    bands = [(0, nyquist / 3), (nyquist / 3, 2 * nyquist / 3), (2 * nyquist / 3, nyquist + 1)]
    energies = [np.sum(spectrum[(freqs >= lo) & (freqs < hi)]) for lo, hi in bands]
    total = sum(energies) + 1e-12
    values = [rms, std, peak_to_peak, kurtosis(x, fisher=False), crest, skew(x), *(e / total for e in energies)]
    return {k: _safe_float(v) for k, v in zip(FEATURE_NAMES, values)}

def rul_labels(n):
    # Labels are valid only when the uploaded bearing run is a complete run-to-failure sequence.
    return np.arange(n - 1, -1, -1, dtype=float)
