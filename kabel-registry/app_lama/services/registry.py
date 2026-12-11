"""Menjembatani basis data dan mesin klasifikasi."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import utcnow
from ..domain import Assertion, ClaimState, ClaimStatus, DisputeStatus, EvidenceType, Source
from ..models import AuditLog, Bundle, Claim, Operator, Pole, User
from .classification import BundleInputs, Classification, Signal, classify_bundle, summarize_pole

_EVIDENCE_SOURCE = {
    EvidenceType.OPERATOR_DECLARATION: Source.OPERATOR,
    EvidenceType.PHYSICAL_TERMINATION: Source.PHYSICAL,
    EvidenceType.OPTICAL_CHECK: Source.OPTICAL,
}
# Operator menyatakan kabel gelap/cadangan/aktif/migrasi: semuanya berarti "jangan diturunkan".
_CLAIM_ASSERTION = {
    ClaimState.ACTIVE: Assertion.ALIVE,
    ClaimState.MIGRATING: Assertion.ALIVE,
    ClaimState.BACKUP: Assertion.ALIVE,
    ClaimState.DARK: Assertion.ALIVE,
    ClaimState.INACTIVE: Assertion.DEAD,
}


def audit(db: Session, actor: User | None, action: str, entity: str, entity_id: int | None, detail: dict | None = None):
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, entity=entity, entity_id=entity_id, detail=detail))


def bump_revision(pole: Pole) -> None:
    """Perubahan data apa pun membatalkan status human verified sampai petugas memverifikasi ulang."""
    pole.revision += 1


def _window_closed(pole: Pole, now: datetime) -> bool:
    end = pole.segment.claim_window_end if pole.segment else None
    return end is not None and now > end


def is_pole_verified(pole: Pole, now: datetime) -> bool:
    if pole.verified_revision != pole.revision or pole.verified_at is None:
        return False
    # Bila jendela klaim sudah ditutup, verifikasi harus dilakukan setelah penutupan,
    # karena penutupan jendela mengubah dasar klasifikasi tanpa mengubah data tiang.
    if _window_closed(pole, now) and pole.verified_at < pole.segment.claim_window_end:
        return False
    return True


def effective_owner_id(bundle: Bundle) -> int | None:
    if bundle.owner_operator_id:
        return bundle.owner_operator_id
    active = [c for c in bundle.claims if c.status != ClaimStatus.REJECTED]
    return active[-1].operator_id if active else None


def build_inputs(bundle: Bundle, now: datetime) -> BundleInputs:
    pole = bundle.pole
    # Sinyal terbaru per sumber. Klaim dan deklarasi operator sama-sama sumber OPERATOR.
    latest: dict[Source, tuple[datetime, Assertion]] = {}

    def offer(source: Source, at: datetime, assertion: Assertion):
        if source not in latest or at >= latest[source][0]:
            latest[source] = (at, assertion)

    for ev in bundle.evidence:
        offer(_EVIDENCE_SOURCE[ev.type], ev.created_at, ev.assertion)
    live_claims = [c for c in bundle.claims if c.status != ClaimStatus.REJECTED]
    for c in live_claims:
        offer(Source.OPERATOR, c.created_at, _CLAIM_ASSERTION[c.declared_state])

    has_operator_assertion = bool(live_claims) or any(
        ev.type == EvidenceType.OPERATOR_DECLARATION for ev in bundle.evidence
    )
    return BundleInputs(
        pole_verified=is_pole_verified(pole, now),
        owner_known=effective_owner_id(bundle) is not None,
        observed_condition=bundle.observed_condition,
        signals=[Signal(src, a) for src, (_, a) in latest.items()],
        claim_window_closed=_window_closed(pole, now),
        has_operator_assertion=has_operator_assertion,
        open_dispute=any(d.status == DisputeStatus.OPEN for d in bundle.disputes),
    )


def classify(bundle: Bundle, now: datetime | None = None) -> Classification:
    return classify_bundle(build_inputs(bundle, now or utcnow()))


def classify_pole(pole: Pole, now: datetime | None = None):
    now = now or utcnow()
    results = [classify(b, now) for b in pole.bundles]
    official, provisional = summarize_pole(results)
    return results, official, provisional


def operator_aliases(db: Session) -> list[tuple[int, list[str]]]:
    return [(o.id, [o.name, *(o.aliases or [])]) for o in db.scalars(select(Operator))]
