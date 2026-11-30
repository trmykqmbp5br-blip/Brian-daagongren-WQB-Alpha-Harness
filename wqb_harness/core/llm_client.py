"""Task 1: Pluggable LLM Client Abstraction (Instant / Reasoning Dual Profiles + Mock).

Supports:
  - ``openai_compatible`` (OpenAI / OpenAI-compatible HTTP endpoints)
  - ``gemini`` (Google Generative Language REST API with explicit ``thinkingBudget`` control)
  - ``antigravity_cli`` (``agy`` subprocess forced with ``--print --print-timeout=0s --disable-slash-commands``)
  - ``mock`` (deterministic offline client for unit tests and ``--dry-run``)

No API keys are ever hardcoded; all secrets are resolved exclusively from environment variables.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from abc import ABC, abstractmethod
from typing import Any, Callable, TypeVar

import requests
from pydantic import BaseModel, ValidationError

from wqb_harness.core.config import load_settings

T = TypeVar("T", bound=BaseModel)

_PROFILE_MODEL_ENV_MAP: dict[str, str] = {
    "bare_signal_instant": "WQB_LLM_INSTANT_MODEL",
    "review_reasoning": "WQB_LLM_REVIEW_MODEL",
}


class LLMConfigError(RuntimeError):
    """Raised when required LLM configuration or credentials are missing."""


class LLMOutputValidationError(RuntimeError):
    """Raised when LLM output fails JSON parsing or Pydantic validation after max retries."""


def extract_json_text(raw_text: str) -> str:
    """Extract raw JSON object/array string from LLM output, stripping markdown code fences if present."""
    text = raw_text.strip()
    if not text:
        raise ValueError("Empty LLM response")

    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, flags=re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        return text[first_brace : last_brace + 1].strip()

    return text


class BaseLLMClient(ABC):
    """Abstract base LLM client providing profile resolution and structured JSON validation + retries."""

    def __init__(
        self,
        *,
        config: dict[str, Any] | None = None,
        config_path: str | None = None,
    ) -> None:
        full_cfg = config if config is not None else load_settings(config_path)
        self.llm_cfg: dict[str, Any] = dict(full_cfg.get("llm", full_cfg))
        self.timeout_seconds: float = float(self.llm_cfg.get("timeout_seconds", 120))
        self.max_retries: int = int(self.llm_cfg.get("max_retries", 2))
        self.call_history: list[dict[str, Any]] = []

    def resolve_profile(self, profile_name: str) -> dict[str, Any]:
        """Resolve LLM profile settings with environment variable overrides and Instant/Reasoning guardrails."""
        profiles = self.llm_cfg.get("profiles", {})
        if profile_name not in profiles:
            raise LLMConfigError(
                f"Unknown LLM profile '{profile_name}'. Configured profiles: {sorted(profiles.keys())}"
            )
        profile = dict(profiles[profile_name])

        env_model_key = _PROFILE_MODEL_ENV_MAP.get(profile_name)
        if env_model_key:
            override_model = os.environ.get(env_model_key, "").strip()
            if override_model:
                profile["model"] = override_model

        # Hard architectural invariant: bare_signal_instant MUST disable thinking/reasoning
        if profile_name == "bare_signal_instant":
            profile["enable_thinking"] = False
            profile["thinking_budget"] = 0
            profile["reasoning_effort"] = "none"
        elif profile_name == "review_reasoning":
            profile["enable_thinking"] = True
            if int(profile.get("thinking_budget", 0)) <= 0:
                profile["thinking_budget"] = 4096
            if str(profile.get("reasoning_effort", "none")).lower() == "none":
                profile["reasoning_effort"] = "medium"

        return profile

    @abstractmethod
    def _invoke_raw(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> str:
        """Send prompt to underlying provider and return raw text response."""

    def generate_structured(
        self,
        profile_name: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        """Invoke LLM with profile guardrails, parse JSON into ``response_model``, and retry on errors."""
        profile = self.resolve_profile(profile_name)
        current_user_prompt = user_prompt
        last_error: Exception | None = None
        total_attempts = 1 + max(0, self.max_retries)

        for attempt in range(1, total_attempts + 1):
            raw_text = self._invoke_raw(profile, system_prompt, current_user_prompt, response_model)
            self.call_history.append(
                {
                    "profile_name": profile_name,
                    "profile": dict(profile),
                    "attempt": attempt,
                    "system_prompt": system_prompt,
                    "user_prompt": current_user_prompt,
                    "response_model": response_model.__name__,
                }
            )
            try:
                json_text = extract_json_text(raw_text)
                parsed_obj = json.loads(json_text)
                return response_model.model_validate(parsed_obj)
            except (ValueError, json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                if attempt < total_attempts:
                    current_user_prompt = (
                        f"{user_prompt}\n\n"
                        f"[VALIDATION RETRY {attempt}/{self.max_retries}] Your previous response failed "
                        f"JSON/schema validation with error:\n{exc}\n"
                        "Please return ONLY strictly valid JSON matching the requested schema."
                    )

        raise LLMOutputValidationError(
            f"LLM structured output for '{response_model.__name__}' failed after {total_attempts} attempts: "
            f"{last_error}"
        )


class OpenAICompatibleLLMClient(BaseLLMClient):
    """OpenAI / OpenAI-compatible Chat Completions REST adapter."""

    def __init__(
        self,
        *,
        config: dict[str, Any] | None = None,
        config_path: str | None = None,
        http_session: Any | None = None,
    ) -> None:
        super().__init__(config=config, config_path=config_path)
        self._http = http_session or requests.Session()

    def build_request_payload(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": str(profile["model"]),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        enable_thinking = bool(profile.get("enable_thinking", False))
        if not enable_thinking:
            payload["reasoning_effort"] = "none"
            payload["temperature"] = float(profile.get("temperature", 0.7))
        else:
            payload["reasoning_effort"] = str(profile.get("reasoning_effort", "medium"))
            if profile.get("temperature") is not None:
                payload["temperature"] = float(profile["temperature"])
        return payload

    def _invoke_raw(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> str:
        api_key_env = str(self.llm_cfg.get("api_key_env", "WQB_LLM_API_KEY"))
        base_url_env = str(self.llm_cfg.get("base_url_env", "WQB_LLM_BASE_URL"))
        api_key = os.environ.get(api_key_env, "").strip()
        if not api_key:
            raise LLMConfigError(
                f"Missing LLM API key in environment variable '{api_key_env}'."
            )
        base_url = os.environ.get(base_url_env, "").strip() or "https://api.openai.com/v1"
        endpoint = base_url.rstrip("/") + "/chat/completions"

        payload = self.build_request_payload(profile, system_prompt, user_prompt)
        resp = self._http.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"])


class GeminiLLMClient(BaseLLMClient):
    """Google Gemini REST API adapter with explicit ``thinkingConfig.thinkingBudget`` control."""

    def __init__(
        self,
        *,
        config: dict[str, Any] | None = None,
        config_path: str | None = None,
        http_session: Any | None = None,
    ) -> None:
        super().__init__(config=config, config_path=config_path)
        self._http = http_session or requests.Session()

    def build_request_payload(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        enable_thinking = bool(profile.get("enable_thinking", False))
        thinking_budget = 0 if not enable_thinking else int(profile.get("thinking_budget", 4096))
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": float(profile.get("temperature", 0.2 if enable_thinking else 0.7)),
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingBudget": thinking_budget},
            },
        }

    def _invoke_raw(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> str:
        api_key_env = str(self.llm_cfg.get("api_key_env", "WQB_LLM_API_KEY"))
        api_key = os.environ.get(api_key_env, "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise LLMConfigError(
                f"Missing Gemini API key in environment variable '{api_key_env}' or 'GEMINI_API_KEY'."
            )
        model = str(profile["model"])
        base_url = (
            os.environ.get(str(self.llm_cfg.get("base_url_env", "WQB_LLM_BASE_URL")), "").strip()
            or "https://generativelanguage.googleapis.com/v1beta"
        )
        endpoint = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        payload = self.build_request_payload(profile, system_prompt, user_prompt)
        resp = self._http.post(
            endpoint,
            params={"key": api_key},
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=self.timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        # Skip thought parts if returned; concatenate text parts
        text_parts = [str(p.get("text", "")) for p in parts if not p.get("thought")]
        return "".join(text_parts)


class AntigravityCLILLMClient(BaseLLMClient):
    """Subprocess adapter invoking ``agy`` with mandatory ``--disable-slash-commands`` safety flags."""

    def __init__(
        self,
        *,
        config: dict[str, Any] | None = None,
        config_path: str | None = None,
        runner: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__(config=config, config_path=config_path)
        self.cli_command = str(self.llm_cfg.get("cli_command", "agy"))
        self._runner = runner or subprocess.run

    def build_cli_command(self, profile: dict[str, Any], prompt_text: str) -> list[str]:
        """Construct the ``agy`` CLI invocation, strictly enforcing non-interactive & no-slash flags."""
        cmd = [
            self.cli_command,
            "--print",
            "--print-timeout=0s",
            "--disable-slash-commands",
        ]
        if profile.get("model"):
            cmd.extend(["--model", str(profile["model"])])
        cmd.append(prompt_text)
        return cmd

    def _invoke_raw(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> str:
        combined_prompt = f"[SYSTEM]\n{system_prompt}\n\n[USER]\n{user_prompt}"
        cmd = self.build_cli_command(profile, combined_prompt)
        proc = self._runner(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=self.timeout_seconds,
            check=False,
        )
        if getattr(proc, "returncode", 1) != 0:
            stderr = getattr(proc, "stderr", "")
            raise RuntimeError(f"Antigravity CLI exited with code {proc.returncode}: {stderr}")
        return str(getattr(proc, "stdout", ""))


class MockLLMClient(BaseLLMClient):
    """Deterministic offline LLM client for unit tests and ``--dry-run`` end-to-end verification."""

    def __init__(
        self,
        responses: list[str | dict[str, Any] | BaseModel] | None = None,
        *,
        handler: Callable[[str, str, str, type[BaseModel]], str | dict[str, Any] | BaseModel] | None = None,
        config: dict[str, Any] | None = None,
        config_path: str | None = None,
    ) -> None:
        super().__init__(config=config, config_path=config_path)
        self._queue: list[str | dict[str, Any] | BaseModel] = list(responses or [])
        self._handler = handler
        self._last_profile_name: str = ""

    def generate_structured(
        self,
        profile_name: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        self._last_profile_name = profile_name
        return super().generate_structured(profile_name, system_prompt, user_prompt, response_model)

    def _invoke_raw(
        self,
        profile: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
        response_model: type[BaseModel],
    ) -> str:
        if self._handler is not None:
            item = self._handler(self._last_profile_name, system_prompt, user_prompt, response_model)
        elif self._queue:
            item = self._queue.pop(0)
        else:
            raise RuntimeError("MockLLMClient has no remaining queued responses and no handler configured")

        if isinstance(item, BaseModel):
            return item.model_dump_json()
        if isinstance(item, dict):
            return json.dumps(item, ensure_ascii=False)
        return str(item)


def create_llm_client(
    cfg: dict[str, Any] | None = None,
    *,
    provider_override: str | None = None,
    mock_responses: list[str | dict[str, Any] | BaseModel] | None = None,
    mock_handler: Callable[..., Any] | None = None,
) -> BaseLLMClient:
    """Instantiate the configured LLM client provider."""
    full_cfg = cfg if cfg is not None else load_settings()
    provider = (provider_override or full_cfg.get("llm", {}).get("provider", "openai_compatible")).strip().lower()

    if provider == "mock":
        return MockLLMClient(responses=mock_responses, handler=mock_handler, config=full_cfg)
    if provider == "openai_compatible":
        return OpenAICompatibleLLMClient(config=full_cfg)
    if provider == "gemini":
        return GeminiLLMClient(config=full_cfg)
    if provider == "antigravity_cli":
        return AntigravityCLILLMClient(config=full_cfg)
    raise LLMConfigError(f"Unsupported LLM provider: '{provider}'")
