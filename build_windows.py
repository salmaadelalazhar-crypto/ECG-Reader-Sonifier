# -*- coding: utf-8 -*-
"""Build ECGReaderSonifier.exe on Windows."""
import sys
from pathlib import Path
import PyInstaller.__main__

if sys.platform != "win32":
    raise SystemExit("Windows EXE must be built on Windows (use GitHub Actions).")

root = Path(__file__).resolve().parent
args = [
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name=ECGReaderSonifier",
    "--paths=" + str(root),
    "--add-data=" + str(root / "desktop" / "translations.json") + ";desktop",
    "--hidden-import=PySide6.QtMultimedia",
    "--hidden-import=pyttsx3.drivers",
    "--hidden-import=pyttsx3.drivers.sapi5",
    "--hidden-import=pythoncom",
    "--hidden-import=pywintypes",
    "--hidden-import=lameenc",
    "--collect-submodules=comtypes",
    "--collect-all=pydicom",
    "--exclude-module=PySide6.QtWebEngineCore",
    "--exclude-module=PySide6.QtWebEngineWidgets",
    "--exclude-module=tkinter",
    str(root / "main.py"),
]
PyInstaller.__main__.run(args)
