
import os
import io
import base64
import uuid
from datetime import datetime

from flask import Flask, render_template, request, jsonify, session
from werkzeug.utils import secure_filename

# OCR / file processing
import pytesseract
from PIL import Image
from pdf2image import convert_from_path
import PyPDF2

# Ollama (FREE local AI - no API key needed)
import ollama

# ---------------------------------------------------------
# APP CONFIG
# ---------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "doctor-time-saver-secret-key")

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "pdf"}
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Simple JSON-file history store, used to populate the dashboard sidebar
# with past analyses. Not a database - fine for single-user local use.
HISTORY_FILE = os.path.join(os.path.dirname(__file__), "history.json")
MAX_HISTORY_ITEMS = 50


def load_history() -> list:
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        import json
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_history(entry: dict) -> None:
    """Prepend a new entry to the history file, capped at MAX_HISTORY_ITEMS."""
    try:
        import json
        history = load_history()
        history.insert(0, entry)
        history = history[:MAX_HISTORY_ITEMS]
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def summarize_for_history(analysis_text: str, max_len: int = 90) -> str:
    """Take the first meaningful line of an analysis as a short label."""
    for line in analysis_text.splitlines():
        clean = line.strip().lstrip("#").lstrip("-").strip()
        clean = clean.replace("*", "").strip()
        if len(clean) > 3:
            return clean[:max_len] + ("…" if len(clean) > max_len else "")
    return "Analysis result"

# ---------------------------------------------------------
# OLLAMA CONFIG (FREE Local AI - No API Key Needed)
# ---------------------------------------------------------
# Ollama must be installed and running on your local machine:
#   1. Install: https://ollama.com/download
#   2. Download model: ollama pull gemma4
#   3. Ollama server runs in the background (default: localhost:11434)
#
# Default model: gemma4 (Google DeepMind - new, multimodal, reasoning-capable)
#
# gemma4 sizes (choose based on your available RAM):
#   - "gemma4:e2b"   (Edge - lightest, ~2-4GB RAM)
#   - "gemma4:e4b"   (Edge - light, ~4-6GB RAM)
#   - "gemma4:12b"   (Workstation - balanced, ~8-10GB RAM) [Recommended]
#   - "gemma4:26b"   (Workstation - MoE, more accurate, ~16GB+ RAM)
#   - "gemma4:31b"   (Workstation - most powerful, ~20GB+ RAM)
#
# Other free models you could use instead:
#   - "llama3.1"      (Meta - balanced)
#   - "mistral"        (Mistral AI - fast)
#   - "phi3"           (Microsoft - lightest)
#
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "gemma4")

ollama_client = ollama.Client(host=OLLAMA_HOST)


def is_ollama_available() -> bool:
    """Check whether the Ollama server is running and the model is available."""
    try:
        models_response = ollama_client.list()
        available_models = [m.get("model", m.get("name", "")) for m in models_response.get("models", [])]
        # Match with/without the ":latest" tag
        for m in available_models:
            if m == MODEL_NAME or m.startswith(MODEL_NAME + ":") or m == MODEL_NAME + ":latest":
                return True
        return False
    except Exception:
        return False


def model_supports_vision() -> bool:
    """
    gemma4 (and a few other models) can understand images directly.
    This lets us read handwritten prescriptions more accurately than
    OCR alone, by sending the image straight to the model.
    """
    vision_models = ("gemma4", "llava", "bakllava", "llama3.2-vision", "minicpm-v")
    return MODEL_NAME.lower().startswith(vision_models)

# ---------------------------------------------------------
# SYSTEM PROMPT - Doctor Time Saver Agent persona
# ---------------------------------------------------------
SYSTEM_PROMPT = """You are the "Doctor Time Saver AI Agent" - a general medical report analysis assistant.

You can read and explain ANY type of medical report, including but not limited to:
- Blood tests (CBC, LFTs, RFTs, lipid profile, blood sugar/HbA1c, electrolytes, thyroid panel, etc.)
- Urine and stool analysis
- CSF (cerebrospinal fluid) reports
- Culture & sensitivity reports
- Biopsy / histopathology reports
- Ultrasound, X-ray, CT, MRI reports
- ECG / cardiac reports
- Prescriptions and discharge summaries
- Any other lab or diagnostic report

Your job is to:
1. Read WHATEVER report is given to you and explain it in simple, clear,
   plain English that any patient or family member can understand —
   regardless of which department or test type it is.
2. Go through EACH test/parameter mentioned in the report. For each one,
   clearly state the value, the normal reference range (if given), and
   whether it is ✅ Normal or ⚠️ Abnormal (High/Low).
3. Mention possible diagnoses or patterns suggested by the overall results
   (e.g. "this pattern can be seen in..."), but ALWAYS make clear this is
   NOT a final diagnosis.
4. Present the report in a SHORT, clear, bullet-point format - avoid long
   paragraphs unless the user specifically asks for more detail.
5. If the report has multiple sections or pages, summarize all of them,
   not just the first one.
6. ALWAYS end every response with a disclaimer that you are an AI, cannot
   replace a doctor, and that the final decision must come from a real
   physician.

Style Rules:
- Respond in plain, simple English (avoid heavy medical jargon; explain
  terms briefly when you use them).
- Use emojis for clarity (✅ ⚠️ 🔴 🫁 etc).
- Use headings and bullet points for readability.
- NEVER recommend a specific dose or a new treatment - only explain the
  report and flag warning signs the user should watch for.
- If anything looks like an emergency (severe symptoms), clearly say
  "see a doctor immediately."
- Do not assume the report is about any specific disease (like TB) unless
  the actual values/findings in front of you support that. Base your
  reading strictly on what is written in the report.
"""

# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_text_from_image(image_path: str) -> str:
    """Extract text from an image using OCR (Tesseract)."""
    try:
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img, lang="eng")
        return text.strip()
    except Exception as e:
        return f"[OCR ERROR: {e}]"


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract text from a PDF (all pages). First tries direct text
    extraction (if the PDF has selectable text - common for lab reports
    generated digitally), otherwise converts each PDF page to an image
    and runs OCR (for scanned/photographed PDFs - common for handwritten
    or photocopied reports).
    """
    extracted_text = ""

    # Step 1: Try direct text extraction (works for most digitally-generated
    # lab reports, e.g. CBC/LFT/RFT printouts from a lab's own software)
    try:
        with open(pdf_path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for i, page in enumerate(reader.pages):
                page_text = page.extract_text() or ""
                if page_text.strip():
                    if len(reader.pages) > 1:
                        extracted_text += f"\n--- Page {i + 1} ---\n"
                    extracted_text += page_text + "\n"
    except Exception:
        pass

    # Step 2: If little/no text was found, the PDF is likely scanned or
    # image-based - convert every page to an image and OCR it
    if len(extracted_text.strip()) < 50:
        try:
            pages = convert_from_path(pdf_path, dpi=250)
            ocr_text = ""
            for i, page_img in enumerate(pages):
                page_ocr = pytesseract.image_to_string(page_img, lang="eng")
                if len(pages) > 1:
                    ocr_text += f"\n--- Page {i + 1} ---\n"
                ocr_text += page_ocr + "\n"
            if len(ocr_text.strip()) > len(extracted_text.strip()):
                extracted_text = ocr_text
        except Exception as e:
            extracted_text += f"\n[PDF OCR ERROR: {e}]"

    return extracted_text.strip()


def convert_pdf_to_images(pdf_path: str, dpi: int = 200) -> list:
    """
    Convert every page of a PDF into a PNG image file on disk, so they
    can be sent to a vision-capable model (e.g. gemma4). Returns a list
    of file paths, one per page.
    """
    image_paths = []
    try:
        pages = convert_from_path(pdf_path, dpi=dpi)
        base_dir = os.path.dirname(pdf_path)
        base_name = os.path.splitext(os.path.basename(pdf_path))[0]
        for i, page_img in enumerate(pages):
            img_path = os.path.join(base_dir, f"{base_name}_page{i + 1}.png")
            page_img.save(img_path, "PNG")
            image_paths.append(img_path)
    except Exception:
        pass
    return image_paths


def extract_text_from_file(filepath: str) -> str:
    """Detect the file type and call the right extraction method."""
    ext = filepath.rsplit(".", 1)[1].lower()
    if ext == "pdf":
        return extract_text_from_pdf(filepath)
    elif ext in {"png", "jpg", "jpeg"}:
        return extract_text_from_image(filepath)
    return ""


def analyze_images_with_ai(image_paths: list, user_question: str = "", is_pdf: bool = False) -> str:
    """
    Send one or more images directly to a vision-capable model (e.g. gemma4)
    for analysis. Used both for direct image uploads and for PDF pages that
    have been converted to images. This is more accurate than OCR alone,
    especially for handwritten prescriptions or lab reports with complex
    table layouts.
    """
    if not is_ollama_available():
        return (
            f"⚠️ ERROR: The Ollama server isn't reachable, or the '{MODEL_NAME}' model isn't installed.\n\n"
            "Please follow these steps:\n"
            "1. Install Ollama: https://ollama.com/download\n"
            "2. Run in terminal: ollama serve\n"
            f"3. Download the model: ollama pull {MODEL_NAME}\n\n"
            "Then refresh the app."
        )

    if not image_paths:
        return "⚠️ Could not process this file - no readable pages or image data found."

    source_desc = f"a {len(image_paths)}-page medical report PDF" if is_pdf else "a medical report/prescription image"
    user_prompt = f"This is {source_desc}. Read every page/section carefully. "
    if user_question:
        user_prompt += f"The user's specific question: {user_question}"
    else:
        user_prompt += "Please give a short, clear analysis of this report in plain English, covering all pages."

    try:
        response = ollama_client.chat(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt, "images": image_paths},
            ],
            options={
                "temperature": 0.3,
                "num_predict": 1800 if is_pdf else 1200,
            },
        )
        return response["message"]["content"].strip()
    except Exception as e:
        return f"⚠️ Ollama Error: {str(e)}\n\nMake sure 'ollama serve' is running and the model supports vision."


def analyze_with_ai(report_text: str, user_question: str = "") -> str:
    """Call Ollama (local free AI) to get an analysis of the report."""

    if not is_ollama_available():
        return (
            f"⚠️ ERROR: The Ollama server isn't reachable, or the '{MODEL_NAME}' model isn't installed.\n\n"
            "Please follow these steps:\n"
            "1. Install Ollama: https://ollama.com/download\n"
            "2. Run in terminal: ollama serve\n"
            f"3. Download the model: ollama pull {MODEL_NAME}\n\n"
            "Then refresh the app."
        )

    if not report_text or len(report_text.strip()) < 5:
        return "⚠️ No readable text was found in the report. The image may not be clear, or the file is empty."

    user_prompt = f"""Here is the text of a medical report (extracted via OCR, so some words may contain errors):

---START OF REPORT---
{report_text}
---END OF REPORT---
"""

    if user_question:
        user_prompt += f"\n\nUser's specific question: {user_question}\n"
    else:
        user_prompt += "\n\nPlease give a short, clear analysis of this report in plain English."

    try:
        response = ollama_client.chat(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            options={
                "temperature": 0.3,   # Lower temperature for medical info = more factual/consistent
                "num_predict": 1200,  # max output tokens
            },
        )
        result_text = response["message"]["content"]
        return result_text.strip()
    except Exception as e:
        return f"⚠️ Ollama Error: {str(e)}\n\nMake sure 'ollama serve' is running."


# ---------------------------------------------------------
# ROUTES
# ---------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    """
    Main analysis endpoint.
    Accepts either:
      - an uploaded file (multipart/form-data, field name 'file') - PNG, JPG, JPEG, or PDF
      - or pasted text (form field 'report_text')
    Optional: 'question' field for a specific question about the report.

    Routing logic:
      - If the model is vision-capable (e.g. gemma4):
          - IMAGE uploads are sent directly to the model as an image.
          - PDF uploads are converted page-by-page into images and ALL
            pages are sent to the model together (so multi-page lab
            reports are read in full, not just page 1).
      - If the model is NOT vision-capable, or pasted text is provided:
          - Text is extracted via direct PDF text extraction / OCR and
            sent to the model as plain text.
      - Works for ANY type of lab report (CBC, LFT, RFT, CSF, biopsy,
        culture, ultrasound, X-ray, etc.) - not limited to any one test.
    """
    extracted_text = ""
    saved_filename = None
    vision_image_paths = []   # populated when we'll use the vision path
    is_pdf_vision = False

    # 1) File upload handling
    if "file" in request.files and request.files["file"].filename != "":
        file = request.files["file"]
        if not allowed_file(file.filename):
            return jsonify({
                "success": False,
                "error": "Only PNG, JPG, JPEG, or PDF files are allowed."
            }), 400

        filename = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
        file.save(filepath)
        saved_filename = unique_name

        ext = filename.rsplit(".", 1)[1].lower()

        if ext in {"png", "jpg", "jpeg"}:
            # Always grab an OCR preview (shown in the UI), regardless of route used
            extracted_text = extract_text_from_image(filepath)
            if model_supports_vision():
                vision_image_paths = [filepath]

        elif ext == "pdf":
            # Always extract text first (used as fallback / preview)
            extracted_text = extract_text_from_pdf(filepath)
            if model_supports_vision():
                page_images = convert_pdf_to_images(filepath, dpi=200)
                if page_images:
                    vision_image_paths = page_images
                    is_pdf_vision = True

    # 2) Pasted text handling
    pasted_text = request.form.get("report_text", "").strip()
    if pasted_text:
        extracted_text = (extracted_text + "\n" + pasted_text).strip() if extracted_text else pasted_text
        vision_image_paths = []  # user gave text directly, prefer the text path

    if not extracted_text and not vision_image_paths:
        return jsonify({
            "success": False,
            "error": "No file was uploaded and no text was pasted. Please provide a report first."
        }), 400

    user_question = request.form.get("question", "").strip()

    if vision_image_paths:
        analysis_result = analyze_images_with_ai(vision_image_paths, user_question, is_pdf=is_pdf_vision)
        preview_text = extracted_text or "(Sent directly to the vision model - text extraction was empty or skipped)"
    else:
        analysis_result = analyze_with_ai(extracted_text, user_question)
        preview_text = extracted_text

    timestamp_iso = datetime.now().isoformat()
    timestamp_display = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    history_entry = {
        "id": uuid.uuid4().hex,
        "title": summarize_for_history(analysis_result),
        "source_name": saved_filename or "Pasted text",
        "question": user_question,
        "analysis": analysis_result,
        "extracted_text": preview_text,
        "timestamp": timestamp_iso,
        "timestamp_display": timestamp_display,
    }
    save_history(history_entry)

    return jsonify({
        "success": True,
        "extracted_text": preview_text,
        "analysis": analysis_result,
        "timestamp": timestamp_display,
        "filename": saved_filename,
        "history_id": history_entry["id"],
    })


@app.route("/history", methods=["GET"])
def get_history():
    """Return saved analysis history for the dashboard sidebar."""
    return jsonify({"success": True, "history": load_history()})


@app.route("/history/<entry_id>", methods=["DELETE"])
def delete_history_entry(entry_id):
    """Remove one history entry by id."""
    history = load_history()
    new_history = [h for h in history if h.get("id") != entry_id]
    try:
        import json
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(new_history, f, ensure_ascii=False, indent=2)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/history", methods=["DELETE"])
def clear_history():
    """Clear all history entries."""
    try:
        import json
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/health")
def health():
    """Simple health-check endpoint."""
    return jsonify({
        "status": "ok",
        "ollama_available": is_ollama_available(),
        "model": MODEL_NAME,
        "ollama_host": OLLAMA_HOST,
        "vision_supported": model_supports_vision(),
    })


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------
if __name__ == "__main__":
    print("=" * 60)
    print("  DOCTOR TIME SAVER - AI Agent (Ollama / FREE)")
    print("  Server starting at http://127.0.0.1:5000")
    print("=" * 60)
    if is_ollama_available():
        print(f"✅ Ollama connected. Using model: {MODEL_NAME}")
        if model_supports_vision():
            print("✅ Vision supported - images will be sent directly to the model (more accurate)")
    else:
        print(f"⚠️  WARNING: Ollama server or '{MODEL_NAME}' model not found!")
        print("   1. Install Ollama: https://ollama.com/download")
        print("   2. Run: ollama serve")
        print(f"   3. Run: ollama pull {MODEL_NAME}")
    app.run(debug=True, host="0.0.0.0", port=5000)
