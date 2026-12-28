"""Zero-dependency free-tier LLM router (Gemini / Groq / OpenRouter / Ollama).

Uses Python's stdlib urllib so zero heavy SDK packages need to be installed.
Gracefully returns None when unconfigured or unavailable so the pipeline falls
back cleanly to deterministic heuristic mode.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def load_dotenv_if_present(env_path: str | Path = ".env") -> None:
    """Minimal .env loader (no python-dotenv required)."""
    path = Path(env_path)
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _extract_json_block(text: str) -> Any | None:
    """Parse JSON even if wrapped in markdown fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try locating the outermost JSON object or array
        for start_char, end_char in (("{", "}"), ("[", "]")):
            start = cleaned.find(start_char)
            end = cleaned.rfind(end_char)
            if start != -1 and end > start:
                try:
                    return json.loads(cleaned[start : end + 1])
                except json.JSONDecodeError:
                    continue
    return None


class FreeLLMClient:
    """Routes compact JSON prompts to whichever free provider is configured."""

    def __init__(self, provider: str | None = None, timeout: int = 60) -> None:
        self.timeout = timeout
        requested = (provider or os.getenv("LLM_PROVIDER", "auto")).strip().lower()
        self.provider = self._resolve_provider(requested)
        self.last_error: str | None = None

    def _resolve_provider(self, requested: str) -> str:
        if requested == "none":
            return "none"
        if requested in {"gemini", "groq", "openrouter", "ollama"}:
            if requested == "gemini" and os.getenv("GEMINI_API_KEY"):
                return "gemini"
            if requested == "groq" and os.getenv("GROQ_API_KEY"):
                return "groq"
            if requested == "openrouter" and os.getenv("OPENROUTER_API_KEY"):
                return "openrouter"
            if requested == "ollama":
                return "ollama"
            return "none"
        # auto mode checks free cloud keys first (0 MB RAM on Mac M3!)
        if os.getenv("GEMINI_API_KEY"):
            return "gemini"
        if os.getenv("GROQ_API_KEY"):
            return "groq"
        if os.getenv("OPENROUTER_API_KEY"):
            return "openrouter"
        return "none"

    @property
    def enabled(self) -> bool:
        return self.provider != "none"

    @property
    def mode_label(self) -> str:
        if not self.enabled:
            return "heuristic"
        return f"llm:{self.provider}"

    def generate_json(self, system_prompt: str, user_prompt: str) -> Any | None:
        """Send a single prompt expecting JSON back. Returns None on fallback."""
        self.last_error = None
        if not self.enabled:
            return None
        try:
            if self.provider == "gemini":
                text = self._call_gemini(system_prompt, user_prompt)
            elif self.provider == "groq":
                text = self._call_openai_compat(
                    url="https://api.groq.com/openai/v1/chat/completions",
                    api_key=os.environ["GROQ_API_KEY"],
                    model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                )
            elif self.provider == "openrouter":
                text = self._call_openai_compat(
                    url="https://openrouter.ai/api/v1/chat/completions",
                    api_key=os.environ["OPENROUTER_API_KEY"],
                    model=os.getenv(
                        "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"
                    ),
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    extra_headers={"HTTP-Referer": "https://github.com/karthikgowdaa17/signal-brief"},
                )
            elif self.provider == "ollama":
                text = self._call_ollama(system_prompt, user_prompt)
            else:
                return None

            parsed = _extract_json_block(text)
            if parsed is None:
                self.last_error = f"{self.provider} returned non-JSON response"
            return parsed
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:260]
                detail = f" — {body}"
            except Exception:
                pass
            self.last_error = f"{self.provider} HTTP {exc.code}: {exc.reason}{detail}"
            return None
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"{self.provider} error: {exc}"
            return None

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        req_headers = {"Content-Type": "application/json", "User-Agent": "PulseBrief/1.0"}
        if headers:
            req_headers.update(headers)
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> str:
        api_key = os.environ["GEMINI_API_KEY"].strip()
        preferred = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
        candidates = list(
            dict.fromkeys(
                [
                    preferred,
                    "gemini-3.5-flash-lite",
                    "gemini-3.8-flash",
                    "gemini-3.6-flash",
                    "gemini-3.1-flash-lite",
                    "gemini-2.5-flash-lite",
                ]
            )
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
            },
        }
        headers = {"x-goog-api-key": api_key}
        last_err: Exception | None = None
        for model in candidates:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            try:
                data = self._post_json(url, payload, headers=headers)
                # Cache working model so later calls in the same run skip 404s
                os.environ["GEMINI_MODEL"] = model
                return data["candidates"][0]["content"]["parts"][0]["text"]
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code == 404:
                    continue
                raise
        if last_err is not None:
            raise last_err
        raise RuntimeError("No Gemini model candidates available")

    def _call_openai_compat(
        self,
        url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        extra_headers: dict[str, str] | None = None,
    ) -> str:
        headers = {"Authorization": f"Bearer {api_key}"}
        if extra_headers:
            headers.update(extra_headers)
        payload = {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        data = self._post_json(url, payload, headers=headers)
        return data["choices"][0]["message"]["content"]

    def _call_ollama(self, system_prompt: str, user_prompt: str) -> str:
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        model = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
        payload = {
            "model": model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        data = self._post_json(f"{host}/api/chat", payload)
        return data["message"]["content"]
