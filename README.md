# قارئ ومُسْمِع تخطيط القلب (ECG Reader & Sonifier)

تطبيق ويندوز خفيف وميسّر مبني بـ **PySide6 (Qt)** يعمل **محلياً بالكامل بدون إنترنت** لقراءة ملفات تخطيط القلب (`ECG`/`EKG`) وتحويلها إلى ملخص وصفي مسموع وصوت موجات (`Sonification`) بصيغة **MP3**.

## المميزات الرئيسية
- **اختيار اللغة تلقائياً:** العربية عند استخدام ويندوز باللغة العربية، والإنجليزية افتراضياً لأي لغة أخرى.
- **فتح الملفات والسحب والإفلات:** يدعم `CSV` و`TSV` و`TXT` و`JSON` و`NPY` و`NPZ` و`WFDB` (`.hea`/`.dat`) و`EDF` و`DICOM Waveform` (`.dcm`).
- **تحليل إحصائي واضح:** معدل النبض (`BPM`)، عدد النبضات، انتظام الإيقاع (منتظم / غير منتظم)، مدى الفواصل `R-R`، وتباين `SDNN`.
- **صوت خفيف أوفلاين 100%:** نطق الملخص عبر **`pyttsx3`** مع ضغط **MP3 حقيقي** عبر **`lameenc`**، وتحويل الموجة نفسها لنغمات واضحة قابلة للتشغيل (`Space`) والتنزيل بصيغة **MP3**.
- **تصدير `Excel`:** تنزيل ملف `.xlsx` بورقتين (ملخص القياسات + جدول كل نبضة وفواصل `R-R` والنبض اللحظي) باتجاه `RTL` في العربية.

## التشغيل من المصدر
```bash
python -m pip install -r requirements.txt
python main.py
```

## English
Lightweight, 100% offline **PySide6 (Qt)** desktop app for blind and low-vision clinicians to analyze ECG files (`CSV`, `TSV`, `TXT`, `JSON`, `NPY`, `NPZ`, `WFDB`, `EDF`, `DICOM Waveform`), listen to a spoken summary (via `pyttsx3` + `lameenc` MP3), play/download **ECG waveform sonification** as MP3, and export a two-sheet **Excel** report (summary + beat-by-beat R-R table). Language follows Windows UI language (Arabic → Arabic, anything else → English).
