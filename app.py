"""
app.py — FormScan Flask Application
------------------------------------
Senior Dev notes on every decision made here:

1. SECRET_KEY from env — never hardcode.
2. File upload uses werkzeug's secure_filename + UUID prefix to prevent
   path traversal and filename collisions.
3. Max content length enforced at Flask level — stops large file DoS.
4. ALLOWED_EXTENSIONS whitelist — MIME type alone is not enough because
   it can be spoofed; we check extension AND content.
5. All routes return proper HTTP status codes, not just "string" error
   messages — makes the API debuggable and frontend-friendly.
6. The /api/process endpoint returns JSON so the frontend can drive a
   smooth async flow without full page reloads.
7. Logging is structured so log aggregators (CloudWatch, Datadog) can
   parse it without custom regex.
8. The uploads folder is outside the static folder — uploaded files
   should NEVER be directly served by Flask in production.
"""

import os
import uuid
import logging
import time
from pathlib import Path

from flask import Flask, render_template, request, jsonify, abort
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

from ai.ocr_engine import extract_text, OCRError, UnsupportedFileTypeError
from ai.error_detector import detect_errors

# ─────────────────────────────────────────────
# BOOTSTRAP
# ─────────────────────────────────────────────

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("formscan")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-key-change-in-prod")
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_MB", 16)) * 1024 * 1024

UPLOAD_FOLDER = Path(os.getenv("UPLOAD_FOLDER", "uploads"))
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}
SUPPORTED_FORM_TYPES = {"aadhaar", "pan", "passport"}

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def _allowed_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def _safe_save(file) -> Path:
    """
    Save uploaded file with a UUID-prefixed secure filename.
    Returns the saved path.
    """
    original_name = secure_filename(file.filename)
    if not original_name:
        raise ValueError("Invalid filename.")
    ext = Path(original_name).suffix.lower()
    unique_name = f"{uuid.uuid4().hex}{ext}"
    save_path = UPLOAD_FOLDER / unique_name
    file.save(save_path)
    logger.info("File saved: %s (original: %s)", unique_name, original_name)
    return save_path


def _cleanup(path: Path):
    """Delete upload after processing — we don't store user files."""
    try:
        if path and path.exists():
            path.unlink()
            logger.debug("Cleaned up: %s", path.name)
    except OSError as e:
        logger.warning("Could not delete upload %s: %s", path, e)


def _normalise_form_type(raw: str) -> str:
    return raw.strip().lower().replace(" ", "")


# ─────────────────────────────────────────────
# ERROR HANDLERS
# ─────────────────────────────────────────────

@app.errorhandler(413)
def request_entity_too_large(e):
    max_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": f"File exceeds maximum size of {max_mb} MB."}), 413
    return render_template("error.html", code=413, message=f"File too large. Maximum size is {max_mb} MB."), 413


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Endpoint not found."}), 404
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(500)
def internal_error(e):
    logger.exception("Unhandled 500 error")
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Internal server error."}), 500
    return render_template("error.html", code=500, message="Something went wrong on our end."), 500


# ─────────────────────────────────────────────
# ROUTES — PAGE VIEWS
# ─────────────────────────────────────────────

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/upload/<form_type>")
def upload(form_type: str):
    normalised = _normalise_form_type(form_type)
    if normalised not in SUPPORTED_FORM_TYPES:
        abort(404)
    return render_template("index.html")


@app.route("/result")
def result():
    return render_template("index.html")


# ─────────────────────────────────────────────
# ROUTES — API (JSON, used by frontend SPA)
# ─────────────────────────────────────────────

@app.route("/api/process", methods=["POST"])
def api_process():
    """
    POST /api/process
    -----------------
    Accepts multipart/form-data with:
        form_type: str
        image: file

    Returns JSON:
        {
            "ok": true,
            "form_type": str,
            "text": str,
            "errors": [{"field": str, "message": str, "level": str}],
            "error_count": int,
            "duration_ms": int
        }
    """
    t_start = time.monotonic()

    # ── Input validation ──────────────────────
    form_type_raw = request.form.get("form_type", "").strip()
    if not form_type_raw:
        return jsonify({"ok": False, "error": "form_type is required."}), 400

    normalised_type = _normalise_form_type(form_type_raw)
    if normalised_type not in SUPPORTED_FORM_TYPES:
        return jsonify({"ok": False, "error": f"Unknown form type: '{form_type_raw}'."}), 400

    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify({"ok": False, "error": "No image file provided."}), 400

    if not _allowed_file(file.filename):
        exts = ", ".join(sorted(ALLOWED_EXTENSIONS))
        return jsonify({"ok": False, "error": f"File type not supported. Allowed: {exts}"}), 415

    # ── Save, OCR, validate ───────────────────
    saved_path = None
    try:
        saved_path = _safe_save(file)
        text = extract_text(str(saved_path))
        errors = detect_errors(text, form_type_raw)

        duration_ms = round((time.monotonic() - t_start) * 1000)
        logger.info(
            "Process complete | form=%s errors=%d duration=%dms",
            form_type_raw, len(errors), duration_ms
        )

        return jsonify({
            "ok": True,
            "form_type": form_type_raw,
            "text": text,
            "errors": errors,
            "error_count": len(errors),
            "duration_ms": duration_ms,
        })

    except UnsupportedFileTypeError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 415

    except OCRError as exc:
        logger.error("OCR failed: %s", exc)
        return jsonify({"ok": False, "error": f"OCR processing failed: {exc}"}), 422

    except Exception as exc:
        logger.exception("Unexpected error in /api/process")
        return jsonify({"ok": False, "error": "Unexpected server error. Please try again."}), 500

    finally:
        if saved_path:
            _cleanup(saved_path)


# Legacy synchronous route — kept for backward compatibility with
# any server-rendered flow or older integrations.
@app.route("/process", methods=["POST"])
def process():
    form_type = request.form.get("form_type", "").strip()
    file = request.files.get("image")

    if not file or not file.filename:
        return render_template("error.html", code=400, message="No file uploaded."), 400

    if not _allowed_file(file.filename):
        return render_template("error.html", code=415, message="Unsupported file type."), 415

    saved_path = None
    try:
        saved_path = _safe_save(file)
        text = extract_text(str(saved_path))
        errors = detect_errors(text, form_type)
        return render_template("result.html", text=text, errors=errors, form=form_type)

    except (OCRError, UnsupportedFileTypeError) as exc:
        return render_template("error.html", code=422, message=str(exc)), 422

    except Exception:
        logger.exception("Unexpected error in /process")
        return render_template("error.html", code=500, message="Processing failed. Please try again."), 500

    finally:
        if saved_path:
            _cleanup(saved_path)


# ─────────────────────────────────────────────
# HEALTH CHECK (for deployment / load balancer)
# ─────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "formscan"}), 200


# ─────────────────────────────────────────────
# ENTRYPOINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "development") == "development"
    logger.info("FormScan starting on port %d (debug=%s)", port, debug)
    app.run(host="0.0.0.0", port=port, debug=debug)
