import os, secrets
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename
from . import db
from .models import Admin, KnowledgeChunk
from .services import ingest_pdf

admin_bp = Blueprint("admin", __name__)
ALLOWED = {".pdf", ".txt"}

@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = Admin.query.filter_by(username=username).first()
        if admin and check_password_hash(admin.password_hash, password):
            login_user(admin)
            return redirect(url_for("admin.dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("admin_login.html")

@admin_bp.get("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("admin.login"))

@admin_bp.get("/")
@login_required
def dashboard():
    chunks = KnowledgeChunk.query.order_by(KnowledgeChunk.updated_at.desc()).limit(100).all()
    return render_template("admin.html", chunks=chunks, total=KnowledgeChunk.query.count())

@admin_bp.post("/add")
@login_required
def add():
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    source_url = request.form.get("source_url", "").strip()
    if not title or not content:
        flash("Title and content are required.", "error")
    else:
        db.session.add(KnowledgeChunk(title=title, content=content, source="Admin update", source_url=source_url))
        db.session.commit()
        flash("Knowledge entry added.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.post("/upload")
@login_required
def upload():
    file = request.files.get("document")
    if not file or not file.filename:
        flash("Choose a PDF or TXT file.", "error")
        return redirect(url_for("admin.dashboard"))
    name = secure_filename(file.filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        flash("Only PDF and TXT files are supported.", "error")
        return redirect(url_for("admin.dashboard"))
    path = Path(current_app.config["UPLOAD_FOLDER"]) / f"{secrets.token_hex(5)}_{name}"
    file.save(path)
    try:
        if ext == ".pdf":
            count = ingest_pdf(path)
        else:
            text = path.read_text(encoding="utf-8", errors="ignore")
            db.session.add(KnowledgeChunk(title=name, content=text, source=name, source_url=""))
            db.session.commit()
            count = 1
        flash(f"Uploaded successfully. Added {count} knowledge section(s).", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Could not process the file: {exc}", "error")
    return redirect(url_for("admin.dashboard"))

@admin_bp.post("/delete/<int:chunk_id>")
@login_required
def delete_chunk(chunk_id):
    item = db.session.get(KnowledgeChunk, chunk_id)
    if item:
        db.session.delete(item)
        db.session.commit()
        flash("Knowledge entry deleted.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.post("/edit/<int:chunk_id>")
@login_required
def edit_chunk(chunk_id):
    item = db.session.get(KnowledgeChunk, chunk_id)
    if not item:
        return redirect(url_for("admin.dashboard"))
    item.title = request.form.get("title", item.title).strip()
    item.content = request.form.get("content", item.content).strip()
    item.source_url = request.form.get("source_url", item.source_url).strip()
    db.session.commit()
    flash("Knowledge entry updated.", "success")
    return redirect(url_for("admin.dashboard"))
