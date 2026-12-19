
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger("rosterflow.ai.provider")


def _call_openai(
    prompt: str,
    timeout_seconds: float,
) -> str:
    """Generate an explanation using OpenAI."""

    api_key = settings.OPENAI_API_KEY
    if not api_key:
        raise RuntimeError("OpenAI API key is not configured")

    with httpx.Client(timeout=timeout_seconds) as client:
        response = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.OPENAI_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a RosterFlow operations assistant. "
                            "Only state facts provided in the prompt. "
                            "Never invent employee, roster, or coverage data."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 250,
            },
        )

        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]

        if not content or not content.strip():
            raise ValueError("OpenAI returned an empty response")

        return content.strip()


def _call_gemini(
    prompt: str,
    timeout_seconds: float,
) -> str:
    """Generate an explanation using Google Gemini."""

    api_key = settings.GEMINI_API_KEY
    if not api_key:
        raise RuntimeError("Gemini API key is not configured")

    model = settings.GEMINI_MODEL

    url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        f"models/{model}:generateContent"
    )

    with httpx.Client(timeout=timeout_seconds) as client:
        response = client.post(
            url,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            },
            json={
                "systemInstruction": {
                    "parts": [
                        {
                            "text": (
                                "You are a RosterFlow operations assistant. "
                                "Only state facts provided in the prompt. "
                                "Never invent employee, roster, or coverage data."
                            )
                        }
                    ]
                },
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": prompt}],
                    }
                ],
                "generationConfig": {
                    "temperature": 0.2,
                    "maxOutputTokens": 250,
                },
            },
        )

        response.raise_for_status()
        data = response.json()

        content = (
            data["candidates"][0]["content"]["parts"][0]["text"]
        )

        if not content or not content.strip():
            raise ValueError("Gemini returned an empty response")

        return content.strip()


def generate_llm_explanation(
    prompt: str,
    fallback_text: str,
    timeout_seconds: float = 8.0,
) -> tuple[str, bool]:
    """
    Try the configured primary LLM, then the secondary LLM.

    Returns:
        (generated_text, used_llm)

    If both providers fail or are unavailable, returns deterministic fallback.
    API keys are never exposed in logs or responses.
    """

    providers = {
        "openai": _call_openai,
        "gemini": _call_gemini,
    }

    primary = settings.AI_PRIMARY_PROVIDER.strip().lower()

    if primary not in providers:
        logger.warning(
            "Invalid AI_PRIMARY_PROVIDER '%s'; defaulting to OpenAI.",
            primary,
        )
        primary = "openai"

    secondary = "gemini" if primary == "openai" else "openai"

    for provider_name in (primary, secondary):
        try:
            result = providers[provider_name](prompt, timeout_seconds)

            logger.info(
                "AI explanation generated successfully using %s.",
                provider_name,
            )

            return result, True

        except Exception as exc:
            logger.warning(
                "%s provider unavailable (%s).",
                provider_name,
                type(exc).__name__,
            )

    logger.warning(
        "All AI providers unavailable; using deterministic fallback."
    )

    return fallback_text, False
