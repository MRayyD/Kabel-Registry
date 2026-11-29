from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .domain import (
    Assertion,
    ClaimState,
    ClaimStatus,
    DisputeStatus,
    EvidenceType,
    HazardStatus,
    Klass,
    Lighting,
    ObservedCondition,
    PoleType,
    Role,
    Severity,
)


def to_naive_utc(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is not None:
        return v.astimezone(timezone.utc).replace(tzinfo=None)
    return v


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- Auth & pengguna -------------------------------------------------------
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=72)
    role: Role
    operator_id: int | None = None


class UserOut(ORM):
    id: int
    email: str
    name: str
    role: Role
    operator_id: int | None


# ---- Master data -----------------------------------------------------------
class OperatorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    kind: str = Field(default="other", max_length=32)
    aliases: list[str] = []
    contact: str | None = None


class OperatorUpdate(BaseModel):
    aliases: list[str] | None = None
    contact: str | None = None


class OperatorOut(ORM):
    id: int
    name: str
    kind: str
    aliases: list[str]
    contact: str | None


class SegmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    claim_window_start: datetime | None = None
    claim_window_end: datetime | None = None

    _norm = field_validator("claim_window_start", "claim_window_end")(to_naive_utc)


class ClaimWindowUpdate(BaseModel):
    claim_window_start: datetime | None = None
    claim_window_end: datetime | None = None

    _norm = field_validator("claim_window_start", "claim_window_end")(to_naive_utc)


class SegmentOut(ORM):
    id: int
    name: str
    claim_window_start: datetime | None
    claim_window_end: datetime | None


# ---- Tiang, bundel, bukti --------------------------------------------------
class PoleCreate(BaseModel):
    pole_code: str = Field(min_length=1, max_length=64)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    segment_id: int | None = None
    pole_type: PoleType = PoleType.OTHER
    street_name: str | None = None
    notes: str | None = None


class ClassificationOut(BaseModel):
    klass: Klass
    provisional: Klass
    reasons: list[str]
    actions: list[str]
    needs_optical_check: bool
    blocked_by_dispute: bool
    proposable_for_removal: bool


class BundleCreate(BaseModel):
    label_text: str | None = Field(default=None, max_length=255)
    ocr_confidence: float | None = Field(default=None, ge=0, le=1)
    owner_operator_id: int | None = None  # isian manual petugas, menimpa hasil OCR
    observed_condition: ObservedCondition = ObservedCondition.UNKNOWN
    cable_count: int | None = Field(default=None, ge=0)
    notes: str | None = None


class BundleUpdate(BaseModel):
    owner_operator_id: int | None = None
    observed_condition: ObservedCondition | None = None
    cable_count: int | None = Field(default=None, ge=0)
    notes: str | None = None


class BundleOut(BaseModel):
    id: int
    pole_id: int
    label_text: str | None
    ocr_confidence: float | None
    owner_operator_id: int | None
    owner_source: str | None
    owner_match_confidence: float | None
    observed_condition: ObservedCondition
    cable_count: int | None
    notes: str | None
    classification: ClassificationOut | None = None


class EvidenceCreate(BaseModel):
    type: EvidenceType
    assertion: Assertion
    detail: str | None = None
    capture_id: int | None = None


class EvidenceOut(ORM):
    id: int
    bundle_id: int
    type: EvidenceType
    assertion: Assertion
    detail: str | None
    capture_id: int | None
    created_at: datetime


class CaptureOut(ORM):
    id: int
    pole_id: int
    sha256: str
    content_type: str
    size_bytes: int
    latitude: float | None
    longitude: float | None
    taken_at: datetime | None
    lighting: Lighting
    created_at: datetime


class DetectionIn(BaseModel):
    kind: str = Field(pattern="^(pole|fat|bundle|label)$")
    confidence: float = Field(ge=0, le=1)
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    w: float | None = Field(default=None, ge=0, le=1)
    h: float | None = Field(default=None, ge=0, le=1)
    ocr_text: str | None = Field(default=None, max_length=255)


class DetectionsIn(BaseModel):
    model_version: str | None = Field(default=None, max_length=64)
    detections: list[DetectionIn] = Field(max_length=500)


class PoleOut(BaseModel):
    id: int
    pole_code: str
    latitude: float
    longitude: float
    segment_id: int | None
    pole_type: PoleType
    street_name: str | None
    notes: str | None
    revision: int
    human_verified: bool
    verified_at: datetime | None
    klass: Klass
    provisional: Klass
    bundles: list[BundleOut] = []


class PoleBrief(BaseModel):
    id: int
    pole_code: str
    latitude: float
    longitude: float
    segment_id: int | None
    human_verified: bool
    klass: Klass
    provisional: Klass
    bundle_count: int
    min_detection_confidence: float | None = None
    has_open_hazard: bool = False
    distance_m: float | None = None


# ---- Alur kerja ------------------------------------------------------------
class VerifyIn(BaseModel):
    notes: str | None = None


class VerificationOut(ORM):
    id: int
    pole_id: int
    revision: int
    verified_by: int
    notes: str | None
    result: dict
    created_at: datetime


class ClaimCreate(BaseModel):
    declared_state: ClaimState
    proof: str | None = Field(default=None, description="Bukti pelanggan/port yang dilayani kabel ini")
    migration_date: date | None = None
    operator_id: int | None = Field(default=None, description="Wajib diisi bila diajukan oleh admin/petugas")


class ClaimReview(BaseModel):
    accept: bool
    note: str | None = None


class ClaimOut(ORM):
    id: int
    bundle_id: int
    operator_id: int
    declared_state: ClaimState
    proof: str | None
    migration_date: date | None
    status: ClaimStatus
    review_note: str | None
    created_at: datetime
    reviewed_at: datetime | None


class DisputeCreate(BaseModel):
    reason: str = Field(min_length=3)
    operator_id: int | None = None


class DisputeResolve(BaseModel):
    note: str = Field(min_length=1)


class DisputeOut(ORM):
    id: int
    bundle_id: int
    operator_id: int
    reason: str
    status: DisputeStatus
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None


class HazardCreate(BaseModel):
    pole_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    description: str = Field(min_length=3)
    severity: Severity = Severity.MEDIUM
    source: str = Field(default="officer", pattern="^(officer|lapor|112|other)$")
    external_ref: str | None = None


class HazardOut(ORM):
    id: int
    pole_id: int | None
    latitude: float | None
    longitude: float | None
    description: str
    severity: Severity
    source: str
    external_ref: str | None
    status: HazardStatus
    created_at: datetime
    resolved_at: datetime | None
