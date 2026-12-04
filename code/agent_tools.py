"""LLM-powered agent tools for Ollama/OpenAI calls, vision extraction, and message parsing."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ai.llm_client import call_llm, call_ollama_chat, get_llm_config, is_ollama_available


def invoke_llm_tool(
    prompt: str,
    system_prompt: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    json_mode: bool = False,
) -> str:
    """General-purpose LLM calling tool (defaults to local Ollama with non-zero temperature)."""
    resp = call_llm(
        prompt=prompt,
        system_prompt=system_prompt,
        provider=provider,
        model=model,
        temperature=temperature,
        json_mode=json_mode,
    )
    return resp.content


def extract_receipt_amount(image_path: str | Path, *args: Any, **kwargs: Any) -> float | None:
    """Extract numerical total from receipt images using Ollama vision or configured LLM.

    When the LLM service is unreachable or dependencies are absent, returns None to
    preserve uncertainty without fabricating amounts or treating unknown amounts as zero.
    """
    path = Path(image_path)
    if not path.is_file():
        return None

    try:
        resp = call_llm(
            prompt=(
                "Extract the final numerical total amount from this receipt image. "
                "Return ONLY the plain numerical number (e.g. 1234.56), without currency symbols, "
                "commas, or extra words."
            ),
            image_path=path,
        )
        raw_text = resp.content.strip().replace(",", "")
        matches = re.findall(r"\d+(?:\.\d+)?", raw_text)
        if matches:
            return float(matches[0])
    except Exception:
        pass

    return None


def parse_financial_message(message_text: str) -> str:
    """Call Ollama/configured LLM to extract commitment/delay updates from chat messages."""
    try:
        prompt = (
            "Extract any financial commitment, cancellation, delay, salary change, or rent adjustment "
            "from the following message:\n\n"
            f"{message_text}\n\n"
            "Return a concise summary of the financial update."
        )
        resp = call_llm(prompt=prompt)
        if resp.content:
            return resp.content
    except Exception:
        pass

    return message_text.strip()


__all__ = [
    "invoke_llm_tool",
    "extract_receipt_amount",
    "parse_financial_message",
    "call_llm",
    "call_ollama_chat",
    "get_llm_config",
    "is_ollama_available",
]
