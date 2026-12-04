"""Unified LLM calling tool supporting local Ollama and OpenAI-compatible APIs.

Provides a lightweight, zero-required-external-dependency client (using Python's
standard library ``urllib.request`` for Ollama's REST API) alongside optional
OpenAI support. Designed for non-deterministic LLM reasoning (temperature > 0)
with automatic token usage tracking via ``UsageTracker``.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tracker import UsageTracker


DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OLLAMA_VISION_MODEL = "llava"
DEFAULT_TEMPERATURE = 0.3


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response from an LLM provider."""

    content: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def get_llm_config() -> dict[str, Any]:
    """Read active LLM configuration from environment variables."""
    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    ollama_url = os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL).rstrip("/")
    ollama_model = os.getenv("OLLAMA_MODEL", os.getenv("LLM_MODEL", DEFAULT_OLLAMA_MODEL))
    ollama_vision_model = os.getenv("OLLAMA_VISION_MODEL", DEFAULT_OLLAMA_VISION_MODEL)
    openai_key = os.getenv("OPENAI_API_KEY", "")
    openai_model = os.getenv("EXTRACTION_MODEL", os.getenv("LLM_MODEL", "gpt-4o-mini"))
    try:
        temperature = float(os.getenv("LLM_TEMPERATURE", str(DEFAULT_TEMPERATURE)))
    except ValueError:
        temperature = DEFAULT_TEMPERATURE

    return {
        "provider": provider,
        "ollama_url": ollama_url,
        "ollama_model": ollama_model,
        "ollama_vision_model": ollama_vision_model,
        "openai_key_set": bool(openai_key),
        "openai_model": openai_model,
        "temperature": temperature,
    }


def is_ollama_available(base_url: str | None = None, timeout: float = 1.5) -> bool:
    """Return True if a local or remote Ollama server responds to /api/tags."""
    url = (base_url or os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL)).rstrip("/")
    req = urllib.request.Request(f"{url}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def list_ollama_models(base_url: str | None = None, timeout: float = 2.0) -> list[str]:
    """List model names currently available in the Ollama server."""
    url = (base_url or os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL)).rstrip("/")
    req = urllib.request.Request(f"{url}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return [m["name"] for m in data.get("models", []) if "name" in m]
    except Exception:
        return []


def _encode_image_b64(image_path: Path | str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def call_ollama_chat(
    *,
    prompt: str,
    system_prompt: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    temperature: float | None = None,
    json_mode: bool = False,
    image_path: Path | str | None = None,
    timeout: float = 60.0,
) -> LLMResponse:
    """Call Ollama's /api/chat endpoint and record token usage."""
    cfg = get_llm_config()
    url = (base_url or cfg["ollama_url"]).rstrip("/")
    if model is None:
        model = cfg["ollama_vision_model"] if image_path is not None else cfg["ollama_model"]
    temp = cfg["temperature"] if temperature is None else temperature

    messages: list[dict[str, Any]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})

    user_msg: dict[str, Any] = {"role": "user", "content": prompt}
    if image_path is not None:
        user_msg["images"] = [_encode_image_b64(image_path)]
    messages.append(user_msg)

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temp,
        },
    }
    if json_mode:
        payload["format"] = "json"

    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    content = str(data.get("message", {}).get("content", "")).strip()
    input_tokens = int(data.get("prompt_eval_count", 0) or 0)
    output_tokens = int(data.get("eval_count", 0) or 0)

    tracker = UsageTracker.get_instance()
    tracker.set_provider("Ollama", model)
    tracker.record_call(input_tokens=input_tokens, output_tokens=output_tokens)

    return LLMResponse(
        content=content,
        provider="ollama",
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def call_openai_chat(
    *,
    prompt: str,
    system_prompt: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    image_path: Path | str | None = None,
) -> LLMResponse:
    """Call OpenAI via LangChain when OPENAI_API_KEY and langchain_openai are present."""
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    cfg = get_llm_config()
    model_name = model or cfg["openai_model"]
    temp = cfg["temperature"] if temperature is None else temperature

    llm = ChatOpenAI(model=model_name, temperature=temp)
    msgs: list[Any] = []
    if system_prompt:
        msgs.append(SystemMessage(content=system_prompt))

    if image_path is not None:
        p = Path(image_path)
        ext = p.suffix.lstrip(".").lower()
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
        b64 = _encode_image_b64(p)
        msgs.append(
            HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ]
            )
        )
    else:
        msgs.append(HumanMessage(content=prompt))

    response = llm.invoke(msgs)
    in_tok = out_tok = 0
    if hasattr(response, "usage_metadata") and response.usage_metadata:
        in_tok = int(response.usage_metadata.get("input_tokens", 0) or 0)
        out_tok = int(response.usage_metadata.get("output_tokens", 0) or 0)
    elif hasattr(response, "response_metadata") and "token_usage" in response.response_metadata:
        usage = response.response_metadata["token_usage"]
        in_tok = int(usage.get("prompt_tokens", 0) or 0)
        out_tok = int(usage.get("completion_tokens", 0) or 0)

    tracker = UsageTracker.get_instance()
    tracker.set_provider("OpenAI", model_name)
    tracker.record_call(input_tokens=in_tok, output_tokens=out_tok)

    return LLMResponse(
        content=str(response.content).strip(),
        provider="openai",
        model=model_name,
        input_tokens=in_tok,
        output_tokens=out_tok,
    )


def call_llm(
    *,
    prompt: str,
    system_prompt: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    json_mode: bool = False,
    image_path: Path | str | None = None,
    timeout: float = 60.0,
) -> LLMResponse:
    """Route an LLM call to Ollama (default) or OpenAI based on configuration.

    When ``provider`` (or ``LLM_PROVIDER``) is ``"auto"``, tries Ollama first if
    reachable, then falls back to OpenAI if ``OPENAI_API_KEY`` is set.
    """
    cfg = get_llm_config()
    selected = (provider or cfg["provider"]).strip().lower()

    if selected == "ollama":
        return call_ollama_chat(
            prompt=prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            json_mode=json_mode,
            image_path=image_path,
            timeout=timeout,
        )

    if selected == "openai":
        return call_openai_chat(
            prompt=prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            image_path=image_path,
        )

    if selected == "auto":
        if is_ollama_available(cfg["ollama_url"]):
            return call_ollama_chat(
                prompt=prompt,
                system_prompt=system_prompt,
                model=model,
                temperature=temperature,
                json_mode=json_mode,
                image_path=image_path,
                timeout=timeout,
            )
        if cfg["openai_key_set"]:
            return call_openai_chat(
                prompt=prompt,
                system_prompt=system_prompt,
                model=model,
                temperature=temperature,
                image_path=image_path,
            )
        raise RuntimeError("No LLM provider available: Ollama is unreachable and OPENAI_API_KEY is not set.")

    raise ValueError(f"Unsupported LLM_PROVIDER: {selected!r}")
