"""
utils/watsonx_client.py — IBM Watsonx.ai / Granite Integration
===============================================================
Uses direct REST API calls with IAM token authentication.
This avoids the deprecated user-profile endpoint that the SDK
calls internally (which fails for some IBM Lite accounts).
"""

import logging
import requests
from typing import List, Dict, Any

from config import (
    WATSONX_CONFIG,
    RESPONSE_CONFIG,
    ASSISTANT_CONFIG,
    SAFETY_RULES,
    SYSTEM_PROMPT_TEMPLATE,
)

logger = logging.getLogger(__name__)

# Language instruction appended to the system prompt
_LANGUAGE_INSTRUCTIONS = {
    "english": "Respond in English.",
    "hindi": "Respond in Hindi (हिन्दी). Use Devanagari script.",
    "marathi": "Respond in Marathi (मराठी). Use Devanagari script.",
}

IAM_TOKEN_URL = "https://iam.cloud.ibm.com/identity/token"


class WatsonxClient:
    """Direct REST wrapper for IBM Watsonx.ai text generation."""

    def __init__(self):
        self._iam_token: str = None

    # ----------------------------------------------------------
    # IAM token (cached, re-fetched on expiry)
    # ----------------------------------------------------------

    def _get_iam_token(self) -> str:
        """Exchange the IBM API key for a short-lived IAM Bearer token."""
        api_key = WATSONX_CONFIG["api_key"]
        if not api_key:
            raise ValueError("IBM_API_KEY must be set in the .env file.")

        resp = requests.post(
            IAM_TOKEN_URL,
            data={
                "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                "apikey": api_key,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        resp.raise_for_status()
        token = resp.json().get("access_token", "")
        if not token:
            raise ValueError("IAM token response did not contain access_token.")
        logger.info("IAM token obtained successfully.")
        return token

    def _get_token(self) -> str:
        """Return a cached token or fetch a new one."""
        if not self._iam_token:
            self._iam_token = self._get_iam_token()
        return self._iam_token

    def _reset_token(self):
        """Force a fresh token on the next call (called on 401 responses)."""
        self._iam_token = None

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
        Build the RAG prompt and call IBM Granite to generate a response.

        Args:
            question:       The student's question.
            context_chunks: Chunks retrieved from ChromaDB.
            language:       One of "english", "hindi", "marathi".

        Returns:
            The model's text response.
        """
        project_id = WATSONX_CONFIG["project_id"]
        model_name = WATSONX_CONFIG["model_name"]
        url = WATSONX_CONFIG["url"]

        if not project_id:
            raise ValueError("PROJECT_ID must be set in the .env file.")

        # Build context block from retrieved chunks
        if context_chunks:
            context_parts = []
            for i, chunk in enumerate(context_chunks, 1):
                src = chunk["metadata"].get("source", "document")
                cat = chunk["metadata"].get("category", "")
                header = f"[Source {i}: {src}" + (f" — {cat}" if cat else "") + "]"
                context_parts.append(f"{header}\n{chunk['text']}")
            context = "\n\n---\n\n".join(context_parts)
        else:
            context = "No relevant documents found in the knowledge base."

        # Build safety rules
        rules_text = "\n".join(f"- {r}" for r in SAFETY_RULES)

        # Language instruction
        lang_key = language.lower() if language.lower() in _LANGUAGE_INSTRUCTIONS else "english"
        lang_instruction = _LANGUAGE_INSTRUCTIONS[lang_key]

        # Fill system prompt
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            assistant_name=ASSISTANT_CONFIG["assistant_name"],
            college_name=ASSISTANT_CONFIG["college_name"],
            rules=rules_text,
            tone=RESPONSE_CONFIG["tone"],
            style=RESPONSE_CONFIG["style"],
            language=lang_instruction,
            context=context,
        )

        full_prompt = (
            f"{system_prompt}\n\n"
            f"Student Question: {question}\n\n"
            f"Answer:"
        )

        payload = {
            "model_id": model_name,
            "input": full_prompt,
            "parameters": {
                "max_new_tokens": RESPONSE_CONFIG["max_tokens"],
                "temperature": RESPONSE_CONFIG["temperature"],
                "repetition_penalty": 1.1,
                "stop_sequences": ["Student Question:"],
            },
            "project_id": project_id,
        }

        endpoint = f"{url}/ml/v1/text/generation?version=2023-05-29"

        # Retry once on 401 (token expired)
        for attempt in range(2):
            try:
                token = self._get_token()
                resp = requests.post(
                    endpoint,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    timeout=120,
                )

                if resp.status_code == 401 and attempt == 0:
                    logger.warning("Token expired — refreshing and retrying…")
                    self._reset_token()
                    continue

                resp.raise_for_status()
                data = resp.json()
                answer = (
                    data.get("results", [{}])[0]
                    .get("generated_text", "")
                    .strip()
                )

                if not answer:
                    answer = "I couldn't find this information in the college documents."

                logger.info(f"Generated response ({len(answer)} chars) for: {question[:60]}")
                return answer

            except requests.exceptions.HTTPError as exc:
                logger.error(f"Watsonx HTTP error: {exc} | Response: {exc.response.text[:300]}")
                if attempt == 0:
                    self._reset_token()
                    continue
                return (
                    "I'm sorry, I encountered an error while processing your question. "
                    "Please try again in a moment."
                )
            except Exception as exc:
                logger.error(f"Watsonx generation error: {exc}")
                return (
                    "I'm sorry, I encountered an error while processing your question. "
                    "Please try again in a moment."
                )

        return "I couldn't find this information in the college documents."

    def test_connection(self) -> Dict[str, Any]:
        """Verify credentials and model connectivity with a simple probe."""
        try:
            # First verify the API key gives a valid IAM token
            self._reset_token()
            token = self._get_token()

            # Then make a minimal generation call
            project_id = WATSONX_CONFIG["project_id"]
            model_name = WATSONX_CONFIG["model_name"]
            url = WATSONX_CONFIG["url"]
            endpoint = f"{url}/ml/v1/text/generation?version=2023-05-29"

            resp = requests.post(
                endpoint,
                json={
                    "model_id": model_name,
                    "input": "Say OK.",
                    "parameters": {"max_new_tokens": 5},
                    "project_id": project_id,
                },
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                timeout=30,
            )
            resp.raise_for_status()
            result = resp.json().get("results", [{}])[0].get("generated_text", "").strip()
            return {"status": "ok", "response": result}

        except requests.exceptions.HTTPError as exc:
            return {"status": "error", "message": f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}
