from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..db import get_db, utcnow
from ..deps import READERS, STAFF, require_roles
from ..domain import ClaimStatus, DisputeStatus, HazardStatus, Role
from ..models import Bundle, Claim, Dispute, Hazard, Operator, Pole, User, Verification
from ..presenters import pole_query
from ..schemas import (
    ClaimCreate,
    ClaimOut,
    ClaimReview,
    DisputeCreate,
    DisputeOut,
    DisputeResolve,
    HazardCreate,
    HazardOut,
    VerificationOut,
    VerifyIn,
)
from ..services.registry import audit, bump_revision, classify_pole, effective_owner_id

router = APIRouter(tags=["workflow"])


def _bundle(db: Session, bundle_id: int) -> Bundle:
    b = db.scalar(
        select(Bundle)
        .options(selectinload(Bundle.claims), selectinload(Bundle.disputes), joinedload(Bundle.pole))
        .where(Bundle.id == bundle_id)
    )
    if b is None:
        raise HTTPException(404, "Bundel tidak ditemukan.")
    return b


def _acting_operator_id(user: User, body_operator_id: int | None, db: Session) -> int:
    """Operator hanya boleh bertindak atas nama organisasinya sendiri; petugas/admin harus menyebut operatornya."""
    if user.role == Role.OPERATOR:
        if user.operator_id is None:
            raise HTTPException(403, "Akun operator belum terhubung ke organisasi.")
        return user.operator_id
    if body_operator_id is None or db.get(Operator, body_operator_id) is None:
        raise HTTPException(422, "operator_id yang valid wajib diisi.")
    return body_operator_id


# ---- verifikasi petugas (human verified) -----------------------------------
@router.post("/poles/{pole_id}/verify", response_model=VerificationOut, status_code=201)
def verify_pole(pole_id: int, body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    pole = db.scalar(pole_query().where(Pole.id == pole_id))
    if pole is None:
        raise HTTPException(404, "Tiang tidak ditemukan.")
    now = utcnow()
    pole.verified_revision = pole.revision
    pole.verified_at = now
    pole.verified_by = user.id
    results, official, _ = classify_pole(pole, now)  # dihitung setelah verifikasi berlaku
    snapshot = {
        "pole_class": official.value,
        "bundles": [{"bundle_id": b.id, "klass": r.klass.value, "reasons": r.reasons} for b, r in zip(pole.bundles, results)],
    }
    ver = Verification(pole_id=pole.id, revision=pole.revision, verified_by=user.id, notes=body.notes, result=snapshot)
    db.add(ver)
    db.flush()
    audit(db, user, "pole.verify", "pole", pole.id, {"revision": pole.revision, "pole_class": official.value})
    db.commit()
    return ver


@router.get("/poles/{pole_id}/verifications", response_model=list[VerificationOut])
def list_verifications(pole_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS))):
    return list(db.scalars(select(Verification).where(Verification.pole_id == pole_id).order_by(Verification.id.desc())))


# ---- klaim operator ---------------------------------------------------------
@router.post("/bundles/{bundle_id}/claims", response_model=ClaimOut, status_code=201)
def submit_claim(bundle_id: int, body: ClaimCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.OPERATOR, *STAFF))):
    bundle = _bundle(db, bundle_id)
    operator_id = _acting_operator_id(user, body.operator_id, db)
    owner = effective_owner_id(bundle)
    if owner is not None and owner != operator_id:
        raise HTTPException(409, "Bundel ini sudah tercatat milik operator lain. Ajukan sanggahan ke petugas.")
    claim = Claim(
        bundle_id=bundle.id, operator_id=operator_id, declared_state=body.declared_state,
        proof=body.proof, migration_date=body.migration_date, submitted_by=user.id,
    )
    db.add(claim)
    bump_revision(bundle.pole)
    db.flush()
    audit(db, user, "claim.submit", "claim", claim.id, {"bundle_id": bundle.id, "state": body.declared_state.value})
    db.commit()
    return claim


@router.get("/claims", response_model=list[ClaimOut])
def list_claims(
    status: ClaimStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.OPERATOR, *STAFF)),
):
    q = select(Claim).order_by(Claim.id.desc())
    if status:
        q = q.where(Claim.status == status)
    if user.role == Role.OPERATOR:
        q = q.where(Claim.operator_id == user.operator_id)
    return list(db.scalars(q))


@router.post("/claims/{claim_id}/review", response_model=ClaimOut)
def review_claim(claim_id: int, body: ClaimReview, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(404, "Klaim tidak ditemukan.")
    if claim.status != ClaimStatus.SUBMITTED:
        raise HTTPException(409, "Klaim ini sudah ditinjau.")
    bundle = _bundle(db, claim.bundle_id)
    claim.status = ClaimStatus.ACCEPTED if body.accept else ClaimStatus.REJECTED
    claim.reviewed_by = user.id
    claim.review_note = body.note
    claim.reviewed_at = utcnow()
    if body.accept and bundle.owner_operator_id is None:
        bundle.owner_operator_id = claim.operator_id
        bundle.owner_source = "claim"
    bump_revision(bundle.pole)
    audit(db, user, "claim.review", "claim", claim.id, {"accept": body.accept})
    db.commit()
    return claim


# ---- sanggahan --------------------------------------------------------------
@router.post("/bundles/{bundle_id}/disputes", response_model=DisputeOut, status_code=201)
def open_dispute(bundle_id: int, body: DisputeCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.OPERATOR, *STAFF))):
    bundle = _bundle(db, bundle_id)
    operator_id = _acting_operator_id(user, body.operator_id, db)
    if user.role == Role.OPERATOR and effective_owner_id(bundle) != operator_id:
        raise HTTPException(403, "Sanggahan hanya dapat diajukan oleh operator yang tercatat memiliki atau mengklaim bundel ini.")
    d = Dispute(bundle_id=bundle.id, operator_id=operator_id, reason=body.reason, created_by=user.id)
    db.add(d)
    db.flush()
    audit(db, user, "dispute.open", "dispute", d.id, {"bundle_id": bundle.id})
    db.commit()
    return d


@router.get("/disputes", response_model=list[DisputeOut])
def list_disputes(
    status: DisputeStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.OPERATOR, *STAFF)),
):
    q = select(Dispute).order_by(Dispute.id.desc())
    if status:
        q = q.where(Dispute.status == status)
    if user.role == Role.OPERATOR:
        q = q.where(Dispute.operator_id == user.operator_id)
    return list(db.scalars(q))


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeOut)
def resolve_dispute(dispute_id: int, body: DisputeResolve, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    d = db.get(Dispute, dispute_id)
    if d is None:
        raise HTTPException(404, "Sanggahan tidak ditemukan.")
    if d.status != DisputeStatus.OPEN:
        raise HTTPException(409, "Sanggahan ini sudah diselesaikan.")
    d.status = DisputeStatus.RESOLVED
    d.resolution_note = body.note
    d.resolved_by = user.id
    d.resolved_at = utcnow()
    audit(db, user, "dispute.resolve", "dispute", d.id)
    db.commit()
    return d


# ---- aduan keselamatan (kabel menjuntai) ------------------------------------
@router.post("/hazards", response_model=HazardOut, status_code=201)
def report_hazard(body: HazardCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.SERVICE, *STAFF))):
    """Dicatat tanpa menunggu klasifikasi: keselamatan lebih dulu, sistem hanya mencatat kejadiannya."""
    lat, lon = body.latitude, body.longitude
    if body.pole_id is not None:
        pole = db.get(Pole, body.pole_id)
        if pole is None:
            raise HTTPException(422, "Tiang tidak ditemukan.")
        lat, lon = (lat if lat is not None else pole.latitude), (lon if lon is not None else pole.longitude)
    if lat is None or lon is None:
        raise HTTPException(422, "Isi pole_id atau koordinat (latitude dan longitude).")
    h = Hazard(
        pole_id=body.pole_id, latitude=lat, longitude=lon, description=body.description, severity=body.severity,
        source=body.source, external_ref=body.external_ref, created_by=user.id,
    )
    db.add(h)
    db.flush()
    audit(db, user, "hazard.report", "hazard", h.id, {"severity": body.severity.value, "source": body.source})
    db.commit()
    return h


@router.get("/hazards", response_model=list[HazardOut])
def list_hazards(
    status: HazardStatus | None = HazardStatus.OPEN,
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READERS)),
):
    q = select(Hazard).order_by(Hazard.id.desc()).limit(limit)
    if status:
        q = q.where(Hazard.status == status)
    return list(db.scalars(q))


@router.post("/hazards/{hazard_id}/resolve", response_model=HazardOut)
def resolve_hazard(hazard_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    h = db.get(Hazard, hazard_id)
    if h is None:
        raise HTTPException(404, "Aduan tidak ditemukan.")
    h.status = HazardStatus.RESOLVED
    h.resolved_at = utcnow()
    audit(db, user, "hazard.resolve", "hazard", h.id)
    db.commit()
    return h
