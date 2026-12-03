from __future__ import annotations

import time
from collections.abc import AsyncIterator

from google import genai
from google.genai import types

from app.config import settings
from app.providers.base import BaseLLMProvider, ProviderHealth


class GeminiLLMProvider(BaseLLMProvider):
    provider_name = "gemini"
    mode = "cloud"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_model
        self._client = genai.Client(api_key=self.api_key) if self.api_key else None

    def _to_contents(self, messages: list[dict[str, str]]) -> list[types.Content]:
        contents: list[types.Content] = []
        for msg in messages:
            role = "model" if msg.get("role") in ("assistant", "model", "parent") else "user"
            text = (msg.get("content") or "").strip()
            if text:
                contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
        return contents

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        system_prompt: str,
        temperature: float = 0.75,
    ) -> AsyncIterator[str]:
        if not self._client:
            raise RuntimeError("GEMINI_API_KEY is not configured")

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            max_output_tokens=400,
        )
        contents = self._to_contents(messages)
        stream = await self._client.aio.models.generate_content_stream(
            model=self.model,
            contents=contents,
            config=config,
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text

    async def generate_json(self, prompt: str, system_prompt: str = "") -> str:
        if not self._client:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        config = types.GenerateContentConfig(
            system_instruction=system_prompt or None,
            temperature=0.2,
            response_mime_type="application/json",
        )
        resp = await self._client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=config,
        )
        return resp.text or "{}"

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="llm",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า GEMINI_API_KEY",
            )
        t0 = time.perf_counter()
        try:
            assert self._client is not None
            await self._client.aio.models.get(model=self.model)
            return ProviderHealth(
                module="llm",
                provider=self.provider_name,
                mode="cloud",
                status="online",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=f"Gemini ({self.model}) พร้อมใช้งาน",
            )
        except Exception as exc:
            return ProviderHealth(
                module="llm",
                provider=self.provider_name,
                mode="cloud",
                status="degraded",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=str(exc)[:140],
            )
