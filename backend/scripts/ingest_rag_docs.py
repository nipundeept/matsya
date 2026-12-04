"""CLI script to clean stale docs and index fisherman maritime guidance into pgvector RAG."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory, dispose_engine
from app.voice_rag.models import RagDocument
from app.voice_rag.schemas import RagDocumentCreateIn, SupportedRagLanguage
from app.voice_rag.service import VoiceRagAssistantService

DEFAULT_KNOWLEDGE_BASE_DIR = Path(__file__).resolve().parents[1] / "knowledge_base"

_CLEAN_TITLE_MAP: dict[str, tuple[str, str, str]] = {
    "sea_safety_thresholds": (
        "INCOIS & Matsya Sea Safety Guide",
        "INCOIS / Matsya Safety",
        "SAFETY_GUIDE",
    ),
    "cyclone_squall_actions": (
        "IMD Cyclone & Squall Response Manual",
        "IMD Coastal Safety",
        "CYCLONE_GUIDE",
    ),
    "emergency_distress_procedures": (
        "Indian Coast Guard Distress Protocol",
        "Indian Coast Guard",
        "DISTRESS_PROTOCOL",
    ),
    "maritime_boundaries_rules": (
        "Maritime Boundary & Geofence Safety Guide",
        "Coastal Security & Fisheries",
        "BOUNDARY_GUIDE",
    ),
    "potential_fishing_zones": (
        "INCOIS Potential Fishing Zone Advisory Guide",
        "INCOIS",
        "PFZ_GUIDE",
    ),
    "monsoon_ban_equipment_checklist": (
        "Fisheries Monsoon Ban & Vessel Safety Checklist",
        "State Fisheries Dept",
        "CHECKLIST",
    ),
}

_STALE_DEV_DOC_TITLES = (
    "Architecture",
    "Data Sources",
    "Features",
    "Project Map",
    "Safety Principles",
    "Whatsapp Flows",
)


def _read_docs(
    docs_dir: Path, default_source_org: str, default_doc_type: str
) -> list[tuple[str, str, str, str]]:
    if not docs_dir.exists():
        return []
    files = sorted(
        p for p in docs_dir.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")
    )
    items: list[tuple[str, str, str, str]] = []
    for file_path in files:
        text = file_path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        stem = file_path.stem.lower()
        if stem in _CLEAN_TITLE_MAP:
            title, org, doc_type = _CLEAN_TITLE_MAP[stem]
        else:
            title = file_path.stem.replace("_", " ").title()
            org = default_source_org
            doc_type = default_doc_type
        items.append((title, org, doc_type, text))
    return items


async def purge_stale_engineering_docs(db: AsyncSession) -> None:
    """Remove stale engineering docs and refresh clean maritime guides on re-ingest."""
    clean_titles = [vals[0] for vals in _CLEAN_TITLE_MAP.values()]
    await db.execute(
        delete(RagDocument).where(RagDocument.title.in_([*_STALE_DEV_DOC_TITLES, *clean_titles]))
    )
    await db.commit()


async def ingest_directory(
    docs_dir: Path,
    source_org: str = "INCOIS",
    doc_type: str = "SAFETY_GUIDE",
    language: SupportedRagLanguage = "en",
    *,
    db: AsyncSession | None = None,
) -> int:
    """Index all .md and .txt maritime safety guides in `docs_dir` idempotently."""
    docs = await asyncio.to_thread(_read_docs, docs_dir, source_org, doc_type)
    if not docs:
        return 0
    svc = VoiceRagAssistantService()
    count = 0

    async def _process(session: AsyncSession) -> None:
        nonlocal count
        await purge_stale_engineering_docs(session)
        for title, org, dtype, text in docs:
            await svc.ingest_document(
                session,
                RagDocumentCreateIn(
                    title=title,
                    source_org=org,
                    doc_type=dtype,
                    language=language,
                    content=text,
                ),
            )
            count += 1

    if db is not None:
        await _process(db)
    else:
        async with async_session_factory() as session:
            await _process(session)
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Index official coastal docs into pgvector RAG.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_KNOWLEDGE_BASE_DIR)
    parser.add_argument("--source-org", default="INCOIS")
    parser.add_argument("--doc-type", default="SAFETY_GUIDE")
    parser.add_argument("--language", default="en")
    args = parser.parse_args()

    async def _run() -> None:
        n = await ingest_directory(
            args.dir, args.source_org, args.doc_type, args.language
        )
        print(f"Indexed {n} document(s) from {args.dir}.")
        await dispose_engine()

    asyncio.run(_run())


if __name__ == "__main__":
    main()
