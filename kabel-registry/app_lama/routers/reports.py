from collections import Counter

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db, utcnow
from ..deps import READERS, require_roles
from ..domain import ClaimStatus, DisputeStatus, HazardStatus, Klass, Role
from ..models import Capture, Claim, Dispute, Hazard, Operator, Pole, User
from ..presenters import pole_query
from ..services.registry import classify_pole, effective_owner_id, is_pole_verified

router = APIRouter(tags=["reports"])

DISCLAIMER = (
    "Daftar ini berisi bundel yang layak DIUSULKAN untuk diturunkan setelah diverifikasi petugas. "
    "Bukan perintah potong: keputusan akhir ada pada petugas dan Diskominfo."
)


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS))):
    now = utcnow()
    poles_by_class: Counter = Counter()
    bundles_by_class: Counter = Counter()
    verified = need_optical = blocked = proposable = 0
    poles = list(db.scalars(pole_query()))
    for p in poles:
        results, official, _ = classify_pole(p, now)
        poles_by_class[official.value] += 1
        verified += is_pole_verified(p, now)
        for r in results:
            bundles_by_class[r.klass.value] += 1
            need_optical += r.needs_optical_check
            blocked += r.blocked_by_dispute
            proposable += r.proposable_for_removal
    zero = {k.value: 0 for k in Klass}
    captures = dict(db.execute(select(Capture.lighting, func.count()).group_by(Capture.lighting)).all())
    return {
        "poles_total": len(poles),
        "poles_human_verified": verified,
        "poles_by_class": {**zero, **poles_by_class},
        "bundles_by_class": {**zero, **bundles_by_class},
        "bundles_proposable_for_removal": proposable,
        "bundles_needing_optical_check": need_optical,
        "bundles_blocked_by_dispute": blocked,
        "captures_by_lighting": {getattr(k, "value", k): v for k, v in captures.items()},
        "claims_awaiting_review": db.scalar(select(func.count()).select_from(Claim).where(Claim.status == ClaimStatus.SUBMITTED)),
        "disputes_open": db.scalar(select(func.count()).select_from(Dispute).where(Dispute.status == DisputeStatus.OPEN)),
        "hazards_open": db.scalar(select(func.count()).select_from(Hazard).where(Hazard.status == HazardStatus.OPEN)),
    }


@router.get("/map/poles.geojson")
def poles_geojson(
    min_lat: float | None = None,
    min_lon: float | None = None,
    max_lat: float | None = None,
    max_lon: float | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READERS)),
):
    q = pole_query()
    if None not in (min_lat, min_lon, max_lat, max_lon):
        q = q.where(Pole.latitude.between(min_lat, max_lat), Pole.longitude.between(min_lon, max_lon))
    now = utcnow()
    features = []
    for p in db.scalars(q):
        _, official, provisional = classify_pole(p, now)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [p.longitude, p.latitude]},  # GeoJSON: [lon, lat]
                "properties": {
                    "pole_id": p.id,
                    "pole_code": p.pole_code,
                    "klass": official.value,
                    "provisional": provisional.value,
                    "human_verified": is_pole_verified(p, now),
                    "bundle_count": len(p.bundles),
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


@router.get("/reports/cut-list")
def cut_list(db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS))):
    """Bundel hijau yang sudah human verified dan tanpa sanggahan terbuka."""
    now = utcnow()
    operators = {o.id: o.name for o in db.scalars(select(Operator))}
    captures_by_pole: dict[int, list[int]] = {}
    for cid, pid in db.execute(select(Capture.id, Capture.pole_id)).all():
        captures_by_pole.setdefault(pid, []).append(cid)

    items = []
    for p in db.scalars(pole_query()):
        results, _, _ = classify_pole(p, now)
        for b, r in zip(p.bundles, results):
            if not r.proposable_for_removal:
                continue
            owner_id = effective_owner_id(b)
            items.append(
                {
                    "bundle_id": b.id,
                    "pole_id": p.id,
                    "pole_code": p.pole_code,
                    "latitude": p.latitude,
                    "longitude": p.longitude,
                    "owner": operators.get(owner_id) if owner_id else None,
                    "reasons": r.reasons,
                    "verified_at": p.verified_at,
                    "evidence": [
                        {"type": e.type.value, "assertion": e.assertion.value, "detail": e.detail, "at": e.created_at, "capture_id": e.capture_id}
                        for e in b.evidence
                    ],
                    "photo_capture_ids": captures_by_pole.get(p.id, []),
                }
            )
    return {"generated_at": now, "disclaimer": DISCLAIMER, "count": len(items), "items": items}


@router.get("/portal/bundles")
def portal_bundles(
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.OPERATOR)),
):
    """Portal klaim: bundel yang belum bertuan (antrean klaim) dan bundel milik operator ini."""
    now = utcnow()
    mine = user.operator_id
    out = []
    for p in db.scalars(pole_query().order_by(Pole.id)):
        window_end = p.segment.claim_window_end if p.segment else None
        for b in p.bundles:
            owner = effective_owner_id(b)
            if owner is not None and owner != mine:
                continue
            out.append(
                {
                    "bundle_id": b.id,
                    "pole_code": p.pole_code,
                    "latitude": p.latitude,
                    "longitude": p.longitude,
                    "street_name": p.street_name,
                    "label_text": b.label_text,
                    "ownership": "mine" if owner == mine and owner is not None else "unclaimed",
                    "claim_window_end": window_end,
                    "claim_window_open": window_end is None or now <= window_end,
                    "my_claims": [{"id": c.id, "state": c.declared_state.value, "status": c.status.value} for c in b.claims if c.operator_id == mine],
                }
            )
    return out[:limit]
