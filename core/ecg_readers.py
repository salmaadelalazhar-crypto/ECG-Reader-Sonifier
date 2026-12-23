"""Multi-format local readers for ECG waveform files."""
from __future__ import annotations

import csv
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SUPPORTED_EXTENSIONS = {
    ".csv", ".tsv", ".txt", ".json", ".npy", ".npz",
    ".hea", ".dat", ".edf", ".dcm", ".dicom",
}

DEFAULT_SAMPLE_RATE = 250.0


class ECGReadError(Exception):
    """Raised when an ECG file cannot be parsed."""


@dataclass
class ECGData:
    filename: str
    signal: np.ndarray  # 1D float32 array (primary lead in mV or raw units)
    sample_rate: float
    leads: int
    format_name: str


def _to_1d_signal(arr: np.ndarray) -> tuple[np.ndarray, int]:
    arr = np.asarray(arr, dtype=np.float32)
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    if arr.ndim == 0 or arr.size < 16:
        raise ECGReadError("Signal is too short to analyze.")
    if arr.ndim == 1:
        return arr, 1
    if arr.ndim == 2:
        # Assume longer axis is time
        if arr.shape[0] >= arr.shape[1]:
            return arr[:, 0].astype(np.float32), int(arr.shape[1])
        return arr[0, :].astype(np.float32), int(arr.shape[0])
    flat = arr.reshape(-1)
    return flat.astype(np.float32), 1


def _guess_fs_from_time_col(times: np.ndarray) -> float | None:
    if times.size < 4:
        return None
    diffs = np.diff(times)
    diffs = diffs[np.isfinite(diffs) & (diffs > 0)]
    if diffs.size == 0:
        return None
    dt = float(np.median(diffs))
    if dt <= 0:
        return None
    # Detect milliseconds vs seconds
    fs = 1000.0 / dt if dt > 0.5 else 1.0 / dt
    if 10.0 <= fs <= 10000.0:
        return float(round(fs, 2))
    return None


def _read_delimited(path: Path, delimiter: str | None = None) -> ECGData:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines:
        raise ECGReadError("File is empty.")

    sample_rate = DEFAULT_SAMPLE_RATE
    rows: list[list[float]] = []

    if delimiter is None:
        sample = "\n".join(lines[:5])
        if "\t" in sample:
            delimiter = "\t"
        elif "," in sample:
            delimiter = ","
        elif ";" in sample:
            delimiter = ";"

    for line in lines:
        # Check optional sampling rate comment header e.g. "# fs=360"
        m = re.search(r"(?:fs|rate|hz|sampling[_\s]*rate)\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)", line, re.I)
        if m and line.startswith(("#", "%", "/")):
            val = float(m.group(1))
            if 10.0 <= val <= 10000.0:
                sample_rate = val
            continue
        if line.startswith(("#", "%")):
            continue

        parts = line.split(delimiter) if delimiter else line.split()
        vals: list[float] = []
        for p in parts:
            try:
                vals.append(float(p.strip()))
            except ValueError:
                vals = []
                break
        if vals:
            rows.append(vals)

    if len(rows) < 16:
        raise ECGReadError("Not enough numeric samples found in text file.")

    # Normalize uneven rows to minimum common column count
    width = min(len(r) for r in rows)
    mat = np.asarray([r[:width] for r in rows], dtype=np.float32)

    if width >= 2:
        col0 = mat[:, 0]
        if np.all(np.diff(col0) > 0):
            guessed = _guess_fs_from_time_col(col0)
            if guessed:
                sample_rate = guessed
                signal, leads = _to_1d_signal(mat[:, 1:])
                return ECGData(path.name, signal, sample_rate, leads, "CSV/Text")

    signal, leads = _to_1d_signal(mat)
    return ECGData(path.name, signal, sample_rate, leads, "CSV/Text")


def _read_json(path: Path) -> ECGData:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    fs = DEFAULT_SAMPLE_RATE
    if isinstance(data, list):
        arr = data
    elif isinstance(data, dict):
        for key in ("sample_rate", "sampling_rate", "fs", "hz"):
            if key in data:
                fs = float(data[key])
                break
        arr = None
        for key in ("signal", "ecg", "waveform", "samples", "data", "lead1"):
            if key in data:
                arr = data[key]
                break
        if arr is None:
            raise ECGReadError("No ECG signal key found in JSON.")
    else:
        raise ECGReadError("Unsupported JSON structure.")
    signal, leads = _to_1d_signal(np.asarray(arr, dtype=np.float32))
    return ECGData(path.name, signal, fs, leads, "JSON")


def _read_numpy(path: Path) -> ECGData:
    fs = DEFAULT_SAMPLE_RATE
    if path.suffix.lower() == ".npz":
        archive = np.load(str(path), allow_pickle=False)
        try:
            keys = list(archive.keys())
            if not keys:
                raise ECGReadError("Empty NPZ file.")
            for fs_key in ("fs", "sample_rate", "sampling_rate"):
                if fs_key in archive:
                    fs = float(np.asarray(archive[fs_key]).reshape(-1)[0])
                    break
            sig_key = next((k for k in keys if k.lower() in ("signal", "ecg", "waveform", "data")), keys[0])
            signal, leads = _to_1d_signal(archive[sig_key])
        finally:
            archive.close()
    else:
        signal, leads = _to_1d_signal(np.load(str(path), allow_pickle=False))
    return ECGData(path.name, signal, fs, leads, "NumPy")


def _read_wfdb(path: Path) -> ECGData:
    record_base = path.with_suffix("")
    hea_path = record_base.with_suffix(".hea")
    dat_path = record_base.with_suffix(".dat")

    try:
        import wfdb  # type: ignore

        rec = wfdb.rdrecord(str(record_base))
        signal, leads = _to_1d_signal(rec.p_signal)
        return ECGData(path.name, signal, float(rec.fs), leads, "WFDB")
    except Exception:
        pass

    if not hea_path.is_file() or not dat_path.is_file():
        raise ECGReadError("WFDB requires matching .hea and .dat files in the same folder.")

    header_lines = [ln.strip() for ln in hea_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip() and not ln.startswith("#")]
    if not header_lines:
        raise ECGReadError("Invalid WFDB header.")
    parts = header_lines[0].split()
    n_sig = int(parts[1])
    fs = float(parts[2].split("/")[0]) if len(parts) >= 3 else DEFAULT_SAMPLE_RATE
    raw = np.fromfile(str(dat_path), dtype="<i2")
    if n_sig > 1 and raw.size >= n_sig:
        raw = raw[: (raw.size // n_sig) * n_sig].reshape(-1, n_sig)
    gain = 200.0
    if len(header_lines) >= 2:
        g_match = re.search(r"([0-9]+(?:\.[0-9]+)?)", header_lines[1].split()[2] if len(header_lines[1].split()) >= 3 else "")
        if g_match and float(g_match.group(1)) > 0:
            gain = float(g_match.group(1))
    signal, leads = _to_1d_signal(raw.astype(np.float32) / gain)
    return ECGData(path.name, signal, fs, leads, "WFDB")


def _read_edf(path: Path) -> ECGData:
    try:
        import pyedflib  # type: ignore

        reader = pyedflib.EdfReader(str(path))
        try:
            n = reader.signals_in_file
            labels = reader.getSignalLabels()
            idx = next((i for i, lbl in enumerate(labels) if "ecg" in lbl.lower() or "ekg" in lbl.lower()), 0)
            sig = reader.readSignal(idx)
            fs = float(reader.getSampleFrequency(idx))
            return ECGData(path.name, np.asarray(sig, dtype=np.float32), fs, n, "EDF")
        finally:
            reader.close()
    except Exception:
        pass

    # Pure-Python EDF binary fallback (standard 16-bit integer records)
    raw = path.read_bytes()
    if len(raw) < 256:
        raise ECGReadError("Invalid EDF file.")
    header_bytes = int(raw[184:192].decode("ascii", errors="ignore").strip() or 0)
    num_records = int(raw[236:244].decode("ascii", errors="ignore").strip() or 0)
    rec_duration = float(raw[244:252].decode("ascii", errors="ignore").strip() or 1.0)
    num_signals = int(raw[252:256].decode("ascii", errors="ignore").strip() or 0)
    if num_signals <= 0 or header_bytes <= 0 or len(raw) <= header_bytes:
        raise ECGReadError("Unsupported EDF header.")

    pos = 256
    labels = [raw[pos + i * 16 : pos + (i + 1) * 16].decode("ascii", errors="ignore").strip() for i in range(num_signals)]
    pos += num_signals * (16 + 80 + 8)
    phys_min = [float(raw[pos + i * 8 : pos + (i + 1) * 8].decode("ascii", errors="ignore").strip()) for i in range(num_signals)]
    pos += num_signals * 8
    phys_max = [float(raw[pos + i * 8 : pos + (i + 1) * 8].decode("ascii", errors="ignore").strip()) for i in range(num_signals)]
    pos += num_signals * 8
    dig_min = [float(raw[pos + i * 8 : pos + (i + 1) * 8].decode("ascii", errors="ignore").strip()) for i in range(num_signals)]
    pos += num_signals * 8
    dig_max = [float(raw[pos + i * 8 : pos + (i + 1) * 8].decode("ascii", errors="ignore").strip()) for i in range(num_signals)]
    pos += num_signals * (8 + 80)
    samples_per_rec = [int(raw[pos + i * 8 : pos + (i + 1) * 8].decode("ascii", errors="ignore").strip()) for i in range(num_signals)]

    idx = next((i for i, lbl in enumerate(labels) if "ecg" in lbl.lower() or "ekg" in lbl.lower()), 0)
    spr = samples_per_rec[idx]
    fs = spr / rec_duration if rec_duration > 0 else DEFAULT_SAMPLE_RATE
    total_per_rec = sum(samples_per_rec)
    data = np.frombuffer(raw[header_bytes:], dtype="<i2")
    n_rec = num_records if num_records > 0 else (data.size // total_per_rec)
    offset = sum(samples_per_rec[:idx])

    chunks = []
    for r in range(n_rec):
        start = r * total_per_rec + offset
        end = start + spr
        if end <= data.size:
            chunks.append(data[start:end])
    if not chunks:
        raise ECGReadError("No ECG samples found in EDF file.")
    dig = np.concatenate(chunks).astype(np.float32)
    denom = dig_max[idx] - dig_min[idx]
    scale = (phys_max[idx] - phys_min[idx]) / denom if denom != 0 else 1.0
    phys = (dig - dig_min[idx]) * scale + phys_min[idx]
    return ECGData(path.name, phys.astype(np.float32), float(fs), num_signals, "EDF")


def _read_dicom_waveform(path: Path) -> ECGData:
    import pydicom  # type: ignore

    ds = pydicom.dcmread(str(path), force=True)
    seq = getattr(ds, "WaveformSequence", None)
    if not seq:
        raise ECGReadError("DICOM file does not contain WaveformSequence ECG data.")
    item = seq[0]
    n_channels = int(item.NumberOfWaveformChannels)
    fs = float(item.SamplingFrequency)
    bits = int(item.WaveformBitsAllocated)
    raw = bytes(item.WaveformData)
    dtype = np.int16 if bits == 16 else (np.int32 if bits == 32 else np.int8)
    arr = np.frombuffer(raw, dtype=dtype).astype(np.float32)
    if n_channels > 1 and arr.size >= n_channels:
        arr = arr[: (arr.size // n_channels) * n_channels].reshape(-1, n_channels)
    signal, leads = _to_1d_signal(arr)
    return ECGData(path.name, signal, fs, leads, "DICOM Waveform")


def read_ecg_file(file_path: str | Path) -> ECGData:
    """Read an ECG waveform from supported clinical and research formats."""
    path = Path(file_path)
    if not path.is_file():
        raise ECGReadError("File not found.")
    ext = path.suffix.lower()
    if ext == ".csv":
        return _read_delimited(path, ",")
    if ext == ".tsv":
        return _read_delimited(path, "\t")
    if ext == ".txt":
        return _read_delimited(path, None)
    if ext == ".json":
        return _read_json(path)
    if ext in {".npy", ".npz"}:
        return _read_numpy(path)
    if ext in {".hea", ".dat"}:
        return _read_wfdb(path)
    if ext == ".edf":
        return _read_edf(path)
    if ext in {".dcm", ".dicom"}:
        return _read_dicom_waveform(path)
    raise ECGReadError(f"Unsupported ECG format: {ext}")
