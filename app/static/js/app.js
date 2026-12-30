
/* =====================================================
   PSG SMART CAMPUS ASSISTANT
   PREMIUM FRONTEND JAVASCRIPT
   RECENT CHATS + CHAT HISTORY ENABLED
===================================================== */

const $ = (selector) => document.querySelector(selector);

const form = $("#chatForm");
const input = $("#messageInput");
const messages = $("#messages");
const welcome = $("#welcome");
const scroll = $("#chatScroll");
const sendBtn = $("#sendBtn");
const languageSelect = $("#languageSelect");
const historyList = $("#historyList");

let busy = false;
let recognition = null;
let lastQuestion = "";
let animationId = null;
let toastTimer = null;

/* =====================================================
   LANGUAGE SETTINGS
===================================================== */

const languageCodes = {
    en: "en-IN",
    ta: "ta-IN",
    thanglish: "ta-IN",
    hi: "hi-IN",
    te: "te-IN",
    ml: "ml-IN",
    auto: "en-IN"
};

function getSelectedLanguage() {
    return languageSelect?.value || "auto";
}

function getSpeechLanguage(language) {
    return languageCodes[language] || "en-IN";
}

/* =====================================================
   TOAST NOTIFICATION
===================================================== */

function toast(message) {
    const el = $("#toast");
    if (!el) return;

    el.textContent = message;
    el.classList.add("show");

    clearTimeout(toastTimer);

    toastTimer = setTimeout(() => {
        el.classList.remove("show");
    }, 2600);
}

/* =====================================================
   SAFE HTML
===================================================== */

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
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

        if (
            url.protocol === "https:" ||
            url.protocol === "http:"
        ) {
            return escapeHtml(url.href);
        }
    } catch (error) {
        // Official website fallback.
    }

    return "https://www.psgcas.ac.in/";
}

/* =====================================================
   TEXT FORMATTING
===================================================== */

function formatInline(text) {
    let safe = escapeHtml(text);

    safe = safe.replace(
        /`([^`]+)`/g,
        "<code>$1</code>"
    );

    safe = safe.replace(
        /\*\*(.*?)\*\*/g,
        "<strong>$1</strong>"
    );

    safe = safe.replace(
        /(^|[^*])\*([^*\n]+)\*/g,
        "$1<em>$2</em>"
    );

    return safe;
}

function formatText(text) {
    const lines = String(text || "")
        .replace(/\r/g, "")
        .split("\n");

    let html = "";
    let listOpen = false;
    let orderedOpen = false;

    function closeLists() {
        if (listOpen) {
            html += "</ul>";
            listOpen = false;
        }

        if (orderedOpen) {
            html += "</ol>";
            orderedOpen = false;
        }
    }

    lines.forEach(line => {
        const trimmed = line.trim();

        if (!trimmed) {
            closeLists();
            return;
        }

        const heading = trimmed.match(/^#{1,6}\s+(.+)$/);

        if (heading) {
            closeLists();
            html += `<h3>${formatInline(heading[1])}</h3>`;
            return;
        }

        const bullet = trimmed.match(/^(?:[-*•])\s+(.+)$/);

        if (bullet) {
            if (orderedOpen) {
                closeLists();
            }

            if (!listOpen) {
                html += "<ul>";
                listOpen = true;
            }

            html += `<li>${formatInline(bullet[1])}</li>`;
            return;
        }

        const numbered = trimmed.match(/^\d+[.)]\s+(.+)$/);

        if (numbered) {
            if (listOpen) {
                closeLists();
            }

            if (!orderedOpen) {
                html += "<ol>";
                orderedOpen = true;
            }

            html += `<li>${formatInline(numbered[1])}</li>`;
            return;
        }

        closeLists();

        html += `<p>${formatInline(trimmed)}</p>`;
    });

    closeLists();

    return html;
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
        Math.ceil(text.length / 120)
    );

    function step() {
        index = Math.min(text.length, index + speed);

        element.innerHTML =
            formatText(text.slice(0, index)) +
            (
                index < text.length
                    ? '<span class="typing-cursor"></span>'
                    : ""
            );

        scrollToBottom();

        if (index < text.length) {
            requestAnimationFrame(step);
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
    if (!messages) return null;

    welcome?.classList.add("hidden");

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
   RECENT CHATS — LOAD AND DISPLAY
===================================================== */

async function refreshConversations() {
    if (!historyList) return;

    try {
        const response = await fetch("/api/conversations", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Unable to load conversations.");
        }

        const data = await response.json();

        const conversations = data.conversations || [];

        historyList.innerHTML = "";

        if (!conversations.length) {
            historyList.innerHTML = `
                <div class="history-empty">
                    Your conversations appear here.
                </div>
            `;

            return;
        }

        conversations.forEach(chat => {
            const button = document.createElement("button");

            button.type = "button";
            button.className = "history-item";

            if (chat.active) {
                button.classList.add("active");
            }

            button.dataset.chatId = chat.id;

            button.innerHTML = `
                <span class="history-icon">◷</span>
                <span class="history-title"></span>
            `;

            button.querySelector(".history-title").textContent =
                chat.title || "New conversation";

            historyList.appendChild(button);
        });

    } catch (error) {
        console.error("Recent chats error:", error);

        historyList.innerHTML = `
            <div class="history-empty">
                Unable to load recent chats.
            </div>
        `;
    }
}

/* =====================================================
   OPEN PREVIOUS CONVERSATION
===================================================== */

async function openConversation(chatId) {
    if (!chatId || busy) return;

    try {
        const response = await fetch("/api/open-chat", {
            method: "POST",

            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": window.APP_CSRF
            },

            body: JSON.stringify({
                chat_id: chatId
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || "Unable to open conversation."
            );
        }

        messages.innerHTML = "";

        const chatMessages = data.messages || [];

        if (chatMessages.length) {
            welcome?.classList.add("hidden");

            chatMessages.forEach(message => {
                renderMessage(
                    message.role,
                    message.content,
                    message.sources || [],
                    message.language || "en",
                    false
                );
            });
        } else {
            welcome?.classList.remove("hidden");
        }

        const lastUserMessage = [...chatMessages]
            .reverse()
            .find(message => message.role === "user");

        lastQuestion = lastUserMessage
            ? lastUserMessage.content
            : "";

        await refreshConversations();

        scrollToBottom();

        $("#sidebar")?.classList.remove("open");

    } catch (error) {
        toast(error.message);
    }
}

/* =====================================================
   RECENT CHAT CLICK EVENT
===================================================== */

historyList?.addEventListener("click", event => {
    const item = event.target.closest(".history-item");

    if (!item) return;

    openConversation(item.dataset.chatId);
});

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

    if (input) {
        input.value = "";
        input.style.height = "auto";
    }

    if (sendBtn) sendBtn.disabled = true;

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
                language: getSelectedLanguage()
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
            throw new Error(
                "The assistant returned an empty response."
            );
        }

        renderMessage(
            "assistant",
            data.answer,
            data.sources || [],
            data.language || getSelectedLanguage(),
            true
        );

        // Refresh Recent Chats after saving the conversation.
        await refreshConversations();

    } catch (error) {
        $("#thinking")?.remove();

        renderMessage(
            "assistant",
            "Sorry! A temporary connection problem occurred. Please try again."
        );

        toast(error.message);

    } finally {
        busy = false;

        if (sendBtn) sendBtn.disabled = false;

        input?.focus();
    }
}

/* =====================================================
   CHAT FORM
===================================================== */

form?.addEventListener("submit", event => {
    event.preventDefault();
    sendMessage(input?.value);
});

/* =====================================================
   AUTO RESIZE INPUT
===================================================== */

input?.addEventListener("input", () => {
    input.style.height = "auto";

    input.style.height =
        Math.min(input.scrollHeight, 130) + "px";
});

input?.addEventListener("keydown", event => {
    if (
        event.key === "Enter" &&
        !event.shiftKey
    ) {
        event.preventDefault();
        form?.requestSubmit();
    }
});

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
    if (!input) return;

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

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || "Could not start a new conversation."
            );
        }

        messages.innerHTML = "";

        welcome?.classList.remove("hidden");

        lastQuestion = "";

        if (input) {
            input.value = "";
            input.style.height = "auto";
        }

        await refreshConversations();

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

    const text =
        row.dataset.answer ||
        content?.innerText ||
        "";

    const action = button.dataset.action;

    // COPY
    if (action === "copy") {
        try {
            await navigator.clipboard.writeText(text);
            toast("Answer copied.");
        } catch (error) {
            toast("Unable to copy. Please select the text manually.");
        }
    }

    // SOUND
    if (action === "speak") {
        speak(text, row.dataset.language || "en");
    }

    // REGENERATE
    if (action === "regenerate") {
        if (busy) return;

        button.disabled = true;

        try {
            const response = await fetch("/api/regenerate", {
                method: "POST",

                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": window.APP_CSRF
                },

                body: JSON.stringify({
                    language: getSelectedLanguage()
                })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.error || "Could not regenerate."
                );
            }

            if (!data.answer) {
                throw new Error(
                    "The assistant returned an empty response."
                );
            }

            renderMessage(
                "assistant",
                data.answer,
                data.sources || [],
                data.language || getSelectedLanguage(),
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

    const selectedLanguage = getSpeechLanguage(language);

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

            audio.onended = () => URL.revokeObjectURL(url);
            audio.onerror = () => URL.revokeObjectURL(url);

            await audio.play();

            return;
        }

    } catch (error) {
        // Browser speech fallback.
    }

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
            selectedLanguage.slice(0, 2).toLowerCase()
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

try {
    const savedTheme = localStorage.getItem("psg-theme");

    if (savedTheme === "light") {
        document.body.classList.add("light-theme");
    }

} catch (error) {
    console.warn("Theme preference unavailable.");
}

$("#themeToggle")?.addEventListener("click", () => {
    document.body.classList.toggle("light-theme");

    const theme =
        document.body.classList.contains("light-theme")
            ? "light"
            : "dark";

    try {
        localStorage.setItem("psg-theme", theme);
    } catch (error) {
        console.warn("Could not save theme preference.");
    }
});

/* =====================================================
   MOBILE SIDEBAR
===================================================== */

$("#menuToggle")?.addEventListener("click", () => {
    $("#sidebar")?.classList.toggle("open");
});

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
            toast(
                "Voice input is not supported. Please try Chrome."
            );
        });

        return;
    }

    recognition = new SpeechRecognition();

    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;

    voiceButton.addEventListener("click", () => {
        if (busy) {
            toast("Please wait for the current response.");
            return;
        }

        const selectedLanguage = getSelectedLanguage();

        recognition.lang =
            getSpeechLanguage(selectedLanguage);

        try {
            recognition.start();

            voiceButton.classList.add("recording");

            toast("🎙 Listening… speak now.");

        } catch (error) {
            toast("Microphone is already active.");
        }
    });

    recognition.onresult = event => {
        const transcript =
            event.results[0][0].transcript.trim();

        if (!transcript) {
            toast("No speech detected. Please try again.");
            return;
        }

        input.value = transcript;

        input.dispatchEvent(new Event("input"));

        input.focus();

        toast("Voice captured successfully.");
    };

    recognition.onerror = event => {
        voiceButton.classList.remove("recording");

        if (event.error === "not-allowed") {
            toast("Please allow microphone access in your browser.");
        } else if (event.error === "no-speech") {
            toast("No speech detected. Please try again.");
        } else {
            toast("Microphone error. Please try again.");
        }
    };

    recognition.onend = () => {
        voiceButton.classList.remove("recording");
    };
}

initVoice();

/* =====================================================
   LOAD CHAT HISTORY + RECENT CHATS
===================================================== */

(async function loadHistory() {
    try {
        const response = await fetch("/api/history", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Unable to load chat history.");
        }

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

            const lastUserMessage = [...data.messages]
                .reverse()
                .find(message => message.role === "user");

            if (lastUserMessage) {
                lastQuestion = lastUserMessage.content;
            }
        }

        // Load Recent Chats sidebar.
        await refreshConversations();

    } catch (error) {
        console.error("History loading error:", error);

        toast("Could not load chat history.");
    }
})();

/* =====================================================
   CAMPUS BACKGROUND EFFECTS
===================================================== */

// Change "snow" to "rain" if required.
const CAMPUS_WEATHER_EFFECT = "snow";

(function initCampusVisualEffects() {

    if (
        window.matchMedia(
            "(prefers-reduced-motion: reduce)"
        ).matches
    ) return;

    const canvas = document.createElement("canvas");

    canvas.id = "campus-particles";

    document.body.prepend(canvas);

    const ctx = canvas.getContext("2d");

    if (!ctx) return;

    // Cursor glow.
    const cursor = document.createElement("div");

    cursor.id = "campus-cursor-glow";

    document.body.appendChild(cursor);

    let width = 0;
    let height = 0;

    let particles = [];

    const isRain = CAMPUS_WEATHER_EFFECT === "rain";

    const particleCount = Math.min(
        100,
        Math.max(
            35,
            Math.floor(window.innerWidth / 13)
        )
    );

    function resizeCanvas() {
        width = window.innerWidth;
        height = window.innerHeight;

        const dpr = Math.min(
            window.devicePixelRatio || 1,
            2
        );

        canvas.width = width * dpr;
        canvas.height = height * dpr;

        canvas.style.width = `${width}px`;
        canvas.style.height = `${height}px`;

        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function createParticle(randomY = true) {
        return {
            x: Math.random() * width,

            y: randomY
                ? Math.random() * height
                : -20,

            size: isRain
                ? Math.random() * 1.1 + 0.5
                : Math.random() * 2.2 + 0.8,

            speed: isRain
                ? Math.random() * 5 + 7
                : Math.random() * 0.8 + 0.3,

            drift: Math.random() * 0.8 - 0.4,

            opacity: Math.random() * 0.3 + 0.12
        };
    }

    function initParticles() {
        particles = Array.from(
            { length: particleCount },
            () => createParticle()
        );
    }

    function animateFrame() {
        ctx.clearRect(0, 0, width, height);

        particles.forEach(particle => {

            ctx.beginPath();

            if (isRain) {

                ctx.strokeStyle =
                    `rgba(145,205,255,${particle.opacity})`;

                ctx.lineWidth = particle.size;

                ctx.moveTo(
                    particle.x,
                    particle.y
                );

                ctx.lineTo(
                    particle.x - 2,
                    particle.y + particle.speed * 2
                );

                ctx.stroke();

                particle.y += particle.speed;

                particle.x += particle.drift - 0.7;

            } else {

                ctx.fillStyle =
                    `rgba(225,240,255,${particle.opacity})`;

                ctx.shadowBlur = 6;

                ctx.shadowColor =
                    "rgba(120,200,255,.35)";

                ctx.arc(
                    particle.x,
                    particle.y,
                    particle.size,
                    0,
                    Math.PI * 2
                );

                ctx.fill();

                ctx.shadowBlur = 0;

                particle.y += particle.speed;

                particle.x +=
                    particle.drift +
                    Math.sin(particle.y * 0.008) * 0.25;
            }

            if (
                particle.y > height + 20 ||
                particle.x > width + 20 ||
                particle.x < -20
            ) {
                Object.assign(
                    particle,
                    createParticle(false)
                );

                particle.x = Math.random() * width;
            }

        });
    }

    function animationLoop() {
        if (document.hidden) {
            animationId = null;
            return;
        }

        animateFrame();

        animationId =
            requestAnimationFrame(animationLoop);
    }

    function startAnimation() {
        if (animationId !== null) return;

        animationLoop();
    }

    function stopAnimation() {
        if (animationId !== null) {
            cancelAnimationFrame(animationId);

            animationId = null;
        }
    }

    // Cursor movement.
    window.addEventListener("mousemove", event => {
        cursor.style.left = `${event.clientX}px`;
        cursor.style.top = `${event.clientY}px`;
    }, { passive: true });

    // Resize.
    window.addEventListener("resize", () => {
        resizeCanvas();
        initParticles();
    });

    // Pause animation when tab is hidden.
    document.addEventListener(
        "visibilitychange",
        () => {
            if (document.hidden) {
                stopAnimation();
            } else {
                startAnimation();
            }
        }
    );

    resizeCanvas();

    initParticles();

    startAnimation();

})();

/* =====================================================
   END OF PSG SMART CAMPUS ASSISTANT
===================================================== */
