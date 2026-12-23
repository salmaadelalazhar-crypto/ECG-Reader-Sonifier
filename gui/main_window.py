"""Main accessible window for ECG Reader & Sonifier with drag-and-drop."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QMainWindow,
    QProgressBar,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.audio_engine import sonify_ecg_bytes, synthesize_summary_bytes
from core.ecg_analysis import ECGAnalysis, analyze_ecg, build_ecg_excel_bytes
from core.ecg_readers import SUPPORTED_EXTENSIONS, read_ecg_file
from desktop.i18n import is_arabic, language, tr
from gui.widgets import AudioPlayerBlock, button, label, notice, save_bytes
from gui.workers import run_task


def _process_ecg(path: str):
    ecg = read_ecg_file(path)
    analysis = analyze_ecg(ecg)
    son_bytes, son_ext = sonify_ecg_bytes(analysis)
    summary_text = " ".join(analysis.summary_lines)
    speech_result = None
    speech_error = None
    try:
        speech_result = synthesize_summary_bytes(summary_text, lang=language())
    except Exception as exc:
        speech_error = str(exc)
    return analysis, (son_bytes, son_ext), speech_result, speech_error


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("قارئ ومُسْمِع تخطيط القلب (ECG Reader & Sonifier)"))
        self.resize(980, 760)
        self.setAcceptDrops(True)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_arabic() else Qt.LayoutDirection.LeftToRight)
        self._task = None
        self._players: list[AudioPlayerBlock] = []
        self._build_ui()
        QShortcut(QKeySequence("Ctrl+O"), self, self.choose_file)

    def _build_ui(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        self.root = QVBoxLayout(container)
        self.root.setContentsMargins(22, 22, 22, 22)
        self.root.setSpacing(14)
        scroll.setWidget(container)
        self.setCentralWidget(scroll)

        header = QHBoxLayout()
        header.addWidget(label(tr("قارئ ومُسْمِع تخطيط القلب"), "title"), 1)
        self.open_btn = button(tr("📂 اختر ملف ECG (Ctrl+O)"), kind="primary")
        self.open_btn.clicked.connect(self.choose_file)
        header.addWidget(self.open_btn)
        self.root.addLayout(header)

        self.status_box = QVBoxLayout()
        self.status_box.addWidget(notice(tr("اسحب وأفلت ملف تخطيط القلب هنا أو اضغط Ctrl+O لاختيار ملف.")))
        self.root.addLayout(self.status_box)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.root.addWidget(self.progress)

        self.content_box = QVBoxLayout()
        self.content_box.setSpacing(14)
        self.root.addLayout(self.content_box)
        self.root.addStretch(1)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls and Path(urls[0].toLocalFile()).suffix.lower() in SUPPORTED_EXTENSIONS:
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if os.path.isfile(path):
                self.open_path(path)

    def choose_file(self) -> None:
        filters = tr("ملفات تخطيط القلب (*.csv *.tsv *.txt *.dat *.hea *.dcm *.edf *.json *.npy *.npz);;جميع الملفات (*.*)")
        path, _ = QFileDialog.getOpenFileName(self, tr("اختر ملف تخطيط قلب"), "", filters)
        if path:
            self.open_path(path)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def open_path(self, path: str) -> None:
        if not path or not os.path.isfile(path):
            return
        for p in self._players:
            p.stop_audio()
        self._players.clear()
        self._clear_layout(self.content_box)
        self._clear_layout(self.status_box)
        self.status_box.addWidget(notice(tr("جارٍ قراءة وتحليل ملف تخطيط القلب وتوليد الصوت...")))
        self.progress.setVisible(True)
        self.open_btn.setEnabled(False)
        self._task = run_task(_process_ecg, path, on_done=self._on_done, on_error=self._on_error)

    def _on_error(self, error) -> None:
        self.progress.setVisible(False)
        self.open_btn.setEnabled(True)
        self._clear_layout(self.status_box)
        msg = f"{tr('تعذّر فتح الملف أو قراءة بيانات تخطيط القلب.')}\n{error}"
        self.status_box.addWidget(notice(msg, "error"))

    def _build_metrics_table(self, analysis: ECGAnalysis) -> QTableWidget:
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
        table = QTableWidget(len(rows), 2)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for r, (k, v) in enumerate(rows):
            for c, txt in enumerate((k, v)):
                item = QTableWidgetItem(txt)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                table.setItem(r, c, item)
        return table

    def _on_done(self, result) -> None:
        analysis, (son_bytes, son_ext), speech_result, _speech_error = result
        self.progress.setVisible(False)
        self.open_btn.setEnabled(True)
        self._clear_layout(self.status_box)

        stem = Path(analysis.filename).stem or "ecg"

        self.content_box.addWidget(label(tr("ملخص تخطيط القلب"), "h2"))
        summary_lbl = label("\n".join(analysis.summary_lines), "report")
        summary_lbl.setAccessibleName(tr("ملخص تخطيط القلب"))
        self.content_box.addWidget(summary_lbl)

        self.content_box.addWidget(self._build_metrics_table(analysis))

        self.excel_btn = button(tr("⬇️ تنزيل التقرير (Excel)"), kind="download")
        self.excel_btn.clicked.connect(
            lambda _checked=False, a=analysis, s=stem: save_bytes(
                self, build_ecg_excel_bytes(a), f"{s}_ecg_report.xlsx", ".xlsx"
            )
        )
        self.content_box.addWidget(self.excel_btn)

        if speech_result is not None:
            sp_bytes, sp_ext = speech_result
            sp_player = AudioPlayerBlock(
                sp_bytes,
                sp_ext,
                f"{stem}_summary",
                tr("تشغيل/إيقاف صوت الملخص"),
                tr("⬇️ تنزيل ملخص الصوت (MP3)"),
            )
            self._players.append(sp_player)
            self.content_box.addWidget(sp_player)
        else:
            self.content_box.addWidget(notice(tr("الصوت النصي غير متاح في هذه البيئة، لكن يمكنك قراءة الملخص بقارئ الشاشة وسماع موجة التخطيط.")))

        self.content_box.addWidget(label(tr("تمثيل الموجة صوتياً (Sonification)"), "h2"))
        son_player = AudioPlayerBlock(
            son_bytes,
            son_ext,
            f"{stem}_sonification",
            tr("تشغيل/إيقاف موجة الصوت (Space)"),
            tr("⬇️ تنزيل السونيفيكيشن (MP3)"),
            shortcut="Space",
        )
        self._players.append(son_player)
        self.content_box.addWidget(son_player)
