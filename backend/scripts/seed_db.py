"""Idempotent CLI and admin database seeder for landing sites, shelters, and helplines."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import Forecast, LandingSite
from app.core.database import async_session_factory, dispose_engine
from app.safety.models import Helpline, RestrictedZone, SafeLocation
from app.voice_rag.schemas import RagDocumentCreateIn
from app.voice_rag.service import VoiceRagAssistantService
from scripts.seed_fishing_zones import seed_fishing_zones

logger = logging.getLogger(__name__)
SEEDS_DIR = Path(__file__).resolve().parents[1] / "seeds"

_DEV_LANDING_SITES: list[dict[str, Any]] = [
    {
        "code": "KAR_MALPE",
        "name_en": "Malpe Fishing Harbour",
        "name_kn": "ಮಲ್ಪೆ ಮೀನುಗಾರಿಕೆ ಬಂದರು",
        "name_hi": "मालपे मत्स्य बंदरगाह",
        "district": "Udupi",
        "state": "Karnataka",
        "harbor_type": "HARBOUR",
        "lat": 13.3500,
        "lon": 74.7000,
        "exposure_factor": 1.0,
        "hazard_radius_m": 5000.0,
    },
    {
        "code": "KAR_MANGALURU",
        "name_en": "Mangaluru Old Port",
        "name_kn": "ಮಂಗಳೂರು ಹಳೆ ಬಂದರು",
        "name_hi": "मंगलुरु पुराना बंदरगाह",
        "district": "Dakshina Kannada",
        "state": "Karnataka",
        "harbor_type": "HARBOUR",
        "lat": 12.8500,
        "lon": 74.8300,
        "exposure_factor": 1.0,
        "hazard_radius_m": 5000.0,
    },
    {
        "code": "KAR_KARWAR",
        "name_en": "Karwar Baithkol Harbour",
        "name_kn": "ಕಾರವಾರ ಬೈತಕೋಲ್ ಬಂದರು",
        "name_hi": "कारवार बैतकोल बंदरगाह",
        "district": "Uttara Kannada",
        "state": "Karnataka",
        "harbor_type": "HARBOUR",
        "lat": 14.8100,
        "lon": 74.1200,
        "exposure_factor": 0.9,
        "hazard_radius_m": 4500.0,
    },
]

_DEV_SAFE_LOCATIONS: list[dict[str, Any]] = [
    {
        "name_en": "Malpe Sheltered Harbour",
        "name_kn": "ಮಲ್ಪೆ ಸುರಕ್ಷಿತ ಬಂದರು",
        "name_hi": "मालपे सुरक्षित बंदरगाह",
        "location_type": "HARBOUR",
        "linked_site_code": "KAR_MALPE",
        "lat": 13.3500,
        "lon": 74.7000,
        "facilities": {"berthing": True, "medical": True, "shelter": True},
    },
    {
        "name_en": "Mangaluru Fisheries Harbour Shelter",
        "name_kn": "ಮಂಗಳೂರು ಮೀನುಗಾರಿಕೆ ಆಶ್ರಯ",
        "name_hi": "मंगलुरु मत्स्य आश्रय",
        "location_type": "HARBOUR",
        "linked_site_code": "KAR_MANGALURU",
        "lat": 12.8500,
        "lon": 74.8300,
        "facilities": {"berthing": True, "medical": True, "shelter": True},
    },
    {
        "name_en": "Karwar Coastal Relief Shelter",
        "name_kn": "ಕಾರವಾರ ಕರಾವಳಿ ಆಶ್ರಯ ಕೇಂದ್ರ",
        "name_hi": "कारवार तटीय राहत केंद्र",
        "location_type": "RELIEF_SHELTER",
        "linked_site_code": "KAR_KARWAR",
        "lat": 14.8100,
        "lon": 74.1200,
        "facilities": {"berthing": True, "medical": True, "shelter": True},
    },
]

_DEV_HELPLINES: list[dict[str, Any]] = [
    {
        "name_en": "Indian Coast Guard Maritime Rescue",
        "name_kn": "ಭಾರತೀಯ ಕರಾವಳಿ ರಕ್ಷಣಾ ಪಡೆ",
        "name_hi": "भारतीय तटरक्षक समुद्री बचाव",
        "category": "COAST_GUARD",
        "phone_number": "1554",
        "display_order": 1,
        "is_official": True,
    },
    {
        "name_en": "Coastal Security Police Karnataka",
        "name_kn": "ಕರಾವಳಿ ಭದ್ರತಾ ಪೊಲೀಸ್ ಕರ್ನಾಟಕ",
        "name_hi": "तटीय सुरक्षा पुलिस कर्नाटक",
        "category": "COASTAL_POLICE",
        "phone_number": "1093",
        "display_order": 2,
        "is_official": True,
    },
    {
        "name_en": "National Emergency Helpline",
        "name_kn": "ರಾಷ್ಟ್ರೀಯ ತುರ್ತು ಸಹಾಯವಾಣಿ",
        "name_hi": "राष्ट्रीय आपातकालीन हेल्पलाइन",
        "category": "DISASTER_CONTROL",
        "phone_number": "112",
        "display_order": 3,
        "is_official": True,
    },
]


def _has_todo(value: Any) -> bool:
    return isinstance(value, str) and "TODO" in value.upper()


def _load_yaml_list(path: Path, key: str) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return []
    items = raw.get(key)
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


async def seed_landing_sites(
    db: AsyncSession, path: Path | None = None, *, fallback_rows: list[dict[str, Any]] | None = None
) -> int:
    items = _load_yaml_list(path or SEEDS_DIR / "landing_sites.yaml", "sites")
    if not items and fallback_rows:
        items = fallback_rows
    count = 0
    for item in items:
        if _has_todo(item.get("lat")) or _has_todo(item.get("lon")) or _has_todo(item.get("code")):
            continue
        code = str(item["code"])
        lat = float(item["lat"])
        lon = float(item["lon"])
        geom = WKTElement(f"POINT({lon} {lat})", srid=4326)
        existing = await db.scalar(select(LandingSite).where(LandingSite.code == code))
        if existing is None:
            db.add(
                LandingSite(
                    code=code,
                    name_en=str(item["name_en"]),
                    name_kn=item.get("name_kn"),
                    name_hi=item.get("name_hi"),
                    district=str(item["district"]),
                    state=str(item.get("state") or "Karnataka"),
                    harbor_type=item.get("harbor_type"),
                    exposure_factor=float(item.get("exposure_factor", 1.0)),
                    location=geom,
                    hazard_radius_m=float(item.get("hazard_radius_m", 5000.0)),
                    is_active=bool(item.get("is_active", True)),
                )
            )
        else:
            existing.name_en = str(item["name_en"])
            existing.name_kn = item.get("name_kn")
            existing.name_hi = item.get("name_hi")
            existing.district = str(item["district"])
            existing.exposure_factor = float(item.get("exposure_factor", 1.0))
            existing.location = geom
            existing.is_active = bool(item.get("is_active", True))
        count += 1
    await db.flush()
    return count


async def seed_safe_locations(
    db: AsyncSession, path: Path | None = None, *, fallback_rows: list[dict[str, Any]] | None = None
) -> int:
    items = _load_yaml_list(path or SEEDS_DIR / "safe_locations.yaml", "safe_locations")
    if not items and fallback_rows:
        items = fallback_rows
    site_map = {
        code: sid
        for code, sid in (await db.execute(select(LandingSite.code, LandingSite.id))).all()
    }
    count = 0
    for item in items:
        if _has_todo(item.get("lat")) or _has_todo(item.get("lon")):
            continue
        name_en = str(item["name_en"])
        lat = float(item["lat"])
        lon = float(item["lon"])
        geom = WKTElement(f"POINT({lon} {lat})", srid=4326)
        linked_code = item.get("linked_site_code")
        site_id = site_map.get(str(linked_code)) if linked_code else None
        existing = await db.scalar(select(SafeLocation).where(SafeLocation.name_en == name_en))
        if existing is None:
            db.add(
                SafeLocation(
                    name_en=name_en,
                    name_kn=item.get("name_kn"),
                    name_hi=item.get("name_hi"),
                    location_type=str(item["location_type"]),
                    site_id=site_id,
                    geom=geom,
                    facilities_jsonb=item.get("facilities") or {},
                    is_active=bool(item.get("is_active", True)),
                )
            )
        else:
            existing.location_type = str(item["location_type"])
            existing.site_id = site_id
            existing.geom = geom
            existing.facilities_jsonb = item.get("facilities") or {}
            existing.is_active = bool(item.get("is_active", True))
        count += 1
    await db.flush()
    return count


async def seed_helplines(
    db: AsyncSession, path: Path | None = None, *, fallback_rows: list[dict[str, Any]] | None = None
) -> int:
    items = _load_yaml_list(path or SEEDS_DIR / "helplines.yaml", "helplines")
    if not items and fallback_rows:
        items = fallback_rows
    count = 0
    for item in items:
        if _has_todo(item.get("phone_number")):
            continue
        phone = str(item["phone_number"])
        cat = str(item["category"])
        existing = await db.scalar(
            select(Helpline).where(Helpline.category == cat, Helpline.phone_number == phone)
        )
        if existing is None:
            db.add(
                Helpline(
                    name_en=str(item["name_en"]),
                    name_kn=item.get("name_kn"),
                    name_hi=item.get("name_hi"),
                    category=cat,
                    phone_number=phone,
                    whatsapp_number=item.get("whatsapp_number"),
                    display_order=int(item.get("display_order", 0)),
                    is_official=bool(item.get("is_official", True)),
                    is_active=bool(item.get("is_active", True)),
                )
            )
        else:
            existing.name_en = str(item["name_en"])
            existing.name_kn = item.get("name_kn")
            existing.name_hi = item.get("name_hi")
            existing.display_order = int(item.get("display_order", 0))
            existing.is_active = bool(item.get("is_active", True))
        count += 1
    await db.flush()
    return count


async def seed_restricted_zones(db: AsyncSession, path: Path | None = None) -> int:
    items = _load_yaml_list(path or SEEDS_DIR / "restricted_zones.yaml", "zones")
    count = 0
    for item in items:
        coords = item.get("coordinates_geojson")
        if not coords or _has_todo(coords):
            continue
        name = str(item["name"])
        geojson_str = json.dumps({"type": "MultiPolygon", "coordinates": coords})
        geom_expr = func.ST_SetSRID(func.ST_GeomFromGeoJSON(geojson_str), 4326)
        existing = await db.scalar(select(RestrictedZone).where(RestrictedZone.name == name))
        if existing is None:
            db.add(
                RestrictedZone(
                    name=name,
                    zone_type=str(item["zone_type"]),
                    authority=str(item["authority"]),
                    geom=geom_expr,
                    is_active=bool(item.get("is_active", True)),
                )
            )
            count += 1
    await db.flush()
    return count


async def _seed_sample_forecasts_and_rag(db: AsyncSession) -> tuple[int, int]:
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    sites = list(await db.scalars(select(LandingSite).where(LandingSite.is_active.is_(True))))
    fc_count = 0
    for site in sites:
        existing_fc = await db.scalar(
            select(Forecast).where(
                Forecast.site_id == site.id,
                Forecast.slot_start == now,
                Forecast.source == "SEED_BASELINE",
            )
        )
        if existing_fc is None:
            db.add(
                Forecast(
                    site_id=site.id,
                    source="SEED_BASELINE",
                    is_official=False,
                    slot_start=now,
                    slot_end=now + timedelta(hours=3),
                    wave_height_m=0.9,
                    wave_period_s=8.0,
                    wind_speed_ms=4.5,
                    current_speed_ms=0.4,
                    fetched_at=now,
                    is_valid=True,
                )
            )
            fc_count += 1

    rag_svc = VoiceRagAssistantService()
    await rag_svc.ingest_document(
        db,
        RagDocumentCreateIn(
            title="Karnataka Coastal Safety & Emergency Helplines Guide",
            source_org="Karnataka Fisheries Dept",
            doc_type="SAFETY_GUIDE",
            language="en",
            content=(
                "Always check INCOIS Ocean State Forecasts before departure. "
                "For emergencies at sea contact Indian Coast Guard on 1554 "
                "or Coastal Police on 1093."
            ),
        ),
    )
    return fc_count, 1


async def seed_all(
    db: AsyncSession,
    *,
    include_dev_baseline: bool = True,
    include_sample_forecasts_and_rag: bool = False,
) -> dict[str, int]:
    """Run idempotent YAML + optional dev baseline seeding across domain tables."""
    sites_n = await seed_landing_sites(
        db, fallback_rows=_DEV_LANDING_SITES if include_dev_baseline else None
    )
    safe_n = await seed_safe_locations(
        db, fallback_rows=_DEV_SAFE_LOCATIONS if include_dev_baseline else None
    )
    help_n = await seed_helplines(
        db, fallback_rows=_DEV_HELPLINES if include_dev_baseline else None
    )
    zones_n = await seed_restricted_zones(db)
    pfz_zones_n = await seed_fishing_zones(db)

    fc_n = 0
    rag_n = 0
    if include_sample_forecasts_and_rag:
        fc_n, rag_n = await _seed_sample_forecasts_and_rag(db)

    await db.commit()
    return {
        "landing_sites": sites_n,
        "safe_locations": safe_n,
        "helplines": help_n,
        "restricted_zones": zones_n,
        "fishing_zones": pfz_zones_n,
        "sample_forecasts": fc_n,
        "rag_documents": rag_n,
    }


async def _cli_main(include_samples: bool) -> None:
    async with async_session_factory() as session:
        summary = await seed_all(
            session,
            include_dev_baseline=True,
            include_sample_forecasts_and_rag=include_samples,
        )
        print("Seed summary:", summary)
    await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(description="Idempotently seed Fisher Safety DB.")
    parser.add_argument(
        "--with-samples",
        action="store_true",
        help="Also seed baseline forecast & RAG sample rows.",
    )
    args = parser.parse_args()
    asyncio.run(_cli_main(args.with_samples))


if __name__ == "__main__":
    main()
