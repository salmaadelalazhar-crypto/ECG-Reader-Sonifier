"""Accessible Qt widgets including inline audio player with MP3 download."""
import atexit
import os
import tempfile

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QKeySequence
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from desktop.i18n import tr

_TEMP_FILES: set[str] = set()


def _remove_quietly(path: str | None) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            return
    if path:
        _TEMP_FILES.discard(path)


@atexit.register
def _cleanup_all() -> None:
    for p in list(_TEMP_FILES):
        _remove_quietly(p)


class AccessibleButton(QPushButton):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)


def label(text: str, role: str | None = None) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    if role:
        lbl.setObjectName(role)
    return lbl


def button(text: str, kind: str | None = None) -> AccessibleButton:
    btn = AccessibleButton(text)
    btn.setAccessibleName(text)
    if kind:
        btn.setProperty("kind", kind)
    return btn


def notice(text: str, tone: str = "info") -> QLabel:
    lbl = label(text)
    lbl.setProperty("tone", tone)
    lbl.setAccessibleName(text)
    return lbl


def save_bytes(parent: QWidget, data: bytes, default_name: str, ext: str) -> None:
    if ext == ".xlsx":
        file_filter = "Excel Files (*.xlsx)"
    elif ext == ".mp3":
        file_filter = "MP3 Audio (*.mp3)"
    else:
        file_filter = "WAV Audio (*.wav)"
    path, _ = QFileDialog.getSaveFileName(parent, tr("حفظ الملف"), default_name, file_filter)
    if path:
        with open(path, "wb") as handle:
            handle.write(data)


class AudioPlayerBlock(QWidget):
    """Inline local audio player with download button."""

    def __init__(
        self,
        audio_bytes: bytes,
        ext: str,
        default_stem: str,
        play_label: str,
        download_label: str,
        shortcut: str | None = None,
    ):
        super().__init__()
        self._data = audio_bytes
        self._ext = ext if ext in (".mp3", ".wav") else ".mp3"
        self._default_name = f"{default_stem}{self._ext}"
        self._temp_path: str | None = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.play_btn = button(play_label)
        if shortcut:
            self.play_btn.setShortcut(QKeySequence(shortcut))
        self.download_btn = button(download_label, kind="download")
        lay.addWidget(self.play_btn)
        lay.addWidget(self.download_btn)

        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_out)

        fd, path = tempfile.mkstemp(suffix=self._ext)
        os.write(fd, audio_bytes)
        os.close(fd)
        self._temp_path = path
        _TEMP_FILES.add(path)
        self.destroyed.connect(lambda *_, p=path: _remove_quietly(p))
        self.player.setSource(QUrl.fromLocalFile(path))

        self.play_btn.clicked.connect(self.toggle_play)
        self.download_btn.clicked.connect(self.download)

    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop_audio(self) -> None:
        self.player.stop()

    def download(self) -> None:
        save_bytes(self, self._data, self._default_name, self._ext)
