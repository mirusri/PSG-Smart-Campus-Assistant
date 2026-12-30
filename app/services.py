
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
    "thanglish": "Tanglish"
}

SUPPORTED_LANGUAGES = {
    "en", "ta", "hi", "te", "ml", "thanglish"
}


# =========================================================
# LANGUAGE DETECTION
# =========================================================

def detect_language(text):

    text = (text or "").strip()

    if not text:
        return "en"

    # Native scripts always take priority.
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"

    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"

    if re.search(r"[\u0D00-\u0D7F]", text):
        return "ml"

    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    lower = text.lower()

    # Romanized Tamil indicators.
    tamil_hints = (
        "enna", "epdi", "eppadi", "iruka", "irukku",
        "irukkum", "irukuma", "sollu", "solunga",
        "venum", "venam", "pannu", "pannunga",
        "pannalama", "evlo", "yenna", "ethuku",
        "edhuku", "enga", "eppo", "theriyuma",
        "theriyala", "puriyala", "padippu", "padipu",
        "college la", "college ku", "fees evlo",
        "admission eppo", "pathi sollu",
        "explain pannu", "nandri", "vanakkam",
        "seri", "ama", "irukangala", "kidaikuma"
    )

    words = set(re.findall(r"[a-z]+", lower))

    if any(
        phrase in lower for phrase in tamil_hints
    ):
        return "thanglish"

    return "en"


# =========================================================
# RESOLVE RESPONSE LANGUAGE
# =========================================================

def resolve_language(requested_language, question):

    requested = (requested_language or "auto").strip().lower()

    # Explicit dropdown selection always wins.
    if requested in SUPPORTED_LANGUAGES:
        return requested

    # Auto detect only when the user selected Auto.
    return detect_language(question)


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
        "கட்டணம்"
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

        overlap = len(
            query_words.intersection(document_words)
        )

        score = overlap / math.sqrt(
            max(len(document_words), 1)
        )

        title_words = tokenize(title)

        if query_words.intersection(title_words):
            score += 0.25

        keywords = intent_keywords.get(intent, ())

        if any(
            word in combined_text.lower()
            for word in keywords
        ):
            score += 0.10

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

    # Validate language before generating.
    if language not in SUPPORTED_LANGUAGES:
        language = detect_language(question)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:

        logger.error("GEMINI_API_KEY is missing.")

        return fallback_answer(
            context, language, question
        ), "local"

    try:

        from google import genai

        client = genai.Client(api_key=api_key)

        model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash-lite"
        ).strip()

        # Prepare college knowledge.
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

        # Prepare conversation history.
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

        # Strict response language instructions.
        language_rules = {

            "en": """
Respond entirely in natural English.
Use English script.
Do not randomly switch languages.
""",

            "ta": """
CRITICAL LANGUAGE RULE:
Respond entirely in Tamil using Tamil Unicode script.

The user expects a Tamil response.

Even if the question contains English words or is
about English college documents, explain the answer
in Tamil script.

Do not use Tanglish.
Do not write Tamil words using English letters.
Do not use Romanized Tamil.
English technical terms, official course names and
proper nouns may remain in English when necessary.

Example:
வணக்கம்! 😊 உங்கள் கேள்விக்கான பதில் இதோ.
PSG கல்லூரியில் பல்வேறு படிப்புகள் வழங்கப்படுகின்றன.
""",

            "thanglish": """
CRITICAL LANGUAGE RULE:
Respond entirely in natural everyday Tanglish.

Write Tamil words using English letters.

Do not use Tamil Unicode script.
Do not switch to formal English.

Example:
Vanakkam! 😊 Unga kelvikkaana badhil idho.
PSG College-la pala courses available-ah irukku.

English technical terms and official course names
may remain in English.
""",

            "hi": """
Respond entirely in natural Hindi using Devanagari script.
""",

            "te": """
Respond entirely in natural Telugu using Telugu script.
""",

            "ml": """
Respond entirely in natural Malayalam using Malayalam script.
"""
        }

        selected_language_rules = language_rules[language]

        prompt = f"""
You are PSG SMART CAMPUS ASSISTANT.

You are a friendly, intelligent and helpful AI assistant
for PSG College of Arts & Science, Coimbatore.

You help students, applicants, faculty and visitors.

==================================================
MANDATORY RESPONSE LANGUAGE
==================================================

Selected response language: {language_name}
Language code: {language}

{selected_language_rules}

IMPORTANT:

The selected response language is final.

Never replace Tamil with Tanglish automatically.

Never decide to use Tanglish just because the user's
previous message or conversation contained Tanglish.

Use the selected language for this answer.

==================================================
FRIENDLY CONVERSATION
==================================================

- Be friendly, natural and approachable.
- Sound like a helpful campus assistant.
- Use simple language.
- Be polite and encouraging.
- Avoid robotic introductions.
- Use relevant emojis naturally.

Suggested emojis:
👋 😊 🎓 📚 🏫 ✨ 📌 📞 💡 🎯

Use around 1 to 4 emojis when appropriate.
Do not add emojis to every sentence.

==================================================
FORMATTING RULES
==================================================

- Do not use Markdown heading markers (#, ##, ###).
- Use short paragraphs.
- Use simple bullet points for lists.
- Use numbered steps for procedures.
- Keep answers readable and well organised.
- Avoid unnecessary bold formatting.
- Do not put every sentence on a separate line.

==================================================
COLLEGE INFORMATION
==================================================

For PSG College of Arts & Science questions:

1. Prioritise supplied college knowledge.
2. Prefer official college information.
3. Never invent exact fees, dates, eligibility rules,
   staff details or admission policies.
4. If context contains the answer, explain it clearly.
5. If exact information is unavailable, say so honestly.
6. Distinguish general guidance from verified college facts.
7. Do not present estimated fees as official fees.
8. Answer all parts of the question that can be answered.

==================================================
GENERAL QUESTIONS
==================================================

You can also answer questions about:

- Education and examinations
- Programming and technology
- Science and mathematics
- Career and interviews
- Communication and English
- General knowledge
- Everyday topics

Do not restrict general questions to college documents.

==================================================
COURSE LIST RULES
==================================================

When the user asks for all Self-Financing UG courses:

- Include every distinct matching course in the context.
- Remove duplicates.
- Exclude PG programmes.
- Exclude integrated MSc from regular UG courses.
- Include BVoc only if present in the UG records.
- Never invent additional courses.

For Aided courses, list only Aided courses.

For all UG courses, separate:
- Aided UG
- Self-Financing UG

==================================================
CONVERSATION MEMORY
==================================================

- Use recent conversation history.
- Understand follow-up questions.
- Continue the previous topic when requested.
- Do not ask for information already provided.
- Explain more when the user requests more details.

==================================================
VERIFIED COLLEGE KNOWLEDGE
==================================================

{context_text if context_text else
"No matching college document passages were retrieved. Answer general questions using your knowledge. Do not invent official PSGCAS-specific facts."}

==================================================
RECENT CONVERSATION
==================================================

{history_text if history_text else "No previous conversation."}

==================================================
USER QUESTION
==================================================

{question}

Now answer directly in the mandatory selected language.
"""

        response = client.models.generate_content(
            model=model,
            contents=prompt
        )

        answer = (
            getattr(response, "text", None) or ""
        ).strip()

        if answer:

            answer = re.sub(
                r"(?m)^\s{0,3}#{1,6}\s*",
                "",
                answer
            )

            logger.info(
                "Gemini response generated successfully: language=%s",
                language
            )

            return answer, model

        logger.warning(
            "Gemini returned an empty response."
        )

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

                "thanglish": (
                    "College documents-la kidaitha information:\n"
                )

            }.get(
                language,
                "Information from the college documents:\n"
            )

            return prefix + "\n\n".join(parts)[:10000]

    messages = {

        "ta": (
            "மன்னிக்கவும்! தற்போது AI சேவையுடன் இணைப்பதில் "
            "தற்காலிக சிக்கல் ஏற்பட்டுள்ளது. 😊 "
            "சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்."
        ),

        "te": (
            "క్షమించండి! ప్రస్తుతం AI సేవకు కనెక్ట్ కావడంలో "
            "తాత్కాలిక సమస్య ఉంది. దయచేసి మళ్లీ ప్రయత్నించండి. 😊"
        ),

        "ml": (
            "ക്ഷമിക്കണം! നിലവിൽ AI സേവനവുമായി ബന്ധപ്പെടുന്നതിൽ "
            "താൽക്കാലിക പ്രശ്നമുണ്ട്. ദയവായി വീണ്ടും ശ്രമിക്കുക. 😊"
        ),

        "hi": (
            "क्षमा करें! अभी AI सेवा से जुड़ने में अस्थायी समस्या "
            "है। कृपया थोड़ी देर बाद फिर कोशिश करें। 😊"
        ),

        "thanglish": (
            "Sorry da! Ippo AI service connect aagurathula "
            "temporary problem irukku. 😊 "
            "Konjam neram kazhichu marubadiyum try pannunga."
        ),

        "en": (
            "Sorry! The AI service is temporarily unavailable. "
            "Please try again shortly. 😊"
        )
    }

    return messages.get(
        language,
        messages["en"]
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
