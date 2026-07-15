/**
 * main.js — Landing page interactions
 * Handles hero search, quick-chip navigation, and general utilities.
 */

(function () {
  "use strict";

  /* ── Hero search ────────────────────────────────────────── */
  const heroInput = document.getElementById("heroInput");
  const heroAskBtn = document.getElementById("heroAskBtn");

  function gotoChat(question) {
    if (!question.trim()) return;
    window.location.href = "/chat?q=" + encodeURIComponent(question.trim());
  }

  if (heroAskBtn) {
    heroAskBtn.addEventListener("click", () => gotoChat(heroInput.value));
  }

  if (heroInput) {
    heroInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") gotoChat(heroInput.value);
    });
  }

  /* ── Quick chips ────────────────────────────────────────── */
  document.querySelectorAll(".cg-chip[data-question]").forEach((chip) => {
    chip.addEventListener("click", () => gotoChat(chip.dataset.question));
  });

  /* ── Topic cards ────────────────────────────────────────── */
  document.querySelectorAll(".cg-topic-card[data-question]").forEach((card) => {
    card.addEventListener("click", () => gotoChat(card.dataset.question));
  });
})();
