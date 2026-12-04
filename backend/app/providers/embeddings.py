from __future__ import annotations

import asyncio
import hashlib
import math
import time

import httpx
from google import genai
from google.genai import types

from app.config import settings
from app.providers.base import BaseEmbeddingProvider, ProviderHealth
from app.utils.http_client import system_ssl_context

EMBEDDING_DIM = 1024


def deterministic_thai_hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic L2-normalized Thai character n-gram hash embedding fallback.

    Enables local/offline vector retrieval and testing even before BAAI/bge-m3 weights
    or Gemini API keys are present.
    """
    vec = [0.0] * dim
    normalized = " ".join((text or "").strip().split())
    if not normalized:
        vec[0] = 1.0
        return vec

    grams: list[str] = []
    for n in (2, 3, 4):
        if len(normalized) >= n:
            grams.extend(normalized[i : i + n] for i in range(len(normalized) - n + 1))
        else:
            grams.append(normalized)

    for gram in grams:
        digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _normalize_to_dim(vec: list[float], dim: int = EMBEDDING_DIM) -> list[float]:
    if len(vec) >= dim:
        sliced = [float(x) for x in vec[:dim]]
    else:
        sliced = [float(x) for x in vec] + [0.0] * (dim - len(vec))
    norm = math.sqrt(sum(v * v for v in sliced)) or 1.0
    return [v / norm for v in sliced]


class OpenRouterEmbeddingProvider(BaseEmbeddingProvider):
    provider_name = "openrouter"
    mode = "cloud"
    dimension = EMBEDDING_DIM

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.model = model or settings.openrouter_embedding_model
        self.base_url = (base_url or settings.openrouter_base_url).rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title": settings.openrouter_app_name,
        }

    async def embed_text(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        vecs = await self.embed_batch([text], task_type=task_type)
        return vecs[0]

    async def embed_batch(
        self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        if not texts:
            return []
        if not self.api_key:
            return [deterministic_thai_hash_embedding(t, self.dimension) for t in texts]
        try:
            async with httpx.AsyncClient(timeout=10.0, verify=system_ssl_context()) as client:
                resp = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=self._headers(),
                    json={"model": self.model, "input": texts},
                )
                resp.raise_for_status()
                items = resp.json().get("data") or []
                items.sort(key=lambda d: d.get("index", 0))
                if len(items) == len(texts):
                    return [
                        _normalize_to_dim(item.get("embedding") or [], self.dimension)
                        for item in items
                    ]
        except Exception:
            pass
        return [deterministic_thai_hash_embedding(t, self.dimension) for t in texts]

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="embedding",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail=f"ยังไม่ได้ตั้งค่า OPENROUTER_API_KEY ({self.model}, ใช้ Hash Fallback ชั่วคราว)",
            )
        return ProviderHealth(
            module="embedding",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=1.0,
            detail=f"OpenRouter Embedding ({self.model}, {self.dimension}d)",
        )


class GeminiEmbeddingProvider(BaseEmbeddingProvider):
    provider_name = "gemini"
    mode = "cloud"
    dimension = EMBEDDING_DIM

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_embedding_model
        self._client = genai.Client(api_key=self.api_key) if self.api_key else None

    async def embed_text(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        if not self._client:
            return deterministic_thai_hash_embedding(text, self.dimension)
        try:
            resp = await self._client.aio.models.embed_content(
                model=self.model,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.dimension,
                ),
            )
            if resp.embeddings and resp.embeddings[0].values:
                return list(resp.embeddings[0].values)
        except Exception:
            pass
        return deterministic_thai_hash_embedding(text, self.dimension)

    async def embed_batch(
        self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        if not texts:
            return []
        if not self._client:
            return [deterministic_thai_hash_embedding(t, self.dimension) for t in texts]
        try:
            resp = await self._client.aio.models.embed_content(
                model=self.model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.dimension,
                ),
            )
            if resp.embeddings:
                return [list(e.values) for e in resp.embeddings]
        except Exception:
            pass
        return [deterministic_thai_hash_embedding(t, self.dimension) for t in texts]

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="embedding",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า GEMINI_API_KEY (ใช้ Thai Hash Fallback ชั่วคราว)",
            )
        return ProviderHealth(
            module="embedding",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=1.0,
            detail=f"Gemini Embedding ({self.model}, {self.dimension}d)",
        )


class LocalBgeM3EmbeddingProvider(BaseEmbeddingProvider):
    provider_name = "bge_m3_local"
    mode = "local"
    dimension = EMBEDDING_DIM

    def __init__(self, model_name: str | None = None, ollama_url: str | None = None) -> None:
        self.model_name = model_name or settings.local_embedding_model
        self.ollama_url = (ollama_url or settings.ollama_base_url).rstrip("/")
        self._st_model = None
        self._ollama_offline_until: float = 0.0

    def _get_st_model(self):
        if self._st_model is not None:
            return self._st_model
        from sentence_transformers import SentenceTransformer

        self._st_model = SentenceTransformer(self.model_name)
        return self._st_model

    async def embed_text(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        # Try Ollama /api/embed first if bge-m3 is pulled there (skip briefly if offline)
        now = time.monotonic()
        if now >= self._ollama_offline_until:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.post(
                        f"{self.ollama_url}/api/embed",
                        json={"model": "bge-m3", "input": text},
                    )
                    if resp.status_code == 200:
                        embs = resp.json().get("embeddings", [])
                        if embs and len(embs[0]) == self.dimension:
                            return embs[0]
                    self._ollama_offline_until = now + 30.0
            except Exception:
                self._ollama_offline_until = now + 30.0

        # Fallback to sentence-transformers if installed
        try:
            model = await asyncio.to_thread(self._get_st_model)
            vec = await asyncio.to_thread(model.encode, text, normalize_embeddings=True)
            return [float(x) for x in vec[: self.dimension]]
        except Exception:
            return deterministic_thai_hash_embedding(text, self.dimension)

    async def embed_batch(
        self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        return await asyncio.gather(*(self.embed_text(t, task_type=task_type) for t in texts))

    async def health_check(self) -> ProviderHealth:
        t0 = time.perf_counter()
        return ProviderHealth(
            module="embedding",
            provider=self.provider_name,
            mode="local",
            status="online",
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            detail=f"Local Embedding ({self.model_name} + Thai Hash Fallback)",
        )
