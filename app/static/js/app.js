
/* =====================================================
   PSG SMART CAMPUS ASSISTANT
   PREMIUM FRONTEND JAVASCRIPT
===================================================== */

const $ = (selector) => document.querySelector(selector);

const form = $("#chatForm");
const input = $("#messageInput");
const messages = $("#messages");
const welcome = $("#welcome");
const scroll = $("#chatScroll");
const sendBtn = $("#sendBtn");

let busy = false;
let recognition = null;
let lastQuestion = "";
let typingTimers = new Set();

/* =====================================================
   TOAST NOTIFICATION
===================================================== */

function toast(message) {
    const el = $("#toast");

    if (!el) return;

    el.textContent = message;
    el.classList.add("show");

    setTimeout(() => {
        el.classList.remove("show");
    }, 2600);
}


/* =====================================================
   SAFE HTML
===================================================== */

function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}


/* =====================================================
   SAFE URL
===================================================== */

function safeUrl(value) {
    try {
        const url = new URL(
            value || "https://www.psgcas.ac.in/",
            window.location.origin
        );

        if (url.protocol === "https:" || url.protocol === "http:") {
            return escapeHtml(url.href);
        }
    } catch (error) {
        // Use the official college website as fallback.
    }

    return "https://www.psgcas.ac.in/";
}


/* =====================================================
   TEXT FORMATTER
===================================================== */

function formatText(text) {
    let safe = escapeHtml(text || "");

    // Bold text
    safe = safe.replace(
        /\*\*(.*?)\*\*/g,
        "<strong>$1</strong>"
    );

    // Inline code
    safe = safe.replace(
        /`([^`]+)`/g,
        "<code>$1</code>"
    );

    // Line breaks
    safe = safe.replace(/\n/g, "<br>");

    return safe;
}


/* =====================================================
   SCROLL
===================================================== */

function scrollToBottom() {
    if (!scroll) return;

    scroll.scrollTo({
        top: scroll.scrollHeight,
        behavior: "smooth"
    });
}


/* =====================================================
   TYPEWRITER EFFECT
===================================================== */

function typeText(element, text) {

    if (!element) return;

    let index = 0;

    const speed = Math.max(
        2,
        Math.ceil(text.length / 100)
    );

    function step() {

        index = Math.min(
            text.length,
            index + speed
        );

        element.innerHTML =
            formatText(text.slice(0, index)) +
            (
                index < text.length
                    ? '<span class="typing-cursor"></span>'
                    : ""
            );

        scrollToBottom();

        if (index < text.length) {
            const timer = requestAnimationFrame(step);
            typingTimers.add(timer);
        }
    }

    step();
}


/* =====================================================
   SOURCE RENDERING
===================================================== */

function renderSources(sources) {

    if (!Array.isArray(sources) || !sources.length) {
        return "";
    }

    const links = sources.map(source => {

        const url = safeUrl(source.url);

        const title = escapeHtml(
            source.title || source.source || "College source"
        );

        const page = source.page
            ? ` · p.${escapeHtml(source.page)}`
            : "";

        return `
            <a href="${url}"
               target="_blank"
               rel="noopener noreferrer">
                ${title}${page} ↗
            </a>
        `;

    }).join("");

    return `
        <div class="source-list">
            <span>✧ SOURCES</span>
            ${links}
        </div>
    `;
}


/* =====================================================
   MESSAGE RENDERING
===================================================== */

function renderMessage(
    role,
    content,
    sources = [],
    language = "en",
    animate = false
) {

    if (welcome) {
        welcome.classList.add("hidden");
    }

    const row = document.createElement("article");

    row.className = `message-row ${role}`;

    const isAssistant = role === "assistant";

    const avatar = isAssistant
        ? '<div class="message-avatar" aria-hidden="true">✦</div>'
        : '<div class="user-avatar" aria-hidden="true">YOU</div>';

    const sourceHtml = isAssistant
        ? renderSources(sources)
        : "";

    const actions = isAssistant
        ? `
            <div class="answer-actions">
                <button data-action="copy" title="Copy answer">
                    ▢ Copy
                </button>

                <button data-action="speak" title="Read answer aloud">
                    ◖ Sound
                </button>

                <button data-action="regenerate" title="Regenerate answer">
                    ↻ Regenerate
                </button>
            </div>
        `
        : "";

    row.innerHTML = `
        ${avatar}

        <div class="message-body">

            <div class="message-meta">
                ${isAssistant ? "PSG SMART ASSISTANT" : "YOU"}
                <span>
                    ${isAssistant ? "· VERIFIED KNOWLEDGE" : ""}
                </span>
            </div>

            <div class="message-content">
                ${
                    animate
                        ? '<span class="typing-cursor"></span>'
                        : formatText(content)
                }
            </div>

            ${sourceHtml}

            ${actions}

        </div>
    `;

    row.dataset.language = language || "en";
    row.dataset.answer = content || "";

    messages.appendChild(row);

    if (animate) {
        typeText(
            row.querySelector(".message-content"),
            content || ""
        );
    }

    scrollToBottom();

    return row;
}


/* =====================================================
   THINKING INDICATOR
===================================================== */

function showThinking() {

    $("#thinking")?.remove();

    const el = document.createElement("article");

    el.className = "message-row assistant thinking";
    el.id = "thinking";

    el.innerHTML = `
        <div class="message-avatar">✦</div>

        <div class="message-body">

            <div class="message-meta">
                PSG SMART ASSISTANT
            </div>

            <div class="message-content">

                <div class="thinking-dots">
                    <i></i>
                    <i></i>
                    <i></i>

                    <span>
                        Finding the right information…
                    </span>
                </div>

            </div>

        </div>
    `;

    messages.appendChild(el);

    scrollToBottom();
}


/* =====================================================
   SEND MESSAGE
===================================================== */

async function sendMessage(text) {

    text = (text || "").trim();

    if (!text || busy) return;

    busy = true;
    lastQuestion = text;

    renderMessage("user", text);

    input.value = "";
    input.style.height = "auto";

    sendBtn.disabled = true;

    showThinking();

    try {

        const response = await fetch("/api/chat", {

            method: "POST",

            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": window.APP_CSRF
            },

            body: JSON.stringify({

                message: text,

                language: $("#languageSelect")?.value || "auto"

            })

        });

        const data = await response.json();

        $("#thinking")?.remove();

        if (!response.ok) {
            throw new Error(
                data.error || "Unable to get a response."
            );
        }

        if (!data.answer) {
            throw new Error("The assistant returned an empty response.");
        }

        const row = renderMessage(
            "assistant",
            data.answer,
            data.sources || [],
            data.language || "en",
            true
        );

        row.dataset.answer = data.answer;

    } catch (error) {

        $("#thinking")?.remove();

        renderMessage(
            "assistant",
            "Sorry! A temporary connection problem occurred. Please try again."
        );

        toast(error.message);

    } finally {

        busy = false;

        sendBtn.disabled = false;

        input.focus();
    }
}


/* =====================================================
   CHAT FORM
===================================================== */

if (form) {

    form.addEventListener("submit", event => {

        event.preventDefault();

        sendMessage(input.value);

    });

}


/* =====================================================
   AUTO RESIZE INPUT
===================================================== */

if (input) {

    input.addEventListener("input", () => {

        input.style.height = "auto";

        input.style.height =
            Math.min(input.scrollHeight, 130) + "px";

    });


    input.addEventListener("keydown", event => {

        if (
            event.key === "Enter" &&
            !event.shiftKey
        ) {

            event.preventDefault();

            form.requestSubmit();

        }

    });

}


/* =====================================================
   QUICK PROMPTS
===================================================== */

document.querySelectorAll("[data-prompt]").forEach(element => {

    element.addEventListener("click", () => {

        sendMessage(element.dataset.prompt);

    });

});


/* =====================================================
   CLEAR INPUT
===================================================== */

$("#clearInput")?.addEventListener("click", () => {

    input.value = "";

    input.style.height = "auto";

    input.focus();

});


/* =====================================================
   NEW CONVERSATION
===================================================== */

$("#newChat")?.addEventListener("click", async () => {

    if (busy) {
        toast("Please wait for the current response.");
        return;
    }

    try {

        const response = await fetch("/api/new-chat", {

            method: "POST",

            headers: {
                "X-CSRFToken": window.APP_CSRF
            }

        });

        if (!response.ok) {
            throw new Error("Could not start a new conversation.");
        }

        messages.innerHTML = "";

        welcome?.classList.remove("hidden");

        lastQuestion = "";

        toast("New conversation started.");

    } catch (error) {

        toast(error.message);

    }

});


/* =====================================================
   MESSAGE ACTIONS
===================================================== */

messages?.addEventListener("click", async event => {

    const button = event.target.closest("button[data-action]");

    if (!button) return;

    const row = button.closest(".message-row");

    if (!row) return;

    const content = row.querySelector(".message-content");

    const text = content?.innerText || "";

    const action = button.dataset.action;


    /* COPY */

    if (action === "copy") {

        try {

            await navigator.clipboard.writeText(text);

            toast("Answer copied.");

        } catch (error) {

            toast("Unable to copy. Please select the text manually.");

        }

    }


    /* SOUND */

    if (action === "speak") {

        speak(
            text,
            row.dataset.language || "en"
        );

    }


    /* REGENERATE */

    if (action === "regenerate") {

        if (busy) return;

        button.disabled = true;

        toast("Regenerating answer…");

        try {

            const response = await fetch("/api/regenerate", {

                method: "POST",

                headers: {
                    "X-CSRFToken": window.APP_CSRF
                }

            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.error || "Could not regenerate."
                );
            }

            renderMessage(
                "assistant",
                data.answer,
                data.sources || [],
                data.language || "en",
                true
            );

        } catch (error) {

            toast(error.message);

        } finally {

            button.disabled = false;

        }

    }

});


/* =====================================================
   TEXT TO SPEECH
===================================================== */

async function speak(text, language) {

    if (!text) return;

    const languageCodes = {

        ta: "ta-IN",
        thanglish: "ta-IN",
        hi: "hi-IN",
        te: "te-IN",
        ml: "ml-IN",
        en: "en-IN"

    };

    const selectedLanguage =
        languageCodes[language] || "en-IN";


    /* Try Flask TTS first */

    try {

        const response = await fetch("/api/tts", {

            method: "POST",

            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": window.APP_CSRF
            },

            body: JSON.stringify({

                text: text,

                language: language

            })

        });

        if (response.ok) {

            const blob = await response.blob();

            const url = URL.createObjectURL(blob);

            const audio = new Audio(url);

            audio.onended = () => {
                URL.revokeObjectURL(url);
            };

            audio.onerror = () => {
                URL.revokeObjectURL(url);
            };

            await audio.play();

            return;
        }

    } catch (error) {

        // Use browser speech as fallback.

    }


    /* Browser TTS fallback */

    if (!("speechSynthesis" in window)) {

        toast("Voice output is not supported in this browser.");

        return;

    }

    speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);

    utterance.lang = selectedLanguage;

    const voices = speechSynthesis.getVoices();

    const match = voices.find(voice =>
        voice.lang.toLowerCase().startsWith(
            selectedLanguage.slice(0, 2)
        )
    );

    if (match) {
        utterance.voice = match;
    }

    speechSynthesis.speak(utterance);

}


/* =====================================================
   EXPORT CHAT
===================================================== */

$("#exportBtn")?.addEventListener("click", () => {

    window.location.href = "/api/export";

});


/* =====================================================
   DARK / LIGHT THEME
===================================================== */

const savedTheme = localStorage.getItem("psg-theme");

if (savedTheme === "light") {

    document.body.classList.add("light-theme");

}

$("#themeToggle")?.addEventListener("click", () => {

    document.body.classList.toggle("light-theme");

    const theme = document.body.classList.contains("light-theme")
        ? "light"
        : "dark";

    localStorage.setItem("psg-theme", theme);

});


/* =====================================================
   MOBILE SIDEBAR
===================================================== */

$("#menuToggle")?.addEventListener("click", () => {

    $("#sidebar")?.classList.toggle("open");

});


/* Close mobile sidebar after choosing an item */

document.querySelectorAll(".side-link").forEach(link => {

    link.addEventListener("click", () => {

        if (window.innerWidth <= 850) {

            $("#sidebar")?.classList.remove("open");

        }

    });

});


/* =====================================================
   VOICE INPUT
===================================================== */

function initVoice() {

    const voiceButton = $("#voiceBtn");

    if (!voiceButton) return;

    const SpeechRecognition =
        window.SpeechRecognition ||
        window.webkitSpeechRecognition;

    if (!SpeechRecognition) {

        voiceButton.addEventListener("click", () => {

            toast("Voice input is not supported. Try Chrome.");

        });

        return;
    }

    recognition = new SpeechRecognition();

    recognition.interimResults = false;

    recognition.continuous = false;


    voiceButton.addEventListener("click", () => {

        const selectedLanguage =
            $("#languageSelect")?.value || "en";

        const languageCodes = {

            ta: "ta-IN",
            thanglish: "ta-IN",
            hi: "hi-IN",
            te: "te-IN",
            ml: "ml-IN",
            en: "en-IN",
            auto: "en-IN"

        };

        recognition.lang =
            languageCodes[selectedLanguage] || "en-IN";

        try {

            recognition.start();

            toast("Listening… speak now.");

        } catch (error) {

            toast("Microphone is already active.");

        }

    });


    recognition.onresult = event => {

        const transcript =
            event.results[0][0].transcript;

        input.value = transcript;

        input.dispatchEvent(
            new Event("input")
        );

        input.focus();

    };


    recognition.onerror = () => {

        toast(
            "Microphone error. Check browser permission and try again."
        );

    };


    recognition.onend = () => {

        // Recognition session ended.

    };

}

initVoice();


/* =====================================================
   LOAD CHAT HISTORY
===================================================== */

(async function loadHistory() {

    try {

        const response = await fetch("/api/history");

        if (!response.ok) return;

        const data = await response.json();

        if (
            Array.isArray(data.messages) &&
            data.messages.length
        ) {

            welcome?.classList.add("hidden");

            data.messages.forEach(message => {

                renderMessage(
                    message.role,
                    message.content,
                    message.sources || [],
                    message.language || "en",
                    false
                );

            });

        }

    } catch (error) {

        console.warn(
            "Chat history could not be loaded:",
            error
        );

    }

})();
