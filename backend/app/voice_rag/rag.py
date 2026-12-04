# FILE:                  backend/app/voice_rag/rag.py
# PURPOSE:               Grounded Retrieval-Augmented Generation (RAG) engine querying `pgvector` official document chunks and generating cited answers via Anthropic SDK.
# FEATURES:              RAG chatbot (F6)
# TECH:                  `sentence-transformers` (multilingual embeddings), `pgvector` cosine distance query, `anthropic` (`AsyncAnthropic`) SDK.
# CONTENTS TO IMPLEMENT:
#   - `class GroundedRagService`:
#     * `async def index_document(db, title, source_org, doc_type, language, source_url, published_at, raw_text) -> RagDocument`
#       (chunks text with overlap, computes embeddings via `EMBEDDING_MODEL`, stores `RagDocument` + `RagChunk` rows)
#     * `async def retrieve_chunks(db, query: str, top_k: int = 5, language: str | None = None) -> list[tuple[RagChunk, RagDocument, float]]`
#     * `async def answer_question(db, query: str, lang: str, retrieved: ...) -> tuple[str, list[CitationOut]]`
#       (strict system prompt: answer ONLY from provided official excerpts, ALWAYS cite `title` & `source_org`, REFUSE sea-condition/weather forecasting questions and redirect to deterministic status)
# INPUTS:                User knowledge query (`GENERAL_RAG`), `ANTHROPIC_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIM` from `Settings`.
# OUTPUTS:               Plain-language localized answer with mandatory official `CitationOut` list.
# CONNECTS TO:           app/voice_rag/models.py, app/voice_rag/service.py, backend/scripts/ingest_rag_docs.py, app/admin/router.py.
# DATA NOTES:            Indexed corpus covers INCOIS advisories, seasonal fishing-ban notifications, CRZ rules, fisheries welfare schemes, and official helplines.
# GOTCHAS:               CRITICAL GUARDRAIL: If `retrieve_chunks` returns below-threshold similarity or `ANTHROPIC_API_KEY` is missing, return a deterministic fallback message—NEVER hallucinate rules or sea safety advice.
# TODO:                  1) Implement chunking & embedding indexer 2) Implement `pgvector` cosine top-k retrieval
#                        3) Implement Anthropic grounded prompt enforcing citations and strict refusal of weather/Go-NoGo predictions.

from __future__ import annotations

import hashlib
import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.voice_rag.models import EMBEDDING_DIM, RagChunk, RagDocument
from app.voice_rag.schemas import CitationOut
from app.voice_rag.service import _chunk_text, _deterministic_embed

logger = logging.getLogger(__name__)

_MIN_SIMILARITY_THRESHOLD = 0.10
_WEATHER_REFUSAL_MSG = (
    "I cannot forecast sea conditions or issue Go/No-Go advice from documents. "
    "Please check the deterministic landing-site status for official wave and wind safety."
)
_NO_OFFICIAL_MATCH_MSG = (
    "No matching guidance was found in official fisheries, INCOIS, or Coast Guard documents."
)
_SYSTEM_PROMPT = (
    "You are an assistant for Karnataka coastal fishermen. Answer ONLY from the provided "
    "official document excerpts, ALWAYS cite the document title and source_org, and REFUSE "
    "to predict sea conditions, waves, wind, or Go/No-Go safety status."
)


class GroundedRagService:
    """pgvector-backed grounded RAG indexer, retriever, and cited answer generator."""

    def __init__(self) -> None:
        self._embedder: Any = None

    def _embed_text(self, text: str) -> list[float]:
        """Compute embedding vector lazily; falls back to deterministic offline vector."""
        if self._embedder is None:
            model_name = get_settings().EMBEDDING_MODEL
            if model_name:
                try:
                    from sentence_transformers import SentenceTransformer

                    self._embedder = SentenceTransformer(model_name)
                except Exception:
                    self._embedder = False
            else:
                self._embedder = False

        if self._embedder:
            vec = self._embedder.encode(text, normalize_embeddings=True).tolist()
            if len(vec) == EMBEDDING_DIM:
                return [float(x) for x in vec]
        return _deterministic_embed(text, EMBEDDING_DIM)

    async def index_document(
        self,
        db: AsyncSession,
        *,
        title: str,
        source_org: str,
        doc_type: str,
        language: str,
        source_url: str | None,
        published_at: datetime | None,
        raw_text: str,
    ) -> RagDocument:
        """Chunk raw_text with overlap, embed chunks, and store idempotently."""
        content_hash = hashlib.sha256(f"{title}|{language}|{raw_text}".encode()).hexdigest()
        existing = await db.scalar(
            select(RagDocument).where(RagDocument.content_hash == content_hash)
        )
        if existing is not None:
            return existing

        doc = RagDocument(
            title=title,
            source_org=source_org,
            doc_type=doc_type,
            language=language,
            source_url=source_url,
            published_at=published_at,
            content_hash=content_hash,
        )
        db.add(doc)
        await db.flush()

        for idx, chunk_str in enumerate(_chunk_text(raw_text)):
            db.add(
                RagChunk(
                    document_id=doc.id,
                    chunk_index=idx,
                    content=chunk_str,
                    language=language,
                    embedding=self._embed_text(chunk_str),
                )
            )
        await db.flush()
        return doc

    async def retrieve_chunks(
        self,
        db: AsyncSession,
        query: str,
        *,
        top_k: int = 5,
        language: str | None = None,
    ) -> list[tuple[RagChunk, RagDocument, float]]:
        """Query pgvector cosine similarity and return (chunk, document, similarity) tuples."""
        query_vec = self._embed_text(query)
        distance_expr = RagChunk.embedding.cosine_distance(query_vec)
        stmt = (
            select(RagChunk, RagDocument, distance_expr.label("distance"))
            .join(RagDocument, RagChunk.document_id == RagDocument.id)
            .order_by(distance_expr.asc())
            .limit(top_k)
        )
        if language:
            stmt = stmt.where(RagChunk.language == language)

        rows = (await db.execute(stmt)).all()
        return [
            (chunk, doc, max(0.0, 1.0 - float(distance)))
            for chunk, doc, distance in rows
        ]

    async def answer_question(
        self,
        db: AsyncSession,
        query: str,
        lang: str,
        retrieved: Sequence[tuple[RagChunk, RagDocument, float]] | None = None,
    ) -> tuple[str, list[CitationOut]]:
        """Generate a strictly grounded, cited answer or deterministic fallback."""
        del lang
        lowered = query.lower()
        if any(k in lowered for k in ("wave height", "wind speed", "can i go out", "go or no-go")):
            return _WEATHER_REFUSAL_MSG, []

        chunks = list(retrieved) if retrieved is not None else await self.retrieve_chunks(db, query)
        relevant = [item for item in chunks if item[2] >= _MIN_SIMILARITY_THRESHOLD]
        if not relevant:
            return _NO_OFFICIAL_MATCH_MSG, []

        citations = [
            CitationOut(
                document_id=doc.id,
                title=doc.title,
                source_org=doc.source_org,
                source_url=doc.source_url,
                excerpt=chunk.content[:240],
            )
            for chunk, doc, _ in relevant
        ]

        settings = get_settings()
        if settings.GEMINI_API_KEY:
            try:
                context = "\n\n".join(
                    f"[{doc.title} — {doc.source_org}]: {chunk.content}"
                    for chunk, doc, _ in relevant
                )
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{settings.GEMINI_MODEL}:generateContent"
                )
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        url,
                        params={"key": settings.GEMINI_API_KEY},
                        json={
                            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
                            "contents": [
                                {
                                    "role": "user",
                                    "parts": [
                                        {
                                            "text": (
                                                f"Question: {query}\n\n"
                                                f"Official Excerpts:\n{context}"
                                            )
                                        }
                                    ],
                                }
                            ],
                            "generationConfig": {"maxOutputTokens": 350},
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"], citations
            except Exception as exc:
                logger.warning("Gemini grounded answer fallback: %s", type(exc).__name__)

        api_key = settings.ANTHROPIC_API_KEY
        if api_key:
            try:
                from anthropic import AsyncAnthropic

                context = "\n\n".join(
                    f"[{doc.title} — {doc.source_org}]: {chunk.content}"
                    for chunk, doc, _ in relevant
                )
                client = AsyncAnthropic(api_key=api_key)
                resp = await client.messages.create(
                    model="claude-3-5-haiku-latest",
                    max_tokens=350,
                    system=_SYSTEM_PROMPT,
                    messages=[
                        {
                            "role": "user",
                            "content": f"Question: {query}\n\nOfficial Excerpts:\n{context}",
                        }
                    ],
                )
                text_block = resp.content[0].text
                return text_block, citations
            except Exception as exc:
                logger.warning("Anthropic grounded answer fallback: %s", type(exc).__name__)

        top_chunk, top_doc, _ = relevant[0]
        return f"According to {top_doc.title} ({top_doc.source_org}): {top_chunk.content}", citations

