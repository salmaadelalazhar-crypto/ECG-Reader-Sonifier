"""Unit tests for ECG Reader & Sonifier (readers, analysis, sonification, i18n)."""
import io
import json
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core.audio_engine import sonify_ecg_bytes
from core.ecg_analysis import analyze_ecg, build_ecg_excel_bytes
from core.ecg_readers import read_ecg_file
from desktop.i18n import select_language


def _make_synthetic_ecg(fs: float = 250.0, duration: float = 10.0, beat_times=None) -> np.ndarray:
    t = np.arange(int(fs * duration), dtype=np.float32) / fs
    sig = 0.02 * np.sin(2.0 * np.pi * 0.25 * t)  # gentle baseline drift
    if beat_times is None:
        beat_times = np.arange(0.6, duration - 0.3, 0.8)  # 75 BPM regular
    for bt in beat_times:
        sig += 1.2 * np.exp(-((t - bt) ** 2) / (2 * 0.012 ** 2))
        sig -= 0.25 * np.exp(-((t - (bt - 0.025)) ** 2) / (2 * 0.008 ** 2))
        sig -= 0.3 * np.exp(-((t - (bt + 0.025)) ** 2) / (2 * 0.008 ** 2))
        sig += 0.3 * np.exp(-((t - (bt + 0.22)) ** 2) / (2 * 0.04 ** 2))
    return sig.astype(np.float32)


class ECGTests(unittest.TestCase):
    def test_language_selection(self):
        self.assertEqual(select_language("ar-EG"), "ar")
        self.assertEqual(select_language("ar_SA"), "ar")
        self.assertEqual(select_language("en-US"), "en")
        self.assertEqual(select_language("fr-FR"), "en")
        self.assertEqual(select_language(None), "en")

    def test_regular_ecg_csv_analysis_and_sonification(self):
        sig = _make_synthetic_ecg(fs=250.0, duration=10.0)
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "regular.csv"
            lines = ["# fs=250"] + [f"{v:.5f}" for v in sig]
            fp.write_text("\n".join(lines), encoding="utf-8")

            ecg = read_ecg_file(fp)
            self.assertEqual(ecg.sample_rate, 250.0)
            with patch.dict(os.environ, {"ECG_DEVICE_LANGUAGE": "ar"}):
                analysis = analyze_ecg(ecg)
            self.assertIsNotNone(analysis.bpm)
            self.assertAlmostEqual(analysis.bpm, 75.0, delta=4.0)
            self.assertEqual(analysis.rhythm_label, "إيقاع منتظم")

            audio_bytes, ext = sonify_ecg_bytes(analysis, max_duration_sec=5.0)
            self.assertGreater(len(audio_bytes), 500)
            self.assertIn(ext, (".mp3", ".wav"))
            if ext == ".wav":
                with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                    self.assertEqual(wf.getnchannels(), 1)
                    self.assertEqual(wf.getframerate(), 22050)

    def test_irregular_rhythm_detection_json(self):
        beats = [0.5, 1.1, 2.3, 2.9, 4.1, 4.7, 5.9, 6.5, 7.8, 8.4, 9.5]
        sig = _make_synthetic_ecg(fs=250.0, duration=10.0, beat_times=beats)
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "irregular.json"
            fp.write_text(json.dumps({"fs": 250, "signal": sig.tolist()}), encoding="utf-8")

            ecg = read_ecg_file(fp)
            with patch.dict(os.environ, {"ECG_DEVICE_LANGUAGE": "en"}):
                analysis = analyze_ecg(ecg)
            self.assertEqual(analysis.rhythm_label, "Irregular rhythm")
            self.assertGreater(analysis.beat_count, 6)

    def test_numpy_and_tsv_with_time_col(self):
        sig = _make_synthetic_ecg(fs=200.0, duration=6.0)
        t = np.arange(sig.size, dtype=np.float32) / 200.0
        with tempfile.TemporaryDirectory() as td:
            npz = Path(td) / "sample.npz"
            np.savez(npz, ecg=sig, fs=200.0)
            ecg_npz = read_ecg_file(npz)
            self.assertEqual(ecg_npz.sample_rate, 200.0)

            tsv = Path(td) / "sample.tsv"
            tsv.write_text("\n".join(f"{ti:.6f}\t{vi:.5f}" for ti, vi in zip(t, sig)), encoding="utf-8")
            ecg_tsv = read_ecg_file(tsv)
            self.assertAlmostEqual(ecg_tsv.sample_rate, 200.0, delta=1.0)


    def test_excel_export_contains_summary_and_beats(self):
        import openpyxl
        sig = _make_synthetic_ecg(fs=250.0, duration=8.0)
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "ecg_excel.csv"
            fp.write_text("\n".join(["# fs=250"] + [f"{v:.5f}" for v in sig]), encoding="utf-8")
            ecg = read_ecg_file(fp)
            with patch.dict(os.environ, {"ECG_DEVICE_LANGUAGE": "ar"}):
                analysis = analyze_ecg(ecg)
                data = build_ecg_excel_bytes(analysis)
            wb = openpyxl.load_workbook(io.BytesIO(data))
            self.assertEqual(len(wb.sheetnames), 2)
            self.assertTrue(wb.worksheets[0].sheet_view.rightToLeft)
            self.assertGreater(wb.worksheets[1].max_row, 5)

if __name__ == "__main__":
    unittest.main()
