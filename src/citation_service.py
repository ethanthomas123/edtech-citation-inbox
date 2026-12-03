"""Collect, deduplicate, and archive citations for an edtech research note."""

from __future__ import annotations

import json
import base64
import math
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from openai import OpenAI


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class ResearchNote:
    course: str
    deadline: str
    educator: str
    question: str


@dataclass(frozen=True)
class Citation:
    title: str
    url: str
    snippet: str
    embedding: list[float]


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc"):
        self.key = key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = json.dumps(body).encode() if body is not None else None
        for attempt in range(4):
            request = Request(
                self.base_url + path,
                data=payload,
                method=method,
                headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            )
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
            except HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode())
            except URLError as error:
                if attempt == 3:
                    raise RuntimeError(f"Infrai transport error: {error.reason}") from error
                time.sleep(2**attempt)
                continue
            if status == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After", "") if "response" in locals() else ""
                time.sleep(float(retry_after) if retry_after.isdigit() else 2**attempt)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error", {})
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            return envelope
        raise RuntimeError("Infrai request did not complete")

    def search(self, query: str) -> list[dict[str, Any]]:
        return self.request("POST", "/v1/web/search", {"query": query, "max_results": 8, "include_domains": [], "exclude_domains": []}).get("data", [])

    def embed(self, text: str) -> list[float]:
        openai_client = OpenAI(api_key=self.key, base_url="https://api.infrai.cc/v1")
        result = openai_client.embeddings.create(model="text-embedding-3-small", input=text)
        return list(result.data[0].embedding)

    def create_collection(self, name: str, dimension: int) -> None:
        self.request("POST", "/v1/vector/collection/create", {"collection": name, "dimension": dimension, "metric": "cosine", "metadata": {"purpose": "citation-deduplication"}})

    def upsert(self, collection: str, citations: list[Citation]) -> None:
        vectors = [{"id": citation.url, "values": citation.embedding, "metadata": {"title": citation.title, "url": citation.url}} for citation in citations]
        self.request("POST", "/v1/vector/upsert", {"collection": collection, "vectors": vectors})

    def nearest(self, collection: str, embedding: list[float]) -> list[dict[str, Any]]:
        return self.request("POST", "/v1/vector/query", {"collection": collection, "embedding": embedding, "top_k": 1, "filter": {}, "include_metadata": True}).get("data", [])

    def archive(self, bucket: str, key: str, document: dict[str, Any]) -> None:
        encoded = base64.b64encode(json.dumps(document, indent=2).encode()).decode()
        self.request("PUT", f"/v1/storage/object/put/{bucket}/{key}", {"data_base64": encoded})


def should_keep(candidate: Citation, neighbors: list[dict[str, Any]], similarity_cutoff: float = 0.92) -> bool:
    if not neighbors:
        return True
    score = float(neighbors[0].get("score", 0))
    return score < similarity_cutoff


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return numerator / (left_norm * right_norm)


def collect_citations(note: ResearchNote, client: InfraiClient, bucket: str = "edtech-research") -> dict[str, Any]:
    candidates: list[Citation] = []
    collection = f"citation-dedup-{uuid.uuid4().hex}"
    collection_created = False
    for item in client.search(note.question):
        url = item.get("url", "")
        if not url:
            continue
        citation = Citation(item.get("title", url), url, item.get("snippet", ""), client.embed(item.get("snippet", url)))
        if not collection_created:
            client.create_collection(collection, len(citation.embedding))
            collection_created = True
        neighbors = client.nearest(collection, citation.embedding) if candidates else []
        if should_keep(citation, neighbors):
            candidates.append(citation)
            client.upsert(collection, [citation])
    result = {"note": note.__dict__, "citations": [{"title": c.title, "url": c.url, "snippet": c.snippet} for c in candidates]}
    client.archive(bucket, f"notes/{uuid.uuid4().hex}.json", result)
    return result


def from_environment() -> InfraiClient:
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise RuntimeError("INFRAI_API_KEY is required")
    return InfraiClient(key)
