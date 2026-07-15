from __future__ import annotations

from abc import ABC, abstractmethod


class Embedder(ABC):
    @abstractmethod
    async def embed(self, text: str) -> list[float]: ...
    @abstractmethod
    async def batch_embed(self, texts: list[str]) -> list[list[float]]: ...

class DummyEmbedder(Embedder):
    async def embed(self, text: str) -> list[float]:
        return [0.0] * 128
    async def batch_embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 128] * len(texts)

class OpenAIEmbedder(Embedder):
    def __init__(self, base_url: str, api_key: str, model: str = "text-embedding-3-small"):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
    async def embed(self, text: str) -> list[float]:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": text},
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    async def batch_embed(self, texts: list[str]) -> list[list[float]]:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": texts},
                timeout=60,
            )
            resp.raise_for_status()
            return [d["embedding"] for d in resp.json()["data"]]
