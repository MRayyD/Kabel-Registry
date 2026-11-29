from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .models import Bundle, Pole
from .schemas import BundleOut, ClassificationOut, PoleBrief, PoleOut
from .services.classification import Classification
from .services.registry import classify_pole, is_pole_verified


def pole_query():
    """Select tiang beserta seluruh relasi yang dibutuhkan klasifikasi (hindari N+1).

    shortcut: klasifikasi dihitung di Python untuk semua tiang pada tiap permintaan daftar; cukup untuk
    ruas pilot (ratusan tiang), simpan hasilnya di kolom/cache bila tiang lebih dari sekitar 10 ribu.
    """
    return select(Pole).options(
        selectinload(Pole.segment),
        selectinload(Pole.bundles).selectinload(Bundle.evidence),
        selectinload(Pole.bundles).selectinload(Bundle.claims),
        selectinload(Pole.bundles).selectinload(Bundle.disputes),
    )


def classification_out(c: Classification) -> ClassificationOut:
    return ClassificationOut(
        klass=c.klass,
        provisional=c.provisional,
        reasons=c.reasons,
        actions=c.actions,
        needs_optical_check=c.needs_optical_check,
        blocked_by_dispute=c.blocked_by_dispute,
        proposable_for_removal=c.proposable_for_removal,
    )


def bundle_out(b: Bundle, c: Classification | None) -> BundleOut:
    return BundleOut(
        id=b.id,
        pole_id=b.pole_id,
        label_text=b.label_text,
        ocr_confidence=b.ocr_confidence,
        owner_operator_id=b.owner_operator_id,
        owner_source=b.owner_source,
        owner_match_confidence=b.owner_match_confidence,
        observed_condition=b.observed_condition,
        cable_count=b.cable_count,
        notes=b.notes,
        classification=classification_out(c) if c else None,
    )


def pole_out(pole: Pole, now: datetime) -> PoleOut:
    results, official, provisional = classify_pole(pole, now)
    return PoleOut(
        id=pole.id,
        pole_code=pole.pole_code,
        latitude=pole.latitude,
        longitude=pole.longitude,
        segment_id=pole.segment_id,
        pole_type=pole.pole_type,
        street_name=pole.street_name,
        notes=pole.notes,
        revision=pole.revision,
        human_verified=is_pole_verified(pole, now),
        verified_at=pole.verified_at,
        klass=official,
        provisional=provisional,
        bundles=[bundle_out(b, r) for b, r in zip(pole.bundles, results)],
    )


def pole_brief(
    pole: Pole,
    now: datetime,
    min_conf: float | None = None,
    has_hazard: bool = False,
    distance_m: float | None = None,
) -> PoleBrief:
    _, official, provisional = classify_pole(pole, now)
    return PoleBrief(
        id=pole.id,
        pole_code=pole.pole_code,
        latitude=pole.latitude,
        longitude=pole.longitude,
        segment_id=pole.segment_id,
        human_verified=is_pole_verified(pole, now),
        klass=official,
        provisional=provisional,
        bundle_count=len(pole.bundles),
        min_detection_confidence=min_conf,
        has_open_hazard=has_hazard,
        distance_m=distance_m,
    )
