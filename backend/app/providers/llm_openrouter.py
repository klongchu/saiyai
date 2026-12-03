from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator

import httpx

from app.config import settings
from app.providers.base import BaseLLMProvider, ProviderHealth
from app.utils.http_client import system_ssl_context


class OpenRouterLLMProvider(BaseLLMProvider):
    provider_name = "openrouter"
    mode = "cloud"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.model = model or settings.openrouter_model
        self.base_url = (base_url or settings.openrouter_base_url).rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title": settings.openrouter_app_name,
        }

    def _build_messages(
        self, messages: list[dict[str, str]], system_prompt: str
    ) -> list[dict[str, str]]:
        formatted: list[dict[str, str]] = []
        if system_prompt:
            formatted.append({"role": "system", "content": system_prompt})
        for msg in messages:
            role = "assistant" if msg.get("role") in ("assistant", "model", "parent") else "user"
            content = (msg.get("content") or "").strip()
            if content:
                formatted.append({"role": role, "content": content})
        return formatted

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        system_prompt: str,
        temperature: float = 0.75,
    ) -> AsyncIterator[str]:
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")

        payload = {
            "model": self.model,
            "stream": True,
            "temperature": temperature,
            "max_tokens": 400,
            "messages": self._build_messages(messages, system_prompt),
        }

        async with (
            httpx.AsyncClient(timeout=30.0, verify=system_ssl_context()) as client,
            client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            ) as resp,
        ):
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line.removeprefix("data:").strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                token = delta.get("content") or ""
                if token:
                    yield token

    async def generate_json(self, prompt: str, system_prompt: str = "") -> str:
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")

        payload = {
            "model": self.model,
            "stream": False,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt or "Output valid JSON only."},
                {"role": "user", "content": prompt},
            ],
        }

        async with httpx.AsyncClient(timeout=30.0, verify=system_ssl_context()) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            raw = (data.get("choices") or [{}])[0].get("message", {}).get("content", "{}")
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:].strip()
            return cleaned or "{}"

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="llm",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail=f"ยังไม่ได้ตั้งค่า OPENROUTER_API_KEY (model: {self.model})",
            )
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(
                    f"{self.base_url}/auth/key",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                resp.raise_for_status()
                return ProviderHealth(
                    module="llm",
                    provider=self.provider_name,
                    mode="cloud",
                    status="online",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                    detail=f"OpenRouter ({self.model}) พร้อมใช้งาน",
                )
        except Exception as exc:
            return ProviderHealth(
                module="llm",
                provider=self.provider_name,
                mode="cloud",
                status="degraded",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=f"{self.model}: {str(exc)[:110]}",
            )
