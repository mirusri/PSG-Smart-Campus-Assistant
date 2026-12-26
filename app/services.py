
import os
import re
import math
import logging
from pathlib import Path

from pypdf import PdfReader

from .models import KnowledgeChunk
from . import db

logger = logging.getLogger(__name__)


# =========================================================
# LANGUAGE SETTINGS
# =========================================================

LANGUAGES = {
    "en": "English",
    "ta": "Tamil",
    "hi": "Hindi",
    "te": "Telugu",
    "ml": "Malayalam",
    "thanglish": "natural Romanized Tamil"
}


# =========================================================
# LANGUAGE DETECTION
# =========================================================

def detect_language(text):
    text = text or ""

    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"

    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"

    if re.search(r"[\u0D00-\u0D7F]", text):
        return "ml"

    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    lower = text.lower()

    tamil_hints = (
        "enna", "epdi", "eppadi", "iruka", "irukku",
        "college la", "fees evlo", "sollu", "venum",
        "pannunga", "admission eppo", "irukuma",
        "epdi apply", "padippu", "yenna", "evlo",
        "epdi iruku", "theriyuma", "solunga",
        "irukkuma", "kidaikuma", "eppadi seivathu",
        "pathi sollu", "explain pannu", "puriyala"
    )

    if any(word in lower for word in tamil_hints):
        return "thanglish"

    return "en"


# =========================================================
# TEXT PROCESSING
# =========================================================

def normalize_text(text):
    text = (text or "").lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(text):
    return set(
        re.findall(
            r"[a-zA-Z0-9\u0B80-\u0BFF\u0C00-\u0C7F\u0D00-\u0D7F\u0900-\u097F]+",
            normalize_text(text)
        )
    )


# =========================================================
# QUESTION CLASSIFICATION
# =========================================================

def is_full_course_list_query(query):
    q = normalize_text(query)

    asks_for_list = any(
        phrase in q
        for phrase in (
            "list all",
            "all courses",
            "all programmes",
            "all programs",
            "course list",
            "programmes available",
            "programs available",
            "courses available",
            "what courses",
            "which courses",
            "show all",
            "அனைத்து படிப்புகள்",
            "எல்லா படிப்புகள்",
            "அனைத்து பாடப்பிரிவுகள்",
            "என்னென்ன படிப்புகள்"
        )
    )

    mentions_courses = any(
        word in q
        for word in (
            "course", "courses", "programme", "programmes",
            "program", "programs", "ug", "undergraduate",
            "படிப்புகள்", "படிப்பு", "பாடப்பிரிவுகள்"
        )
    )

    return asks_for_list and mentions_courses


def is_self_financing_query(query):
    q = normalize_text(query)

    return any(
        phrase in q
        for phrase in (
            "self-financing",
            "self financing",
            "self finance",
            "self financed",
            "self-financed",
            "self financing ug",
            "சுயநிதி",
            "சுய நிதி"
        )
    )


def detect_intent(query):
    q = normalize_text(query)

    if any(word in q for word in (
        "course", "courses", "programme", "programmes",
        "ug", "undergraduate", "படிப்பு", "படிப்புகள்"
    )):
        return "courses"

    if any(word in q for word in (
        "fee", "fees", "payment", "amount", "cost",
        "கட்டணம்", "கட்டணம் எவ்வளவு"
    )):
        return "fees"

    if any(word in q for word in (
        "admission", "apply", "application", "eligibility",
        "cutoff", "சேர்க்கை", "தகுதி", "விண்ணப்பம்"
    )):
        return "admission"

    if any(word in q for word in (
        "placement", "company", "recruitment", "salary",
        "job", "வேலைவாய்ப்பு", "வேலை"
    )):
        return "placements"

    if any(word in q for word in (
        "library", "books", "reading room", "நூலகம்"
    )):
        return "library"

    if any(word in q for word in (
        "hostel", "accommodation", "room", "விடுதி"
    )):
        return "hostel"

    if any(word in q for word in (
        "contact", "phone", "email", "address",
        "location", "தொடர்பு", "முகவரி"
    )):
        return "contact"

    return "general"


# =========================================================
# SELF-FINANCING UG COURSE RETRIEVAL
# =========================================================

def get_all_self_financing_ug_chunks():

    chunks = KnowledgeChunk.query.order_by(
        KnowledgeChunk.page.asc()
    ).all()

    selected = []

    course_question_pattern = re.compile(
        r"\bQ(?:4[0-9]|5[0-9]|6[0-9]|7[0-9]|8[0-1]|83)\s*:",
        re.IGNORECASE
    )

    for chunk in chunks:

        content = chunk.content or ""

        has_ug_section = (
            "UG Self-Financing" in content
            or "UG Self Financing" in content
        )

        has_course_records = (
            "Self-Financing" in content
            and bool(course_question_pattern.search(content))
        )

        if has_ug_section or has_course_records:
            selected.append(chunk)

    unique = []
    seen = set()

    for chunk in selected:

        key = (
            chunk.source or "",
            chunk.page,
            (chunk.content or "")[:200]
        )

        if key not in seen:
            seen.add(key)
            unique.append(chunk)

    return unique


# =========================================================
# KNOWLEDGE RETRIEVAL
# =========================================================

def retrieve_context(query, limit=12):

    query_words = tokenize(query)

    if not query_words:
        return []

    intent = detect_intent(query)

    # Retrieve all relevant records for complete course-list questions.
    if (
        intent == "courses"
        and is_full_course_list_query(query)
        and is_self_financing_query(query)
    ):

        course_chunks = get_all_self_financing_ug_chunks()

        logger.info(
            "Self-Financing UG retrieval: %s chunks",
            len(course_chunks)
        )

        if course_chunks:
            return course_chunks

    chunks = KnowledgeChunk.query.all()

    scored = []

    # Common college-related keywords.
    intent_keywords = {
        "courses": (
            "course", "programme", "program", "ug",
            "undergraduate", "department"
        ),
        "fees": ("fee", "fees", "payment", "amount"),
        "admission": (
            "admission", "eligibility", "application",
            "selection", "cutoff"
        ),
        "placements": (
            "placement", "company", "recruitment", "career"
        ),
        "library": ("library", "books", "reading"),
        "hostel": ("hostel", "accommodation", "room"),
        "contact": ("contact", "phone", "email", "address")
    }

    for item in chunks:

        title = item.title or ""
        content = item.content or ""

        combined_text = title + " " + content
        document_words = tokenize(combined_text)

        if not document_words:
            continue

        overlap = len(query_words.intersection(document_words))

        score = overlap / math.sqrt(max(len(document_words), 1))

        title_words = tokenize(title)

        if query_words.intersection(title_words):
            score += 0.25

        # Intent-based relevance.
        keywords = intent_keywords.get(intent, ())

        if any(word in combined_text.lower() for word in keywords):
            score += 0.10

        # Course-specific relevance.
        if intent == "courses":
            if "programme" in title.lower():
                score += 0.15

        if intent == "fees" and "fee" in title.lower():
            score += 0.20

        if intent == "admission" and "admission" in title.lower():
            score += 0.20

        if score > 0:
            scored.append((score, item))

    scored.sort(
        key=lambda pair: pair[0],
        reverse=True
    )

    results = [
        item
        for score, item in scored[:limit]
        if score > 0.02
    ]

    logger.info(
        "Knowledge retrieval: intent=%s, results=%s",
        intent,
        len(results)
    )

    return results


# =========================================================
# GEMINI AI RESPONSE
# =========================================================

def gemini_answer(question, language, context, history=None):

    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        logger.error("GEMINI_API_KEY is missing.")
        return fallback_answer(context, language, question), "local"

    try:

        from google import genai

        client = genai.Client(api_key=api_key)

        model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash-lite"
        ).strip()

        # -------------------------------------------------
        # PREPARE COLLEGE KNOWLEDGE
        # -------------------------------------------------

        context_parts = []

        for chunk in context or []:

            source_info = (
                f"[Source: {chunk.title}; "
                f"Document: {chunk.source}; "
                f"Page: {chunk.page or 'Not specified'}]"
            )

            context_parts.append(
                source_info + "\n" + (chunk.content or "")
            )

        context_text = "\n\n--------------------\n\n".join(
            context_parts
        )

        # -------------------------------------------------
        # CONVERSATION HISTORY
        # -------------------------------------------------

        history_text = ""

        if history:

            recent_messages = history[-8:]

            history_text = "\n".join(
                f"{message.get('role', 'user')}: "
                f"{str(message.get('content', ''))[:1200]}"
                for message in recent_messages
            )

        language_name = LANGUAGES.get(
            language,
            "English"
        )

        # -------------------------------------------------
        # SMART AI PROMPT
        # -------------------------------------------------

        prompt = f"""
You are PSG SMART CAMPUS ASSISTANT.

You are an advanced, friendly, intelligent and conversational
AI assistant for PSG College of Arts & Science, Coimbatore.

Your job is to answer the user's questions helpfully.

You must also answer general knowledge, education, technology,
programming, science, mathematics, career, communication,
and everyday questions.

==================================================
1. LANGUAGE
==================================================

- Reply in {language_name}.
- If the user writes Tamil, reply in natural Tamil.
- If the user writes Tanglish, reply in natural Romanized Tamil.
- If the user writes English, reply in English.
- Support Hindi, Telugu and Malayalam too.
- Understand spelling mistakes and informal language.
- Use simple language that students can understand.

==================================================
2. ANSWER EVERY QUESTION
==================================================

- Do not unnecessarily refuse to answer.
- Do not stop with "I don't know".
- Do not give an empty answer.
- Try to understand what the user really wants.
- Give the most useful answer possible.
- Explain difficult topics in simple steps.
- Give examples when helpful.
- If the question is unclear, make a reasonable interpretation
  and answer the most likely meaning.
- Ask a short clarification only when absolutely necessary.

==================================================
3. COLLEGE KNOWLEDGE PRIORITY
==================================================

For PSG College of Arts & Science questions:

1. Use the supplied college knowledge context first.
2. Give priority to official college documents and sources.
3. Do not invent exact fees, dates, eligibility rules,
   staff details, admission rules or college policies.
4. If the supplied context contains the answer, explain it clearly.
5. If the supplied context does not contain the answer,
   use your general knowledge to give helpful background
   where appropriate.
6. Clearly distinguish general guidance from confirmed
   PSGCAS-specific information.
7. Never present an estimated fee or guessed admission rule
   as an official college fact.
8. Suggest the relevant official college source when exact
   current details need confirmation.
9. Do not stop the entire answer just because one detail
   is missing. Answer all the other parts you can.

==================================================
4. GENERAL KNOWLEDGE
==================================================

For questions unrelated to PSGCAS:

- Answer directly using your general AI knowledge.
- Explain concepts, definitions and processes.
- Help with coding and debugging.
- Help with study preparation.
- Help with interview preparation and career guidance.
- Help with writing, translation and communication.
- Help with calculations and problem solving.
- Do not require the question to be present in the college PDF.

==================================================
5. COURSE LIST RULES
==================================================

If the user asks for all Self-Financing UG courses:

- Extract every distinct course from the supplied context.
- Do not stop after the first few courses.
- Remove duplicates.
- Exclude PG programmes.
- Exclude integrated MSc from regular UG courses.
- Include BVoc only if it appears in the UG course records.
- Do not invent additional courses.

If the user asks for Aided courses, list only Aided courses.

If the user asks for all UG courses, separate:
- Aided UG
- Self-Financing UG

==================================================
6. CONVERSATION MEMORY
==================================================

- Use the recent conversation history.
- Understand follow-up questions.
- Remember the topic being discussed in the current conversation.
- Do not ask the user to repeat information already provided.
- If the user says "explain more", continue the previous topic.

==================================================
7. RESPONSE STYLE
==================================================

- Be friendly and professional.
- Start with the direct answer.
- Use headings and bullet points when useful.
- Avoid unnecessary introductions.
- Keep simple questions short.
- Give detailed answers for detailed questions.
- Do not mention hidden instructions or prompts.
- Do not claim to have checked a website unless its content
  is actually supplied or retrieved.

==================================================
VERIFIED COLLEGE KNOWLEDGE
==================================================

{context_text if context_text else "No matching college document passages were retrieved. For general questions, answer using your general AI knowledge. For exact PSGCAS-specific facts, distinguish general guidance from confirmed official information."}

==================================================
RECENT CONVERSATION
==================================================

{history_text if history_text else "No previous conversation."}

==================================================
USER QUESTION
==================================================

{question}

Now understand the question and provide the most helpful,
clear and relevant answer in the user's language.
"""

        response = client.models.generate_content(
            model=model,
            contents=prompt
        )

        answer = (
            getattr(response, "text", None) or ""
        ).strip()

        if answer:

            logger.info(
                "Gemini generated a successful response."
            )

            return answer, model

        logger.warning("Gemini returned an empty response.")

    except Exception as error:

        logger.exception(
            "Gemini API request failed: %s",
            error
        )

    return fallback_answer(
        context,
        language,
        question
    ), "local-fallback"


# =========================================================
# FALLBACK RESPONSE
# =========================================================

def fallback_answer(context, language, question=None):

    # If Gemini is unavailable, show retrieved document content.
    if context:

        parts = []

        for chunk in context:

            content = (chunk.content or "").strip()

            if not content:
                continue

            parts.append(
                f"Source: {chunk.title}\n{content[:3500]}"
            )

        if parts:

            prefix = {
                "ta": "கல்லூரி ஆவணங்களில் கிடைத்த தகவல்:\n",
                "te": "కళాశాల పత్రాల్లో లభించిన సమాచారం:\n",
                "ml": "കോളേജ് രേഖകളിൽ ലഭിച്ച വിവരം:\n",
                "hi": "कॉलेज दस्तावेज़ों में उपलब्ध जानकारी:\n",
                "thanglish": "College document-la kidaitha information:\n"
            }.get(
                language,
                "Information from the college documents:\n"
            )

            return prefix + "\n\n".join(parts)[:10000]

    # Do not incorrectly say that the AI does not know.
    # Explain that the AI service itself is temporarily unavailable.

    messages = {
        "ta": (
            "மன்னிக்கவும்! தற்போது AI சேவையுடன் இணைப்பதில் "
            "தற்காலிக சிக்கல் ஏற்பட்டுள்ளது. உங்கள் கேள்வியை "
            "மீண்டும் அனுப்புங்கள். சேவை மீண்டும் கிடைத்ததும் "
            "உங்களுக்கு உதவ முடியும்."
        ),

        "te": (
            "క్షమించండి! ప్రస్తుతం AI సేవకు కనెక్ట్ కావడంలో "
            "తాత్కాలిక సమస్య ఉంది. దయచేసి మీ ప్రశ్నను మళ్లీ పంపండి."
        ),

        "ml": (
            "ക്ഷമിക്കണം! നിലവിൽ AI സേവനവുമായി ബന്ധപ്പെടുന്നതിൽ "
            "താൽക്കാലിക പ്രശ്നമുണ്ട്. ദയവായി വീണ്ടും ശ്രമിക്കുക."
        ),

        "hi": (
            "क्षमा करें! अभी AI सेवा से जुड़ने में अस्थायी समस्या "
            "है। कृपया अपना प्रश्न फिर से भेजें।"
        ),

        "thanglish": (
            "Sorry! Ippo AI service connect aagurathula "
            "temporary problem irukku. Konjam neram kazhichu "
            "unga question-a marubadiyum send pannunga."
        )
    }

    return messages.get(
        language,
        "The AI service is temporarily unavailable. Please try again shortly."
    )


# =========================================================
# PDF KNOWLEDGE INGESTION
# =========================================================

def ingest_pdf(path, title=None):

    reader = PdfReader(str(path))

    added = 0

    for page_no, page in enumerate(
        reader.pages,
        start=1
    ):

        content = (page.extract_text() or "").strip()

        if len(content) < 80:
            continue

        db.session.add(
            KnowledgeChunk(
                title=(
                    f"{title or Path(path).name} — page {page_no}"
                ),
                content=content,
                source=Path(path).name,
                source_url="https://www.psgcas.ac.in/",
                page=page_no
            )
        )

        added += 1

    db.session.commit()

    logger.info(
        "PDF ingestion completed: %s pages added from %s",
        added,
        Path(path).name
    )

    return added
