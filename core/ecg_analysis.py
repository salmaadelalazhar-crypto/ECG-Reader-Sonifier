"""Pure-NumPy ECG preprocessing, R-peak detection, rhythm stats, and summary builder."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core.ecg_readers import ECGData
from desktop.i18n import tr


@dataclass
class ECGAnalysis:
    filename: str
    format_name: str
    sample_rate: float
    duration_sec: float
    leads: int
    filtered_signal: np.ndarray
    r_peaks: np.ndarray
    beat_count: int
    bpm: float | None
    rr_min_ms: float | None
    rr_max_ms: float | None
    rr_sdnn_ms: float | None
    rhythm_label: str
    summary_lines: list[str]


def _moving_average(x: np.ndarray, window: int) -> np.ndarray:
    window = max(1, int(window))
    if window == 1 or x.size <= window:
        return x.copy()
    kernel = np.ones(window, dtype=np.float32) / float(window)
    return np.convolve(x, kernel, mode="same").astype(np.float32)


def preprocess_ecg(signal: np.ndarray, sample_rate: float) -> np.ndarray:
    """Remove baseline drift and light high-frequency noise using moving averages."""
    sig = np.asarray(signal, dtype=np.float32)
    sig = sig - float(np.median(sig))
    baseline = _moving_average(sig, max(3, int(sample_rate * 0.6)))
    detrended = sig - baseline
    smooth = _moving_average(detrended, max(1, int(sample_rate * 0.025)))
    # Ensure positive dominant QRS polarity for peak detection
    if abs(float(np.min(smooth))) > abs(float(np.max(smooth))) * 1.15:
        smooth = -smooth
    return smooth


def detect_r_peaks(filtered: np.ndarray, sample_rate: float) -> np.ndarray:
    """Simple adaptive R-peak detector with refractory period."""
    if filtered.size < int(sample_rate * 0.5):
        return np.array([], dtype=np.int64)
    abs_sig = np.maximum(filtered, 0.0)
    peak_scale = float(np.percentile(abs_sig, 99.5))
    if peak_scale <= 1e-6:
        return np.array([], dtype=np.int64)

    threshold = max(peak_scale * 0.45, float(np.mean(abs_sig) + 1.8 * np.std(abs_sig)))
    min_distance = max(1, int(sample_rate * 0.25))  # up to 240 BPM

    above = np.where(abs_sig >= threshold)[0]
    if above.size == 0:
        return np.array([], dtype=np.int64)

    peaks: list[int] = []
    # Group contiguous threshold crossings into candidate beats
    groups = np.split(above, np.where(np.diff(above) > min_distance)[0] + 1)
    for grp in groups:
        if grp.size == 0:
            continue
        p = int(grp[np.argmax(abs_sig[grp])])
        if not peaks or (p - peaks[-1]) >= min_distance:
            peaks.append(p)
        elif abs_sig[p] > abs_sig[peaks[-1]]:
            peaks[-1] = p
    return np.asarray(peaks, dtype=np.int64)


def classify_rhythm(rr_ms: np.ndarray) -> tuple[str, float | None]:
    if rr_ms.size < 2:
        return tr("غير كافٍ لتقييم الانتظام"), None
    sdnn = float(np.std(rr_ms))
    cv = sdnn / float(np.mean(rr_ms)) if np.mean(rr_ms) > 0 else 0.0
    if cv < 0.08:
        return tr("إيقاع منتظم"), sdnn
    if cv < 0.16:
        return tr("إيقاع غير منتظم بشكل طفيف"), sdnn
    return tr("إيقاع غير منتظم"), sdnn


def analyze_ecg(ecg: ECGData) -> ECGAnalysis:
    fs = float(ecg.sample_rate)
    duration = float(ecg.signal.size) / fs if fs > 0 else 0.0
    filtered = preprocess_ecg(ecg.signal, fs)
    peaks = detect_r_peaks(filtered, fs)

    if peaks.size >= 2:
        rr_ms = (np.diff(peaks) / fs) * 1000.0
        bpm = float(60000.0 / np.mean(rr_ms)) if np.mean(rr_ms) > 0 else None
        rr_min = float(np.min(rr_ms))
        rr_max = float(np.max(rr_ms))
        rhythm, sdnn = classify_rhythm(rr_ms)
    else:
        bpm = rr_min = rr_max = sdnn = None
        rhythm = tr("غير كافٍ لتقييم الانتظام")

    lines = [
        tr("تحليل تخطيط القلب للملف {v0}.", v0=ecg.filename),
        tr("مدة التسجيل {v0:.1f} ثانية بمعدل {v1:.0f} عيّنة في الثانية، وعدد القنوات {v2}.",
           v0=duration, v1=fs, v2=ecg.leads),
        tr("تم رصد {v0} نبضة.", v0=int(peaks.size)),
    ]
    if bpm is not None:
        lines.append(tr("متوسط معدل النبض {v0:.1f} نبضة في الدقيقة.", v0=bpm))
        lines.append(tr("وصف الإيقاع: {v0}.", v0=rhythm))
        lines.append(tr(
            "الفواصل بين النبضات من {v0:.0f} إلى {v1:.0f} مللي ثانية، ومؤشر التباين SDNN يساوي {v2:.1f} مللي ثانية.",
            v0=rr_min, v1=rr_max, v2=sdnn or 0.0,
        ))
    else:
        lines.append(tr("لم تُكتشف نبضات كافية لحساب معدل النبض بدقة."))

    lines.append(tr("تنبيه طبي: هذا التحليل إحصائي مساعد لاستكشاف الإشارة فقط ولا يُغني عن التقييم الطبي المختص."))

    return ECGAnalysis(
        filename=ecg.filename,
        format_name=ecg.format_name,
        sample_rate=fs,
        duration_sec=duration,
        leads=ecg.leads,
        filtered_signal=filtered,
        r_peaks=peaks,
        beat_count=int(peaks.size),
        bpm=bpm,
        rr_min_ms=rr_min,
        rr_max_ms=rr_max,
        rr_sdnn_ms=sdnn,
        rhythm_label=rhythm,
        summary_lines=lines,
    )


def build_ecg_excel_bytes(analysis: ECGAnalysis) -> bytes:
    """Export ECG summary, key metrics, and beat-by-beat R-R intervals as an Excel workbook."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from desktop.i18n import is_arabic

    arabic = is_arabic()
    wb = Workbook()

    # Sheet 1: Summary & key metrics
    summary_ws = wb.active
    summary_ws.title = tr("ملخص تخطيط القلب")[:31]
    summary_ws.sheet_view.rightToLeft = arabic
    summary_ws.append([tr("البيان"), tr("القيمة")])

    rows = [
        (tr("اسم الملف"), f"{analysis.filename} ({analysis.format_name})"),
        (tr("معدل العيّنات"), f"{analysis.sample_rate:.0f} Hz"),
        (tr("مدة التسجيل"), f"{analysis.duration_sec:.1f} s"),
        (tr("عدد القنوات"), str(analysis.leads)),
        (tr("عدد النبضات المكتشفة"), str(analysis.beat_count)),
        (tr("متوسط معدل النبض"), f"{analysis.bpm:.1f} BPM" if analysis.bpm is not None else "—"),
        (tr("انتظام الإيقاع"), analysis.rhythm_label),
        (
            tr("مدى الفواصل بين النبضات (R-R)"),
            f"{analysis.rr_min_ms:.0f}–{analysis.rr_max_ms:.0f} ms"
            if analysis.rr_min_ms is not None and analysis.rr_max_ms is not None
            else "—",
        ),
        (
            tr("تباين SDNN"),
            f"{analysis.rr_sdnn_ms:.1f} ms" if analysis.rr_sdnn_ms is not None else "—",
        ),
    ]
    for k, v in rows:
        summary_ws.append([k, v])
    summary_ws.append(["", ""])
    for line in analysis.summary_lines:
        summary_ws.append([tr("ملخص تخطيط القلب"), line])

    # Sheet 2: Beat-by-beat R-R table
    beats_ws = wb.create_sheet(tr("النبضات وفواصل R-R")[:31])
    beats_ws.sheet_view.rightToLeft = arabic
    beats_ws.append([
        tr("رقم النبضة"),
        tr("موضع القمة (عيّنة)"),
        tr("الزمن (ثانية)"),
        tr("فاصل R-R (مللي ثانية)"),
        tr("النبض اللحظي (BPM)"),
    ])
    prev_peak = None
    for idx, peak in enumerate(analysis.r_peaks, start=1):
        peak_i = int(peak)
        sec = peak_i / analysis.sample_rate if analysis.sample_rate > 0 else 0.0
        if prev_peak is not None and analysis.sample_rate > 0:
            rr_ms = ((peak_i - prev_peak) / analysis.sample_rate) * 1000.0
            inst_bpm = 60000.0 / rr_ms if rr_ms > 0 else 0.0
            beats_ws.append([idx, peak_i, round(sec, 3), round(rr_ms, 1), round(inst_bpm, 1)])
        else:
            beats_ws.append([idx, peak_i, round(sec, 3), "", ""])
        prev_peak = peak_i

    header_fill = PatternFill(fill_type="solid", fgColor="136F85")
    header_font = Font(name="Segoe UI", color="FFFFFF", bold=True, size=11)
    align_h = "right" if arabic else "left"
    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions if ws.max_row > 1 else "A1"
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal=align_h, vertical="center")
        for col_cells in ws.columns:
            width = max((len(str(c.value or "")) for c in col_cells), default=10)
            ws.column_dimensions[get_column_letter(col_cells[0].column)].width = min(max(width + 3, 12), 48)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(horizontal=align_h, vertical="top", wrap_text=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
