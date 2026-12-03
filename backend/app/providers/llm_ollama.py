from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator

import httpx

from app.config import settings
from app.providers.base import BaseLLMProvider, ProviderHealth


class OllamaLLMProvider(BaseLLMProvider):
    provider_name = "ollama"
    mode = "local"

    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        system_prompt: str,
        temperature: float = 0.75,
    ) -> AsyncIterator[str]:
        payload = {
            "model": self.model,
            "stream": True,
            "options": {"temperature": temperature},
            "messages": [{"role": "system", "content": system_prompt}] + [
                {
                    "role": "assistant"
                    if m.get("role") in ("assistant", "model", "parent")
                    else "user",
                    "content": m.get("content", ""),
                }
                for m in messages
            ],
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    token = data.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if data.get("done"):
                        break

    async def generate_json(self, prompt: str, system_prompt: str = "") -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2},
            "messages": [
                {"role": "system", "content": system_prompt or "Output valid JSON only."},
                {"role": "user", "content": prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json().get("message", {}).get("content", "{}")

    async def health_check(self) -> ProviderHealth:
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return ProviderHealth(
                    module="llm",
                    provider=self.provider_name,
                    mode="local",
                    status="online",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                    detail=f"Ollama Online ({len(models)} models)",
                )
        except Exception as exc:
            return ProviderHealth(
                module="llm",
                provider=self.provider_name,
                mode="local",
                status="offline",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=f"เชื่อมต่อ Ollama ไม่ได้: {str(exc)[:100]}",
            )
