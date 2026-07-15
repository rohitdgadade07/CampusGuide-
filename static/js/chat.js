/**
 * chat.js — CampusGuide Chat Page
 * ====================================
 * Features:
 *  - Send/receive messages via /api/chat
 *  - Typing animation
 *  - Copy response to clipboard
 *  - Text-to-speech (voice output)
 *  - Speech-to-text (voice input)
 *  - Dark mode toggle (persisted in localStorage)
 *  - Download chat as .txt
 *  - Clear chat history
 *  - Source modal
 *  - Auto-resize textarea
 *  - Pre-fill question from URL ?q=
 *  - Mobile sidebar toggle
 */

(function () {
  "use strict";

  /* ── DOM refs ─────────────────────────────────────────── */
  const chatWindow    = document.getElementById("chatWindow");
  const chatInput     = document.getElementById("chatInput");
  const sendBtn       = document.getElementById("sendBtn");
  const typingInd     = document.getElementById("typingIndicator");
  const charCount     = document.getElementById("charCount");
  const clearBtn      = document.getElementById("clearHistoryBtn");
  const downloadBtn   = document.getElementById("downloadChatBtn");
  const voiceBtn      = document.getElementById("voiceInputBtn");
  const micIcon       = document.getElementById("micIcon");
  const darkBtnSide   = document.getElementById("darkModeBtn");
  const darkBtnTop    = document.getElementById("darkModeBtnTop");
  const darkIconSide  = document.getElementById("darkModeIcon");
  const darkIconTop   = document.getElementById("darkModeIconTop");
  const langSelect    = document.getElementById("langSelect");
  const langSelectTop = document.getElementById("langSelectTop");
  const sidebar       = document.getElementById("chatSidebar");
  const openSidebarBtn  = document.getElementById("openSidebar");
  const closeSidebarBtn = document.getElementById("closeSidebar");
  const overlay       = document.getElementById("sidebarOverlay");

  /* ── State ────────────────────────────────────────────── */
  let isSending     = false;
  let isRecording   = false;
  let recognition   = null;
  let chatHistory   = [];  // [{role, text, sources, timestamp}]
  const MAX_CHARS   = 500;

  /* ── Dark mode ────────────────────────────────────────── */
  function applyTheme(dark) {
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    const moonClass = dark ? "bi bi-sun" : "bi bi-moon-stars";
    if (darkIconSide) darkIconSide.className = moonClass;
    if (darkIconTop)  darkIconTop.className  = moonClass;
    localStorage.setItem("cg-dark", dark ? "1" : "0");
  }
  const savedDark = localStorage.getItem("cg-dark") === "1";
  applyTheme(savedDark);

  [darkBtnSide, darkBtnTop].forEach((btn) => {
    if (btn) btn.addEventListener("click", () => {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      applyTheme(!isDark);
    });
  });

  /* ── Language sync ────────────────────────────────────── */
  function getLanguage() {
    return (langSelectTop && langSelectTop.value) ||
           (langSelect && langSelect.value) || "english";
  }
  [langSelect, langSelectTop].forEach((sel) => {
    if (!sel) return;
    sel.addEventListener("change", () => {
      const v = sel.value;
      if (langSelect)    langSelect.value    = v;
      if (langSelectTop) langSelectTop.value = v;
    });
  });

  /* ── Mobile sidebar ───────────────────────────────────── */
  function openSidebar() {
    sidebar.classList.add("open");
    overlay.classList.add("active");
  }
  function closeSidebar() {
    sidebar.classList.remove("open");
    overlay.classList.remove("active");
  }
  if (openSidebarBtn)  openSidebarBtn.addEventListener("click",  openSidebar);
  if (closeSidebarBtn) closeSidebarBtn.addEventListener("click", closeSidebar);
  if (overlay)         overlay.addEventListener("click", closeSidebar);

  /* ── Auto-resize textarea ─────────────────────────────── */
  chatInput.addEventListener("input", () => {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + "px";
    const len = chatInput.value.length;
    charCount.textContent = `${len} / ${MAX_CHARS}`;
    charCount.style.color = len > MAX_CHARS * 0.9 ? "var(--cg-danger)" : "";
    sendBtn.disabled = len === 0 || len > MAX_CHARS;
  });

  chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!sendBtn.disabled) sendMessage();
    }
  });

  /* ── Time format ──────────────────────────────────────── */
  function nowTime() {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  /* ── Append user bubble ───────────────────────────────── */
  function appendUser(text) {
    const div = document.createElement("div");
    div.className = "cg-bubble cg-bubble-user";
    div.innerHTML = `
      <div class="cg-bubble-avatar"><i class="bi bi-person-fill"></i></div>
      <div>
        <div class="cg-bubble-content">${escapeHtml(text)}</div>
        <div class="cg-bubble-meta justify-content-end">
          <span>${nowTime()}</span>
        </div>
      </div>`;
    chatWindow.appendChild(div);
    scrollBottom();
  }

  /* ── Append bot bubble ────────────────────────────────── */
  function appendBot(text, sources) {
    const id = "bot-" + Date.now();
    const sourcesBtn = sources && sources.length
      ? `<button class="cg-meta-btn" onclick="showSources(${id}_src)">
           <i class="bi bi-file-earmark-text me-1"></i>${sources.length} source${sources.length > 1 ? "s" : ""}
         </button>` : "";

    const div = document.createElement("div");
    div.className = "cg-bubble cg-bubble-bot";
    div.id = id;
    div.innerHTML = `
      <div class="cg-bubble-avatar"><i class="bi bi-robot"></i></div>
      <div>
        <div class="cg-bubble-content">${formatBotText(text)}</div>
        <div class="cg-bubble-meta">
          <span>${nowTime()}</span>
          <button class="cg-meta-btn" onclick="copyText(this)" data-text="${escapeAttr(text)}">
            <i class="bi bi-clipboard me-1"></i>Copy
          </button>
          <button class="cg-meta-btn" onclick="speakText(this)" data-text="${escapeAttr(text)}">
            <i class="bi bi-volume-up me-1"></i>Speak
          </button>
          ${sourcesBtn}
        </div>
      </div>`;

    // Store sources on element for the modal
    if (sources) div._sources = sources;

    chatWindow.appendChild(div);
    scrollBottom();
  }

  /* ── Format bot response (markdown-lite) ─────────────── */
  function formatBotText(text) {
    let html = escapeHtml(text);
    // Bold **text**
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    // Bullet lines starting with - or •
    html = html.replace(/^[\-•]\s+(.+)$/gm, "<li>$1</li>");
    html = html.replace(/(<li>.*<\/li>)/gs, "<ul class='mb-1 ps-4'>$1</ul>");
    // Line breaks
    html = html.replace(/\n/g, "<br>");
    return html;
  }

  /* ── Elapsed timer shown in typing indicator ─────────── */
  let _timerInterval = null;

  function startTimer() {
    let secs = 0;
    const el = document.getElementById("typingTimer");
    if (el) el.textContent = "";
    _timerInterval = setInterval(() => {
      secs++;
      if (el) el.textContent = `${secs}s`;
    }, 1000);
  }

  function stopTimer() {
    clearInterval(_timerInterval);
    _timerInterval = null;
    const el = document.getElementById("typingTimer");
    if (el) el.textContent = "";
  }

  /* ── Send message ─────────────────────────────────────── */
  async function sendMessage() {
    const question = chatInput.value.trim();
    if (!question || isSending) return;

    isSending = true;
    sendBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';
    sendBtn.disabled = true;
    chatInput.value = "";
    chatInput.style.height = "auto";
    charCount.textContent = `0 / ${MAX_CHARS}`;

    appendUser(question);
    typingInd.classList.remove("d-none");
    startTimer();
    scrollBottom();

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, language: getLanguage() }),
      });

      stopTimer();
      typingInd.classList.add("d-none");

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        appendBot("⚠️ " + (err.error || "Something went wrong. Please try again."), []);
      } else {
        const data = await resp.json();
        appendBot(data.answer || "No response received.", data.sources || []);
        chatHistory.push({
          role: "bot", text: data.answer,
          sources: data.sources, timestamp: nowTime(),
        });
      }
    } catch (err) {
      stopTimer();
      typingInd.classList.add("d-none");
      appendBot("⚠️ Network error. Please check your connection and try again.", []);
    } finally {
      isSending = false;
      sendBtn.innerHTML = '<i class="bi bi-send-fill"></i>';
      sendBtn.disabled = false;
      chatInput.focus();
    }
  }

  sendBtn.addEventListener("click", sendMessage);

  /* ── Suggestion buttons ───────────────────────────────── */
  document.querySelectorAll("[data-question]").forEach((el) => {
    el.addEventListener("click", () => {
      const q = el.dataset.question;
      if (q) {
        chatInput.value = q;
        chatInput.dispatchEvent(new Event("input"));
        sendMessage();
        closeSidebar();
      }
    });
  });

  /* ── Sources modal ────────────────────────────────────── */
  window.showSources = function (sources) {
    // sources is attached on the closest .cg-bubble-bot element
    // We look for it via the button's parent bubble
    const body = document.getElementById("sourcesModalBody");
    if (!sources || !sources.length) {
      body.innerHTML = "<p class='text-muted'>No source information available.</p>";
    } else {
      body.innerHTML = sources.map((s) => `
        <div class="d-flex align-items-center gap-2 p-2 border rounded mb-2">
          <i class="bi bi-file-earmark-pdf text-danger fs-5"></i>
          <div>
            <div class="fw-semibold small">${escapeHtml(s.filename)}</div>
            ${s.category ? `<div class="text-muted" style="font-size:0.75rem">${escapeHtml(s.category)}</div>` : ""}
          </div>
        </div>`).join("");
    }
    new bootstrap.Modal(document.getElementById("sourcesModal")).show();
  };

  // Wire up meta buttons for sources using event delegation
  chatWindow.addEventListener("click", (e) => {
    const btn = e.target.closest(".cg-meta-btn");
    if (!btn) return;
    if (btn.querySelector(".bi-file-earmark-text")) {
      const bubble = btn.closest(".cg-bubble-bot");
      if (bubble && bubble._sources) showSources(bubble._sources);
    }
  });

  /* ── Copy to clipboard ────────────────────────────────── */
  window.copyText = function (btn) {
    const text = btn.dataset.text;
    navigator.clipboard.writeText(text).then(() => {
      const orig = btn.innerHTML;
      btn.innerHTML = '<i class="bi bi-check2 me-1"></i>Copied!';
      setTimeout(() => (btn.innerHTML = orig), 1800);
    });
  };

  /* ── Text-to-speech ───────────────────────────────────── */
  window.speakText = function (btn) {
    if (!window.speechSynthesis) return;
    const text = btn.dataset.text;
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text);
    utt.lang = "en-IN";
    window.speechSynthesis.speak(utt);
  };

  /* ── Voice input ──────────────────────────────────────── */
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (SpeechRecognition && voiceBtn) {
    recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = "en-IN";

    recognition.onresult = (e) => {
      const transcript = Array.from(e.results)
        .map((r) => r[0].transcript)
        .join("");
      chatInput.value = transcript;
      chatInput.dispatchEvent(new Event("input"));
    };

    recognition.onend = () => {
      isRecording = false;
      micIcon.className = "bi bi-mic";
      voiceBtn.classList.remove("cg-recording");
    };

    voiceBtn.addEventListener("click", () => {
      if (isRecording) {
        recognition.stop();
      } else {
        recognition.start();
        isRecording = true;
        micIcon.className = "bi bi-mic-fill text-danger";
        voiceBtn.classList.add("cg-recording");
      }
    });
  } else if (voiceBtn) {
    voiceBtn.title = "Voice input not supported in this browser";
    voiceBtn.disabled = true;
  }

  /* ── Clear history ────────────────────────────────────── */
  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      fetch("/api/clear-history", { method: "POST" });
      // Remove all bubbles except the welcome message
      const bubbles = chatWindow.querySelectorAll(".cg-bubble:not(#welcomeMsg)");
      bubbles.forEach((b) => b.remove());
      chatHistory = [];
    });
  }

  /* ── Download chat ────────────────────────────────────── */
  if (downloadBtn) {
    downloadBtn.addEventListener("click", () => {
      const lines = [];
      chatWindow.querySelectorAll(".cg-bubble").forEach((b) => {
        const isUser = b.classList.contains("cg-bubble-user");
        const content = b.querySelector(".cg-bubble-content");
        if (content) {
          lines.push((isUser ? "You: " : "CampusGuide: ") + content.innerText.trim());
          lines.push("");
        }
      });
      if (lines.length === 0) return;
      const blob = new Blob([lines.join("\n")], { type: "text/plain" });
      const a    = document.createElement("a");
      a.href     = URL.createObjectURL(blob);
      a.download = "CampusGuide-Chat-" + new Date().toISOString().slice(0, 10) + ".txt";
      a.click();
    });
  }

  /* ── Pre-fill from URL ────────────────────────────────── */
  const urlQ = new URLSearchParams(window.location.search).get("q");
  if (urlQ) {
    chatInput.value = urlQ;
    chatInput.dispatchEvent(new Event("input"));
    setTimeout(sendMessage, 400);
  }

  /* ── Scroll helper ────────────────────────────────────── */
  function scrollBottom() {
    requestAnimationFrame(() => {
      chatWindow.scrollTop = chatWindow.scrollHeight;
    });
  }

  /* ── Escape helpers ───────────────────────────────────── */
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function escapeAttr(str) {
    return String(str).replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
})();
