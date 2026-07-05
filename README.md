# 🩺 Doctor Time Saver — AI Agent (FREE / Ollama Edition)

A professional dashboard for analyzing medical reports — lab tests,
ultrasound, X-ray, prescriptions, CSF reports, and more. Upload a file
or paste text, and get an AI-powered analysis in plain, simple English,
with a sidebar that keeps a history of every report you've checked.

✅ **100% FREE** — no API key, no billing, no subscription.
Everything runs on your local machine (via Ollama), so your data never
leaves your computer.

**⚠️ Disclaimer:** This tool is for informational purposes only. It cannot
replace a doctor. Always get final medical advice from your physician.

---

## 📁 Project Structure

```
doctor_time_saver/
├── app.py                  # Main Flask application
├── requirements.txt        # Python dependencies
├── history.json            # Auto-created - stores report history (local only)
├── templates/
│   └── index.html          # Dashboard shell (sidebar + main panel)
├── static/
│   ├── css/dashboard.css   # Dashboard design system
│   └── js/dashboard.js     # Dashboard interactivity
├── uploads/                # Uploaded files are saved here
└── README.md
```

---

## 🖥️ What the dashboard gives you

- **Sidebar history** — every report you analyze is saved locally and
  listed in the sidebar, so you can revisit past results without
  re-uploading. Click an entry to view it again, or delete it.
- **Upload or paste** — drag-and-drop a PDF/image, or paste report text
  directly, switchable via tabs.
- **Live engine status** — the sidebar and top bar show whether the
  Ollama engine is online and which model is active.
- **Clean analysis view** — each result shows the source file, the
  timestamp, the plain-English analysis, and a collapsible "view
  extracted text" panel so you can verify what the AI actually read.

---

## ⚙️ Setup Instructions

### 1. System Dependencies (needed for OCR)

**Ubuntu/Debian:**
```bash
sudo apt-get update
sudo apt-get install tesseract-ocr poppler-utils
```

**macOS:**
```bash
brew install tesseract poppler
```

**Windows:**
- Install Tesseract: https://github.com/UB-Mannheim/tesseract/wiki
- Install Poppler: https://github.com/oschwartz10612/poppler-windows/releases
- Add both to your PATH.

### 2. Install Ollama (FREE Local AI — No API Key)

**Step A — Install Ollama:**
- From the website: https://ollama.com/download
- Linux: `curl -fsSL https://ollama.com/install.sh | sh`

**Step B — Start the Ollama server** (if it doesn't start automatically):
```bash
ollama serve
```

**Step C — Download the free model:**
```bash
ollama pull gemma4        # Recommended - Google's newest model (text + image)
```

> 📦 **gemma4 comes in different sizes** — pick based on your system's RAM:
>
> | Variant | RAM Needed | Use Case |
> |---|---|---|
> | `gemma4:e2b` | ~4GB | Lightest (low-end PC) |
> | `gemma4:e4b` | ~6GB | Light, decent quality |
> | `gemma4:12b` | ~10GB | **Balanced (Recommended)** |
> | `gemma4:26b` | ~16GB+ | More accurate (MoE) |
> | `gemma4:31b` | ~20GB+ | Most powerful |
>
> The default `gemma4` (without a tag) uses about the same resources as
> `gemma4:e4b`. To pull a specific size: `ollama pull gemma4:12b`

> 🖼️ **Bonus:** gemma4 can understand images **directly** (it's a vision
> model)! So when you upload a photo of a prescription/report, the app
> sends it straight to gemma4 — giving more accurate results than OCR
> alone, especially for handwritten reports.

> 💡 If you want to use a different model/size, set this environment
> variable:
> ```bash
> export OLLAMA_MODEL="gemma4:12b"
> ```

### 3. Python Dependencies

```bash
cd doctor_time_saver
pip install -r requirements.txt
```

### 4. Run the App

```bash
python app.py
```

Open in browser: **http://127.0.0.1:5000**

> ✅ The console should show "Ollama connected". If you see a warning
> instead, check steps B and C above.

---

## 🧪 Usage

1. Use the **File Upload tab** to upload a **PDF or image** of ANY lab/
   medical report — CBC, LFT, RFT, lipid profile, CSF, biopsy, culture,
   ultrasound, X-ray, prescriptions, discharge summaries, etc. — not
   limited to any single test type. Or use the **Paste Text tab** to
   paste the report text directly.
2. **Multi-page PDFs are fully supported** — every page is read (text
   extraction covers all pages, and when using a vision model like
   gemma4, all pages are sent to the AI together so nothing is missed).
3. If you have a specific question (e.g. "Is this normal?" or "What does
   this kidney function test mean?"), type it in the question box.
4. Click **"Analyze Report"**.
5. The result will be displayed in plain English with bullet points,
   going through each test/value found in the report.
6. Click "View extracted text" to verify whether the OCR/extraction
   correctly read the text.

---

## 🔧 Customization

- **System Prompt** (the `SYSTEM_PROMPT` variable in `app.py`) can be
  edited to change the AI's tone/style.
- **Model size** — change with: `export OLLAMA_MODEL="gemma4:26b"`
  (or any other Ollama model you've pulled).
- **Ollama host** if running on a different machine/port:
  `export OLLAMA_HOST="http://192.168.1.10:11434"`
- **Max upload size** is controlled by the `MAX_CONTENT_LENGTH` variable.

## 💻 System Requirements (for Ollama)

| Model | Min RAM | Vision Support | Speed |
|---|---|---|---|
| gemma4:e2b | 4GB | ✅ | Fastest |
| gemma4:e4b | 6GB | ✅ | Fast |
| gemma4:12b | 10GB | ✅ | Balanced (Recommended) |
| gemma4:26b | 16GB+ | ✅ | More accurate (MoE) |
| gemma4:31b | 20GB+ | ✅ | Most powerful |
| phi3 (alternative) | 4GB | ❌ | Fast, text-only |

> 💡 No GPU? No problem — it'll run on CPU, just a bit slower.
> "Vision support" means the model can understand images directly
> (more accurate than OCR for handwritten prescriptions).

---

## 🚀 Production Deployment Notes

This is a development server (`debug=True`). For production:

```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8000 app:app
```

And set `debug=False` in `app.py`.

---

## ❗ Common Issues

| Problem | Solution |
|---|---|
| "Ollama server not reachable" error | Run `ollama serve` in a terminal |
| "Model not installed" error | Run `ollama pull gemma4` |
| OCR isn't extracting anything | Check Tesseract install: `tesseract --version` |
| PDF text isn't extracting / PDF pages look empty | Check Poppler install: `pdftoppm -v` (needed for both text fallback and the vision page-image path) |
| Only some pages of a PDF were analyzed | Make sure you're using a vision model (gemma4) — all pages are sent together; with text-only models, very large multi-page PDFs may need to be split |
| Poor results from blurry images | gemma4's vision model handles it, but a clearer photo helps |
| Responses are very slow | Try a smaller variant: `ollama pull gemma4:e2b` |
| Low RAM / system running slow | Use `export OLLAMA_MODEL="gemma4:e2b"` |

---

**Made for faster, simpler understanding of medical reports.** 🙏
