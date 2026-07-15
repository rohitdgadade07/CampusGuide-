"""
utils/ai_client.py — Groq AI Integration
==========================================
Uses Groq's ultra-fast inference API with LLaMA 3 model.
Free tier: 14,400 requests/day, no credit card needed.
"""

import logging
from groq import Groq
from typing import List, Dict, Any

from config import (
    GROQ_CONFIG,
    RESPONSE_CONFIG,
    ASSISTANT_CONFIG,
    SAFETY_RULES,
    SYSTEM_PROMPT_TEMPLATE,
)

logger = logging.getLogger(__name__)

_LANGUAGE_INSTRUCTIONS = {
    "english": "Respond in English.",
    "hindi":   "Respond in Hindi (हिन्दी). Use Devanagari script.",
    "marathi": "Respond in Marathi (मराठी). Use Devanagari script.",
}


class AIClient:
    """Groq-powered RAG response generator."""

    def __init__(self):
        self._client: Groq = None

    def _get_client(self) -> Groq:
        if self._client is None:
            api_key = GROQ_CONFIG["api_key"]
            if not api_key:
                raise ValueError("GROQ_API_KEY must be set in the .env file.")
            self._client = Groq(api_key=api_key)
            logger.info(f"Groq client ready — model: {GROQ_CONFIG['model_name']}")
        return self._client

    # ----------------------------------------------------------
    # Public API
    # ----------------------------------------------------------

    def generate_response(
        self,
        question: str,
        context_chunks: List[Dict[str, Any]],
        language: str = "english",
    ) -> str:
        """
        Build the RAG prompt and call Groq to generate an answer.

        Args:
            question:       Student's question.
            context_chunks: Top-K chunks from ChromaDB.
            language:       "english" | "hindi" | "marathi"

        Returns:
            Generated answer string.
        """
        # Build context block
        if context_chunks:
            parts = []
            for i, chunk in enumerate(context_chunks, 1):
                src = chunk["metadata"].get("source", "document")
                cat = chunk["metadata"].get("category", "")
                header = f"[Source {i}: {src}" + (f" — {cat}" if cat else "") + "]"
                parts.append(f"{header}\n{chunk['text']}")
            context = "\n\n---\n\n".join(parts)
        else:
            context = "No relevant documents found in the knowledge base."

        rules_text = "\n".join(f"- {r}" for r in SAFETY_RULES)
        lang_key   = language.lower() if language.lower() in _LANGUAGE_INSTRUCTIONS else "english"
        lang_instr = _LANGUAGE_INSTRUCTIONS[lang_key]

        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            assistant_name = ASSISTANT_CONFIG["assistant_name"],
            college_name   = ASSISTANT_CONFIG["college_name"],
            rules          = rules_text,
            tone           = RESPONSE_CONFIG["tone"],
            style          = RESPONSE_CONFIG["style"],
            language       = lang_instr,
            context        = context,
        )

        try:
            client = self._get_client()
            completion = client.chat.completions.create(
                model    = GROQ_CONFIG["model_name"],
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": question},
                ],
                max_tokens  = RESPONSE_CONFIG["max_tokens"],
                temperature = RESPONSE_CONFIG["temperature"],
            )
            answer = completion.choices[0].message.content.strip()
            if not answer:
                answer = "I couldn't find this information in the college documents."
            logger.info(f"Groq response ({len(answer)} chars) for: {question[:60]}")
            return answer

        except Exception as exc:
            logger.error(f"Groq generation error: {exc}")
            return (
                "I'm sorry, I encountered an error while processing your question. "
                "Please try again in a moment."
            )

    def test_connection(self) -> Dict[str, Any]:
        """Ping Groq with a simple prompt to verify the API key."""
        try:
            client = self._get_client()
            resp = client.chat.completions.create(
                model    = GROQ_CONFIG["model_name"],
                messages = [{"role": "user", "content": "Say OK in one word."}],
                max_tokens = 5,
            )
            return {"status": "ok", "response": resp.choices[0].message.content.strip()}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}
