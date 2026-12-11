from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from ..config import get_settings
from ..db import get_db, utcnow
from ..deps import READERS, STAFF, current_user, require_roles
from ..domain import HazardStatus, Lighting, Role
from ..models import Bundle, Capture, Detection, Evidence, Hazard, Operator, Pole, Segment, User
from ..presenters import bundle_out, pole_brief, pole_out, pole_query
from ..schemas import (
    BundleCreate,
    BundleOut,
    BundleUpdate,
    CaptureOut,
    DetectionsIn,
    EvidenceCreate,
    EvidenceOut,
    PoleBrief,
    PoleCreate,
    PoleOut,
    to_naive_utc,
)
from ..services.geo import bbox_around, haversine_m
from ..services.owner_resolver import resolve_owner
from ..services.registry import audit, bump_revision, classify, operator_aliases
from ..storage import InvalidImage, LocalStorage, get_storage

router = APIRouter(tags=["poles"])


class DetectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    capture_id: int
    kind: str
    confidence: float
    x: float | None
    y: float | None
    w: float | None
    h: float | None
    ocr_text: str | None
    model_version: str | None


# ---- helper ---------------------------------------------------------------
def _load_pole(db: Session, pole_id: int) -> Pole:
    pole = db.scalar(pole_query().where(Pole.id == pole_id))
    if pole is None:
        raise HTTPException(404, "Tiang tidak ditemukan.")
    return pole


def _load_bundle(db: Session, bundle_id: int) -> Bundle:
    bundle = db.scalar(
        select(Bundle)
        .options(
            selectinload(Bundle.evidence),
            selectinload(Bundle.claims),
            selectinload(Bundle.disputes),
            joinedload(Bundle.pole).selectinload(Pole.segment),
        )
        .where(Bundle.id == bundle_id)
    )
    if bundle is None:
        raise HTTPException(404, "Bundel tidak ditemukan.")
    return bundle


# ---- tiang ----------------------------------------------------------------
@router.post("/poles", response_model=PoleOut, status_code=201)
def create_pole(body: PoleCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    if body.segment_id is not None and db.get(Segment, body.segment_id) is None:
        raise HTTPException(422, "Ruas tidak ditemukan.")
    pole = Pole(**body.model_dump(), created_by=user.id)
    pole.pole_code = pole.pole_code.strip()
    db.add(pole)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "ID tiang sudah terdaftar.")
    audit(db, user, "pole.create", "pole", pole.id, {"pole_code": pole.pole_code})
    db.commit()
    return pole_out(_load_pole(db, pole.id), utcnow())


@router.get("/poles", response_model=list[PoleBrief])
def list_poles(
    segment_id: int | None = None,
    klass: str | None = Query(None, pattern="^(pending|green|yellow|red)$"),
    min_lat: float | None = None,
    min_lon: float | None = None,
    max_lat: float | None = None,
    max_lon: float | None = None,
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READERS)),
):
    q = pole_query().order_by(Pole.id)
    if segment_id is not None:
        q = q.where(Pole.segment_id == segment_id)
    if None not in (min_lat, min_lon, max_lat, max_lon):
        q = q.where(Pole.latitude.between(min_lat, max_lat), Pole.longitude.between(min_lon, max_lon))
    now = utcnow()
    briefs = [pole_brief(p, now) for p in db.scalars(q)]
    if klass:
        briefs = [b for b in briefs if b.klass.value == klass]
    return briefs[offset : offset + limit]


@router.get("/poles/nearby", response_model=list[PoleBrief])
def nearby_poles(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_m: float = Query(50, gt=0, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*STAFF)),
):
    """Kandidat tiang di sekitar titik. Dipakai aplikasi petugas karena beberapa tiang bisa berdiri sangat berdekatan."""
    min_lat, min_lon, max_lat, max_lon = bbox_around(lat, lon, radius_m)
    q = pole_query().where(Pole.latitude.between(min_lat, max_lat), Pole.longitude.between(min_lon, max_lon))
    now = utcnow()
    out = []
    for p in db.scalars(q):
        d = haversine_m(lat, lon, p.latitude, p.longitude)
        if d <= radius_m:
            out.append(pole_brief(p, now, distance_m=round(d, 1)))
    return sorted(out, key=lambda b: b.distance_m)


@router.get("/poles/queue", response_model=list[PoleBrief])
def verification_queue(
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*STAFF)),
):
    """Antrean verifikasi. Urutan: ada aduan keselamatan terbuka, keyakinan deteksi terendah, lalu yang terlama."""
    min_conf = dict(
        db.execute(
            select(Capture.pole_id, func.min(Detection.confidence))
            .join(Detection, Detection.capture_id == Capture.id)
            .group_by(Capture.pole_id)
        ).all()
    )
    hazard_poles = set(
        db.scalars(select(Hazard.pole_id).where(Hazard.status == HazardStatus.OPEN, Hazard.pole_id.is_not(None)))
    )
    now = utcnow()
    rows = []
    for p in db.scalars(pole_query()):
        b = pole_brief(p, now, min_conf=min_conf.get(p.id), has_hazard=p.id in hazard_poles)
        if not b.human_verified:
            rows.append((p, b))
    rows.sort(
        key=lambda r: (
            0 if r[1].has_open_hazard else 1,
            r[1].min_detection_confidence if r[1].min_detection_confidence is not None else 9.0,
            r[0].created_at,
        )
    )
    return [b for _, b in rows[:limit]]


@router.get("/poles/{pole_id}", response_model=PoleOut)
def get_pole(pole_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS))):
    return pole_out(_load_pole(db, pole_id), utcnow())


# ---- bundel ---------------------------------------------------------------
@router.post("/poles/{pole_id}/bundles", response_model=BundleOut, status_code=201)
def create_bundle(pole_id: int, body: BundleCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    pole = _load_pole(db, pole_id)
    bundle = Bundle(
        pole_id=pole.id,
        label_text=body.label_text,
        ocr_confidence=body.ocr_confidence,
        observed_condition=body.observed_condition,
        cable_count=body.cable_count,
        notes=body.notes,
    )
    if body.owner_operator_id is not None:
        if db.get(Operator, body.owner_operator_id) is None:
            raise HTTPException(422, "Operator tidak ditemukan.")
        bundle.owner_operator_id = body.owner_operator_id
        bundle.owner_source = "manual"
    elif body.label_text:
        s = get_settings()
        match = resolve_owner(body.label_text, body.ocr_confidence, operator_aliases(db), s.owner_accept_threshold, s.owner_min_gap)
        bundle.owner_match_confidence = match.confidence
        if match.operator_id is not None:
            bundle.owner_operator_id = match.operator_id
            bundle.owner_source = "ocr"
    db.add(bundle)
    bump_revision(pole)
    db.flush()
    audit(db, user, "bundle.create", "bundle", bundle.id, {"pole_id": pole.id, "owner_source": bundle.owner_source})
    db.commit()
    bundle = _load_bundle(db, bundle.id)
    return bundle_out(bundle, classify(bundle))


@router.get("/bundles/{bundle_id}", response_model=BundleOut)
def get_bundle(bundle_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS))):
    bundle = _load_bundle(db, bundle_id)
    return bundle_out(bundle, classify(bundle))


@router.patch("/bundles/{bundle_id}", response_model=BundleOut)
def update_bundle(bundle_id: int, body: BundleUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    bundle = _load_bundle(db, bundle_id)
    fields = body.model_fields_set
    if "owner_operator_id" in fields:
        if body.owner_operator_id is not None and db.get(Operator, body.owner_operator_id) is None:
            raise HTTPException(422, "Operator tidak ditemukan.")
        bundle.owner_operator_id = body.owner_operator_id
        bundle.owner_source = "manual" if body.owner_operator_id is not None else None
    if "observed_condition" in fields and body.observed_condition is not None:
        bundle.observed_condition = body.observed_condition
    if "cable_count" in fields:
        bundle.cable_count = body.cable_count
    if "notes" in fields:
        bundle.notes = body.notes
    bump_revision(bundle.pole)
    audit(db, user, "bundle.update", "bundle", bundle.id, {"fields": sorted(fields)})
    db.commit()
    bundle = _load_bundle(db, bundle.id)
    return bundle_out(bundle, classify(bundle))


@router.post("/bundles/{bundle_id}/evidence", response_model=EvidenceOut, status_code=201)
def add_evidence(bundle_id: int, body: EvidenceCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(*STAFF))):
    bundle = _load_bundle(db, bundle_id)
    if body.capture_id is not None:
        cap = db.get(Capture, body.capture_id)
        if cap is None or cap.pole_id != bundle.pole_id:
            raise HTTPException(422, "Foto bukti harus berasal dari tiang yang sama.")
    ev = Evidence(
        bundle_id=bundle.id, type=body.type, assertion=body.assertion, detail=body.detail,
        capture_id=body.capture_id, recorded_by=user.id,
    )
    db.add(ev)
    bump_revision(bundle.pole)
    db.flush()
    audit(db, user, "evidence.add", "evidence", ev.id, {"bundle_id": bundle.id, "type": body.type.value, "assertion": body.assertion.value})
    db.commit()
    return ev


@router.get("/bundles/{bundle_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(bundle_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READERS))):
    return _load_bundle(db, bundle_id).evidence


# ---- foto dan deteksi -----------------------------------------------------
@router.post("/poles/{pole_id}/captures", response_model=CaptureOut, status_code=201)
async def upload_capture(
    pole_id: int,
    photo: UploadFile = File(...),
    latitude: float | None = Form(None, ge=-90, le=90),
    longitude: float | None = Form(None, ge=-180, le=180),
    taken_at: datetime | None = Form(None),
    lighting: Lighting = Form(Lighting.DAY),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*STAFF)),
    storage: LocalStorage = Depends(get_storage),
):
    pole = db.get(Pole, pole_id)
    if pole is None:
        raise HTTPException(404, "Tiang tidak ditemukan.")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = await photo.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"Ukuran foto melebihi {get_settings().max_upload_mb} MB.")
    try:
        rel, digest, content_type = storage.save(data)
    except InvalidImage as e:
        raise HTTPException(415, str(e))
    cap = Capture(
        pole_id=pole.id, photo_path=rel, sha256=digest, content_type=content_type, size_bytes=len(data),
        latitude=latitude, longitude=longitude, taken_at=to_naive_utc(taken_at), lighting=lighting, uploaded_by=user.id,
    )
    db.add(cap)
    db.flush()
    audit(db, user, "capture.upload", "capture", cap.id, {"pole_id": pole.id, "lighting": lighting.value})
    db.commit()
    return cap


@router.get("/poles/{pole_id}/captures", response_model=list[CaptureOut])
def list_captures(pole_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.SERVICE, *READERS))):
    """Galeri foto satu tiang, untuk dashboard dan layanan model."""
    if db.get(Pole, pole_id) is None:
        raise HTTPException(404, "Tiang tidak ditemukan.")
    return list(db.scalars(select(Capture).where(Capture.pole_id == pole_id).order_by(Capture.id)))


@router.get("/captures/{capture_id}", response_model=CaptureOut)
def get_capture(capture_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cap = db.get(Capture, capture_id)
    if cap is None:
        raise HTTPException(404, "Foto tidak ditemukan.")
    return cap


@router.get("/captures/{capture_id}/photo")
def get_photo(capture_id: int, db: Session = Depends(get_db), user: User = Depends(current_user), storage: LocalStorage = Depends(get_storage)):
    cap = db.get(Capture, capture_id)
    if cap is None:
        raise HTTPException(404, "Foto tidak ditemukan.")
    try:
        path = storage.resolve(cap.photo_path)
    except FileNotFoundError:
        raise HTTPException(404, "Berkas foto tidak ditemukan.")
    if not path.exists():
        raise HTTPException(404, "Berkas foto tidak ditemukan.")
    return FileResponse(path, media_type=cap.content_type)


@router.post("/captures/{capture_id}/detections", response_model=list[DetectionOut], status_code=201)
def add_detections(
    capture_id: int,
    body: DetectionsIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.SERVICE, Role.OFFICER)),
):
    """Menyimpan keluaran model CV/OCR. Deteksi hanya masukan dan tidak pernah dihitung sebagai bukti."""
    if db.get(Capture, capture_id) is None:
        raise HTTPException(404, "Foto tidak ditemukan.")
    rows = [Detection(capture_id=capture_id, model_version=body.model_version, **d.model_dump()) for d in body.detections]
    db.add_all(rows)
    db.flush()
    audit(db, user, "detections.add", "capture", capture_id, {"count": len(rows), "model": body.model_version})
    db.commit()
    return rows


@router.get("/captures/{capture_id}/detections", response_model=list[DetectionOut])
def list_detections(capture_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.SERVICE, *READERS))):
    return list(db.scalars(select(Detection).where(Detection.capture_id == capture_id).order_by(Detection.id)))
