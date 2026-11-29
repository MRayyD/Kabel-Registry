from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import READERS, STAFF, require_roles
from ..domain import Role
from ..models import Operator, Pole, Segment, User
from ..schemas import (
    ClaimWindowUpdate,
    OperatorCreate,
    OperatorOut,
    OperatorUpdate,
    SegmentCreate,
    SegmentOut,
)
from ..services.registry import audit, bump_revision

router = APIRouter(tags=["master"])


@router.post("/operators", response_model=OperatorOut, status_code=201)
def create_operator(body: OperatorCreate, db: Session = Depends(get_db), user: User = Depends(require_roles())):
    op = Operator(name=body.name.strip(), kind=body.kind, aliases=[a.strip() for a in body.aliases if a.strip()], contact=body.contact)
    db.add(op)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Nama operator sudah ada.")
    audit(db, user, "operator.create", "operator", op.id)
    db.commit()
    return op


@router.get("/operators", response_model=list[OperatorOut])
def list_operators(db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS, Role.OPERATOR, Role.SERVICE))):
    return list(db.scalars(select(Operator).order_by(Operator.name)))


@router.patch("/operators/{operator_id}", response_model=OperatorOut)
def update_operator(operator_id: int, body: OperatorUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    op = db.get(Operator, operator_id)
    if op is None:
        raise HTTPException(404, "Operator tidak ditemukan.")
    if body.aliases is not None:
        op.aliases = [a.strip() for a in body.aliases if a.strip()]
    if body.contact is not None:
        op.contact = body.contact
    audit(db, user, "operator.update", "operator", op.id)
    db.commit()
    return op


@router.post("/segments", response_model=SegmentOut, status_code=201)
def create_segment(body: SegmentCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    _check_window(body.claim_window_start, body.claim_window_end)
    seg = Segment(name=body.name.strip(), claim_window_start=body.claim_window_start, claim_window_end=body.claim_window_end)
    db.add(seg)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Nama ruas sudah ada.")
    audit(db, user, "segment.create", "segment", seg.id)
    db.commit()
    return seg


@router.get("/segments", response_model=list[SegmentOut])
def list_segments(db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS, Role.OPERATOR))):
    return list(db.scalars(select(Segment).order_by(Segment.name)))


@router.put("/segments/{segment_id}/claim-window", response_model=SegmentOut)
def set_claim_window(segment_id: int, body: ClaimWindowUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    seg = db.get(Segment, segment_id)
    if seg is None:
        raise HTTPException(404, "Ruas tidak ditemukan.")
    _check_window(body.claim_window_start, body.claim_window_end)
    seg.claim_window_start = body.claim_window_start
    seg.claim_window_end = body.claim_window_end
    # Mengubah jendela klaim mengubah dasar klasifikasi: semua tiang di ruas ini perlu verifikasi ulang.
    for pole in db.scalars(select(Pole).where(Pole.segment_id == seg.id)):
        bump_revision(pole)
    audit(db, user, "segment.claim_window", "segment", seg.id, {"end": str(body.claim_window_end)})
    db.commit()
    return seg


def _check_window(start, end):
    if start and end and end <= start:
        raise HTTPException(422, "Akhir jendela klaim harus setelah awalnya.")
