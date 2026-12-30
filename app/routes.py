
import uuid
import json
import io

from flask import (
    Blueprint, render_template, request, jsonify,
    session, send_file
)

from . import db
from .models import ChatSession, ChatMessage
from .services import (
    detect_language,
    retrieve_context,
    gemini_answer,
    LANGUAGES
)

main_bp = Blueprint("main", __name__)

SUPPORTED_LANGUAGES = {
    "en", "ta", "thanglish", "hi", "te", "ml"
}


# =========================================================
# LANGUAGE SELECTION
# =========================================================

def get_response_language(requested_language, question):
    """
    Auto:
      - Tamil script input -> Tamil script response
      - Hindi script input -> Hindi response
      - Telugu script input -> Telugu response
      - Malayalam script input -> Malayalam response
      - Other input -> English response

    Tanglish:
      - Only when explicitly selected by the user.
    """

    requested_language = str(
        requested_language or "auto"
    ).strip().lower()

    if requested_language == "auto":
        detected = detect_language(question)

        # Do not automatically select Tanglish.
        # Tanglish is an optional manual selection.
        if detected == "thanglish":
            return "en"

        return detected

    if requested_language in SUPPORTED_LANGUAGES:
        return requested_language

    return detect_language(question)


# =========================================================
# HOME — CLEAR RECENT CHATS ON EVERY PAGE LOAD
# =========================================================

@main_bp.get("/")
def index():

    session.pop("chat_key", None)
    session["chat_keys"] = []
    session.modified = True

    return render_template(
        "index.html",
        languages=LANGUAGES
    )


# =========================================================
# CHAT SESSION MANAGEMENT
# =========================================================

def get_chat():

    key = session.get("chat_key")

    chat_obj = (
        ChatSession.query.filter_by(
            session_key=key
        ).first()
        if key else None
    )

    if not chat_obj:

        key = uuid.uuid4().hex

        chat_obj = ChatSession(
            session_key=key
        )

        db.session.add(chat_obj)
        db.session.commit()

        session["chat_key"] = key

    chat_keys = session.get("chat_keys", [])

    if key not in chat_keys:
        chat_keys.append(key)

    session["chat_keys"] = chat_keys[-50:]
    session.modified = True

    return chat_obj


# =========================================================
# RECENT CONVERSATIONS
# =========================================================

@main_bp.get("/api/conversations")
def conversations():

    chat_keys = session.get("chat_keys", [])

    current_key = session.get("chat_key")

    if current_key and current_key not in chat_keys:
        chat_keys.append(current_key)

    if not chat_keys:
        return jsonify({
            "conversations": []
        })

    chats = (
        ChatSession.query
        .filter(
            ChatSession.session_key.in_(chat_keys)
        )
        .all()
    )

    chats.sort(
        key=lambda item: item.id,
        reverse=True
    )

    result = []

    for chat_obj in chats:

        if not chat_obj.messages:
            continue

        first_question = next(
            (
                message.content
                for message in chat_obj.messages
                if message.role == "user"
            ),
            "New conversation"
        )

        result.append({
            "id": chat_obj.session_key,
            "title": (
                chat_obj.title
                or first_question[:70]
            ),
            "active": (
                chat_obj.session_key == current_key
            )
        })

    return jsonify({
        "conversations": result
    })


# =========================================================
# OPEN AN EXISTING CONVERSATION
# =========================================================

@main_bp.post("/api/open-chat")
def open_chat():

    payload = request.get_json(silent=True) or {}

    chat_key = (
        payload.get("chat_id") or ""
    ).strip()

    if not chat_key:
        return jsonify({
            "error": "Conversation ID is missing."
        }), 400

    chat_keys = session.get("chat_keys", [])

    if chat_key not in chat_keys:
        return jsonify({
            "error": "Conversation not found."
        }), 404

    chat_obj = ChatSession.query.filter_by(
        session_key=chat_key
    ).first()

    if not chat_obj:
        return jsonify({
            "error": "Conversation not found."
        }), 404

    session["chat_key"] = chat_key
    session.modified = True

    messages = []

    for message in chat_obj.messages:

        messages.append({
            "role": message.role,
            "content": message.content,
            "language": message.language,
            "sources": json.loads(
                message.sources_json or "[]"
            )
        })

    return jsonify({
        "ok": True,
        "chat_id": chat_obj.session_key,
        "title": chat_obj.title,
        "messages": messages
    })


# =========================================================
# SEND MESSAGE
# =========================================================

@main_bp.post("/api/chat")
def chat():

    payload = request.get_json(silent=True) or {}

    question = (
        payload.get("message") or ""
    ).strip()

    if not question or len(question) > 5000:
        return jsonify({
            "error": (
                "Please enter a question "
                "(maximum 5,000 characters)."
            )
        }), 400

    requested_language = payload.get(
        "language", "auto"
    )

    language = get_response_language(
        requested_language,
        question
    )

    chat_obj = get_chat()

    history = [
        {
            "role": message.role,
            "content": message.content
        }
        for message in chat_obj.messages[-6:]
    ]

    db.session.add(
        ChatMessage(
            chat_id=chat_obj.id,
            role="user",
            content=question,
            language=language
        )
    )

    context = retrieve_context(question)

    answer, model_used = gemini_answer(
        question,
        language,
        context,
        history
    )

    sources = []

    for item in context:

        source = {
            "title": item.title,
            "source": item.source,
            "page": item.page,
            "url": (
                item.source_url
                or "https://www.psgcas.ac.in/"
            )
        }

        if source not in sources:
            sources.append(source)

    db.session.add(
        ChatMessage(
            chat_id=chat_obj.id,
            role="assistant",
            content=answer,
            language=language,
            sources_json=json.dumps(sources)
        )
    )

    if chat_obj.title == "New conversation":
        chat_obj.title = question[:70]

    db.session.commit()

    return jsonify({
        "answer": answer,
        "language": language,
        "language_name": LANGUAGES.get(
            language,
            "English"
        ),
        "sources": sources,
        "chat_id": chat_obj.session_key,
        "model": model_used
    })


# =========================================================
# CURRENT CHAT HISTORY
# =========================================================

@main_bp.get("/api/history")
def history():

    chat_obj = get_chat()

    messages = []

    for message in chat_obj.messages:

        messages.append({
            "role": message.role,
            "content": message.content,
            "language": message.language,
            "sources": json.loads(
                message.sources_json or "[]"
            )
        })

    return jsonify({
        "messages": messages
    })


# =========================================================
# NEW CONVERSATION
# =========================================================

@main_bp.post("/api/new-chat")
def new_chat():

    session.pop("chat_key", None)

    chat_obj = get_chat()

    return jsonify({
        "ok": True,
        "chat_id": chat_obj.session_key
    })


# =========================================================
# REGENERATE ANSWER
# =========================================================

@main_bp.post("/api/regenerate")
def regenerate():

    chat_obj = get_chat()

    previous = [
        message
        for message in chat_obj.messages
        if message.role == "user"
    ]

    if not previous:
        return jsonify({
            "error": "No question to regenerate."
        }), 400

    last_message = previous[-1]

    question = last_message.content

    payload = request.get_json(silent=True) or {}

    requested_language = payload.get(
        "language",
        last_message.language or "auto"
    )

    language = get_response_language(
        requested_language,
        question
    )

    context = retrieve_context(question)

    answer, model_used = gemini_answer(
        question,
        language,
        context
    )

    sources = []

    for item in context:

        source = {
            "title": item.title,
            "source": item.source,
            "page": item.page,
            "url": (
                item.source_url
                or "https://www.psgcas.ac.in/"
            )
        }

        if source not in sources:
            sources.append(source)

    db.session.add(
        ChatMessage(
            chat_id=chat_obj.id,
            role="assistant",
            content=answer,
            language=language,
            sources_json=json.dumps(sources)
        )
    )

    db.session.commit()

    return jsonify({
        "answer": answer,
        "language": language,
        "language_name": LANGUAGES.get(
            language,
            "English"
        ),
        "sources": sources,
        "model": model_used
    })


# =========================================================
# TEXT TO SPEECH
# =========================================================

@main_bp.post("/api/tts")
def text_to_speech():

    payload = request.get_json(silent=True) or {}

    text = (
        payload.get("text") or ""
    ).strip()

    language = (
        payload.get("language") or "en"
    ).strip().lower()

    if not text or len(text) > 4000:
        return jsonify({
            "error": (
                "Text must contain 1–4,000 characters."
            )
        }), 400

    lang_map = {
        "en": "en",
        "ta": "ta",
        "thanglish": "ta",
        "hi": "hi",
        "te": "te",
        "ml": "ml"
    }

    try:

        from gtts import gTTS

        audio = io.BytesIO()

        gTTS(
            text=text,
            lang=lang_map.get(language, "en"),
            slow=False
        ).write_to_fp(audio)

        audio.seek(0)

        return send_file(
            audio,
            mimetype="audio/mpeg",
            as_attachment=False,
            download_name="psg-answer.mp3"
        )

    except Exception:

        return jsonify({
            "error": (
                "Online voice generation is unavailable. "
                "Use the browser voice fallback."
            )
        }), 503


# =========================================================
# EXPORT CHAT AS PDF
# =========================================================

@main_bp.get("/api/export")
def export_chat():

    chat_obj = get_chat()

    try:

        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer
        )
        from reportlab.lib.styles import (
            getSampleStyleSheet
        )
        from reportlab.lib.units import mm

        buffer = io.BytesIO()

        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=18 * mm,
            leftMargin=18 * mm
        )

        styles = getSampleStyleSheet()

        story = [
            Paragraph(
                "PSG SMART CAMPUS ASSISTANT",
                styles["Title"]
            ),
            Spacer(1, 10)
        ]

        for message in chat_obj.messages:

            role = (
                "You"
                if message.role == "user"
                else "Assistant"
            )

            safe = (
                message.content
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\n", "<br/>")
            )

            story.extend([
                Paragraph(
                    f"<b>{role}</b>",
                    styles["Heading3"]
                ),
                Paragraph(
                    safe,
                    styles["BodyText"]
                ),
                Spacer(1, 8)
            ])

        doc.build(story)

        buffer.seek(0)

        return send_file(
            buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="psg-chat-history.pdf"
        )

    except Exception:

        return jsonify({
            "error": (
                "PDF export dependency is unavailable. "
                "Install reportlab."
            )
        }), 503
