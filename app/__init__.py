import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv

load_dotenv()
db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

def create_app():
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(os.path.join(app.root_path, "..", "data", "uploads"), exist_ok=True)

    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    if database_url.startswith("mysql://"):
        database_url = database_url.replace("mysql://", "mysql+pymysql://", 1)
    if not database_url:
        database_url = "sqlite:///" + os.path.join(app.instance_path, "psg_smart_campus.db")

    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-this-secret"),
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,
        UPLOAD_FOLDER=os.path.abspath(os.path.join(app.root_path, "..", "data", "uploads")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
        WTF_CSRF_TIME_LIMIT=None,
    )

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "admin.login"
    login_manager.login_message_category = "info"
    csrf.init_app(app)

    from . import models
    from .routes import main_bp
    from .admin import admin_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")

    with app.app_context():
        db.create_all()
        _create_admin_from_env()
        _seed_if_empty()

    return app

def _create_admin_from_env():
    from .models import Admin
    from werkzeug.security import generate_password_hash
    username = os.getenv("ADMIN_USERNAME", "").strip()
    password = os.getenv("ADMIN_PASSWORD", "")
    if username and password and not Admin.query.filter_by(username=username).first():
        db.session.add(Admin(username=username, password_hash=generate_password_hash(password)))
        db.session.commit()

def _seed_if_empty():
    from .models import KnowledgeChunk
    if KnowledgeChunk.query.first():
        return
    from pathlib import Path
    from pypdf import PdfReader
    data_dir = Path(__file__).resolve().parent.parent / "data"
    source_file = data_dir / "official_sources.json"
    if source_file.exists():
        try:
            import json
            for entry in json.loads(source_file.read_text(encoding="utf-8")):
                db.session.add(KnowledgeChunk(title=entry["title"], content=entry["content"], source=entry["source"], source_url=entry["url"]))
            db.session.commit()
        except Exception:
            db.session.rollback()
    pdf = data_dir / "PSG_CAS_Knowledge_Base.pdf"
    if not pdf.exists():
        return
    try:
        reader = PdfReader(str(pdf))
        for page_no, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if len(text) > 80:
                db.session.add(KnowledgeChunk(
                    title=f"PSG College Knowledge Base — page {page_no}",
                    content=text,
                    source="PSG_CAS_Knowledge_Base.pdf",
                    source_url="https://www.psgcas.ac.in/",
                    page=page_no
                ))
        db.session.commit()
    except Exception:
        db.session.rollback()
