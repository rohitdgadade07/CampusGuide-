"""
app.py — CampusGuide Flask Application
========================================
Main entry point.  Registers all routes:
  /                 — Landing page
  /chat             — Chat page
  /api/chat         — Chat API (POST)
  /api/suggestions  — Quick question suggestions (GET)
  /admin/login      — Admin login
  /admin/logout     — Admin logout
  /admin/dashboard  — Admin dashboard
  /admin/upload     — Upload PDF (POST)
  /admin/delete     — Delete document (POST)
  /admin/rebuild    — Rebuild knowledge base (POST)
  /admin/stats      — Statistics JSON (GET)
  /admin/test-ai    — Test Watsonx connection (GET)
"""

import os
import json
import logging
import datetime
from pathlib import Path
from datetime import timedelta

from flask import (
    Flask, render_template, request, jsonify,
    session, redirect, url_for, flash,
)
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

# Load .env before importing config
load_dotenv()

from config import (
    FLASK_CONFIG, ASSISTANT_CONFIG, QUICK_QUESTIONS,
    DOCUMENT_CATEGORIES, SUPPORTED_LANGUAGES, RESPONSE_CONFIG, CHROMA_CONFIG,
    GROQ_CONFIG,
)
from utils.pdf_processor import PDFProcessor
from utils.vector_store import VectorStore
from utils.ai_client import AIClient
from utils.auth import (
    check_admin_credentials, login_admin, logout_admin,
    is_admin_logged_in, admin_required,
)

# ============================================================
# Logging
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/campusguide.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# ============================================================
# Flask App
# ============================================================
app = Flask(__name__)
app.secret_key = FLASK_CONFIG["secret_key"]
app.config["UPLOAD_FOLDER"] = FLASK_CONFIG["upload_folder"]
app.config["MAX_CONTENT_LENGTH"] = FLASK_CONFIG["max_content_mb"] * 1024 * 1024
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=FLASK_CONFIG["session_lifetime_hours"])

# Ensure upload and log directories exist
Path(FLASK_CONFIG["upload_folder"]).mkdir(parents=True, exist_ok=True)
Path("logs").mkdir(exist_ok=True)

# ============================================================
# Shared service instances — pre-warmed at startup
# ============================================================
_pdf_processor = PDFProcessor(
    chunk_size=CHROMA_CONFIG["chunk_size"],
    chunk_overlap=CHROMA_CONFIG["chunk_overlap"],
)
_vector_store = VectorStore()
_ai = AIClient()


def _warm_up():
    """
    Pre-load the embedding model and open the ChromaDB collection
    at server startup so the first user request is not slow.
    """
    logger.info("Warming up embedding model and ChromaDB…")
    try:
        _vector_store._get_embedder()   # loads sentence-transformers model into RAM
        _vector_store._get_collection() # opens / creates the ChromaDB collection
        logger.info("Warm-up complete — ready to serve requests.")
    except Exception as exc:
        logger.warning(f"Warm-up failed (non-fatal): {exc}")

_warm_up()


def _allowed_file(filename: str) -> bool:
    """Check that the uploaded file has an allowed extension."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in FLASK_CONFIG["allowed_extensions"]
    )


# ============================================================
# Context processor — inject config into every template
# ============================================================
@app.context_processor
def inject_globals():
    return {
        "assistant": ASSISTANT_CONFIG,
        "quick_questions": QUICK_QUESTIONS,
        "languages": SUPPORTED_LANGUAGES,
        "current_year": datetime.datetime.now().year,
        "is_admin": is_admin_logged_in(),
    }


# ============================================================
# Public routes
# ============================================================

@app.route("/")
def index():
    """Landing page."""
    return render_template("index.html")


@app.route("/chat")
def chat():
    """Chat page — initialise a fresh chat session if needed."""
    if "chat_history" not in session:
        session["chat_history"] = []
    return render_template("chat.html")


# ============================================================
# Chat API
# ============================================================

@app.route("/api/chat", methods=["POST"])
def api_chat():
    """
    POST /api/chat
    Body (JSON): { "question": str, "language": str }
    Returns: { "answer": str, "sources": [...] }
    """
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    language = data.get("language", RESPONSE_CONFIG["default_language"]).lower()

    if not question:
        return jsonify({"error": "Question cannot be empty."}), 400

    if language not in SUPPORTED_LANGUAGES:
        language = "english"

    logger.info(f"Chat question [{language}]: {question[:80]}")

    # RAG: retrieve relevant chunks
    top_k = RESPONSE_CONFIG["top_k_chunks"]
    chunks = _vector_store.search(question, top_k=top_k)

    # Generate response from Gemini
    answer = _ai.generate_response(
        question=question,
        context_chunks=chunks,
        language=language,
    )

    # Build source references (de-duplicated)
    sources_seen = set()
    sources = []
    for chunk in chunks:
        src = chunk["metadata"].get("source", "")
        if src and src not in sources_seen:
            sources_seen.add(src)
            sources.append({
                "filename": src,
                "category": chunk["metadata"].get("category", ""),
            })

    # Persist to session history
    if "chat_history" not in session:
        session["chat_history"] = []
    session["chat_history"].append({
        "question": question,
        "answer": answer,
        "language": language,
        "timestamp": datetime.datetime.now().isoformat(),
    })
    session.modified = True

    return jsonify({"answer": answer, "sources": sources})


@app.route("/api/suggestions", methods=["GET"])
def api_suggestions():
    """Return quick question suggestions."""
    return jsonify({"suggestions": QUICK_QUESTIONS})


@app.route("/api/history", methods=["GET"])
def api_history():
    """Return the current session's chat history."""
    history = session.get("chat_history", [])
    return jsonify({"history": history})


@app.route("/api/clear-history", methods=["POST"])
def api_clear_history():
    """Clear the current session's chat history."""
    session["chat_history"] = []
    session.modified = True
    return jsonify({"status": "cleared"})


# ============================================================
# Admin — Authentication
# ============================================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """Admin login page."""
    if is_admin_logged_in():
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if check_admin_credentials(username, password):
            login_admin(username)
            flash("Welcome back, Admin!", "success")
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/admin/logout")
def admin_logout():
    """Log out the admin."""
    logout_admin()
    flash("You have been logged out.", "info")
    return redirect(url_for("admin_login"))


# ============================================================
# Admin — Dashboard & Document Management
# ============================================================

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    """Main admin dashboard."""
    docs = _vector_store.list_documents()
    stats = _vector_store.get_stats()
    return render_template(
        "admin.html",
        documents=docs,
        stats=stats,
        categories=DOCUMENT_CATEGORIES,
    )


@app.route("/admin/upload", methods=["POST"])
@admin_required
def admin_upload():
    """
    Upload a PDF document, process it, and add it to ChromaDB.
    Form fields: file (file), category (str), description (str, optional)
    """
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file provided."}), 400

    file = request.files["file"]
    category = request.form.get("category", "Other")
    description = request.form.get("description", "")

    if file.filename == "":
        return jsonify({"success": False, "error": "No file selected."}), 400

    if not _allowed_file(file.filename):
        return jsonify({"success": False, "error": "Only PDF files are allowed."}), 400

    filename = secure_filename(file.filename)
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(save_path)
    logger.info(f"Saved upload: {save_path}")

    # Get basic PDF info
    pdf_info = _pdf_processor.get_pdf_info(save_path)

    # Process into chunks
    metadata = {
        "category": category,
        "description": description,
        "pages": pdf_info["pages"],
        "file_size_kb": pdf_info["file_size_kb"],
        "uploaded_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    chunks = _pdf_processor.process_pdf(save_path, metadata=metadata)

    if not chunks:
        os.remove(save_path)
        return jsonify({
            "success": False,
            "error": "Could not extract text from the PDF. Please check the file.",
        }), 422

    # Store in ChromaDB
    count = _vector_store.add_documents(chunks)

    return jsonify({
        "success": True,
        "message": f"'{filename}' processed successfully. {count} chunks added.",
        "filename": filename,
        "chunks": count,
        "pages": pdf_info["pages"],
    })


@app.route("/admin/delete", methods=["POST"])
@admin_required
def admin_delete():
    """
    Delete a document from ChromaDB and the uploads folder.
    Body (JSON): { "filename": str }
    """
    data = request.get_json(silent=True) or {}
    filename = data.get("filename", "").strip()

    if not filename:
        return jsonify({"success": False, "error": "Filename not provided."}), 400

    # Delete from ChromaDB
    deleted = _vector_store.delete_document(filename)

    # Delete physical file if it exists
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], secure_filename(filename))
    if os.path.exists(file_path):
        os.remove(file_path)
        logger.info(f"Deleted file: {file_path}")

    return jsonify({
        "success": True,
        "message": f"'{filename}' deleted. {deleted} chunks removed.",
        "chunks_removed": deleted,
    })


@app.route("/admin/rebuild", methods=["POST"])
@admin_required
def admin_rebuild():
    """
    Rebuild the entire knowledge base from files in the uploads folder.
    Drops the ChromaDB collection and re-ingests all PDFs.
    """
    logger.info("Rebuilding knowledge base …")
    _vector_store.reset_collection()

    upload_dir = Path(app.config["UPLOAD_FOLDER"])
    pdf_files = list(upload_dir.glob("*.pdf"))

    if not pdf_files:
        return jsonify({
            "success": True,
            "message": "Knowledge base cleared. No PDFs found to re-index.",
            "files_processed": 0,
        })

    total_chunks = 0
    processed = []
    errors = []

    for pdf_path in pdf_files:
        try:
            pdf_info = _pdf_processor.get_pdf_info(str(pdf_path))
            chunks = _pdf_processor.process_pdf(
                str(pdf_path),
                metadata={
                    "uploaded_at": datetime.datetime.fromtimestamp(
                        pdf_path.stat().st_mtime
                    ).strftime("%Y-%m-%d %H:%M"),
                    "pages": pdf_info["pages"],
                },
            )
            if chunks:
                _vector_store.add_documents(chunks)
                total_chunks += len(chunks)
                processed.append(pdf_path.name)
        except Exception as exc:
            logger.error(f"Error rebuilding '{pdf_path.name}': {exc}")
            errors.append(pdf_path.name)

    return jsonify({
        "success": True,
        "message": (
            f"Rebuild complete. {len(processed)} files, {total_chunks} chunks indexed."
            + (f" Errors: {', '.join(errors)}" if errors else "")
        ),
        "files_processed": len(processed),
        "total_chunks": total_chunks,
        "errors": errors,
    })


@app.route("/admin/stats", methods=["GET"])
@admin_required
def admin_stats():
    """Return live statistics as JSON."""
    stats = _vector_store.get_stats()
    docs = _vector_store.list_documents()
    stats["documents"] = docs
    return jsonify(stats)


@app.route("/admin/test-ai", methods=["GET"])
@admin_required
def admin_test_ai():
    """Ping Gemini to verify API key."""
    result = _ai.test_connection()
    return jsonify(result)


# ============================================================
# Error handlers
# ============================================================

@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(413)
def too_large(e):
    return jsonify({
        "success": False,
        "error": f"File too large. Maximum size is {FLASK_CONFIG['max_content_mb']} MB.",
    }), 413


@app.errorhandler(500)
def server_error(e):
    logger.error(f"500 error: {e}")
    return jsonify({"error": "Internal server error. Please try again."}), 500


# ============================================================
# Entry point
# ============================================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "False").lower() == "true"
    logger.info(f"Starting CampusGuide on port {port} (debug={debug})")
    app.run(host="0.0.0.0", port=port, debug=debug)
