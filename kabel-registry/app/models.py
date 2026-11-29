from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, utcnow
from .domain import (
    Assertion,
    ClaimState,
    ClaimStatus,
    DisputeStatus,
    EvidenceType,
    HazardStatus,
    Lighting,
    ObservedCondition,
    PoleType,
    Role,
    Severity,
)


def _enum(e, length: int = 32):
    return Enum(e, native_enum=False, length=length, values_callable=lambda x: [m.value for m in x])


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role))
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("operators.id"))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Operator(Base):
    __tablename__ = "operators"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[str] = mapped_column(String(32), default="other")  # major_isp, small_isp, community, other
    aliases: Mapped[list] = mapped_column(JSON, default=list)  # variasi tulisan label di lapangan
    contact: Mapped[str | None] = mapped_column(String(255))


class Segment(Base):
    """Ruas jalan. Jendela klaim berlaku per ruas."""

    __tablename__ = "segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    claim_window_start: Mapped[datetime | None] = mapped_column(DateTime)
    claim_window_end: Mapped[datetime | None] = mapped_column(DateTime)


class Pole(Base):
    __tablename__ = "poles"
    __table_args__ = (Index("ix_poles_latlon", "latitude", "longitude"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    pole_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # shortcut: lat/lon biasa + indeks, bukan PostGIS; pindah ke geography(Point) bila perlu query jarak/poligon di basis data.
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    segment_id: Mapped[int | None] = mapped_column(ForeignKey("segments.id"), index=True)
    pole_type: Mapped[PoleType] = mapped_column(_enum(PoleType), default=PoleType.OTHER)
    street_name: Mapped[str | None] = mapped_column(String(160))
    notes: Mapped[str | None] = mapped_column(Text)

    # Verifikasi: record dianggap human verified bila verified_revision == revision.
    revision: Mapped[int] = mapped_column(Integer, default=1)
    verified_revision: Mapped[int | None] = mapped_column(Integer)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    segment: Mapped[Segment | None] = relationship()
    bundles: Mapped[list["Bundle"]] = relationship(back_populates="pole", order_by="Bundle.id")


class Bundle(Base):
    """Satu bundel kabel pada satu tiang. Unit klasifikasi dan unit klaim."""

    __tablename__ = "bundles"
    id: Mapped[int] = mapped_column(primary_key=True)
    pole_id: Mapped[int] = mapped_column(ForeignKey("poles.id"), index=True)
    label_text: Mapped[str | None] = mapped_column(String(255))
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    owner_operator_id: Mapped[int | None] = mapped_column(ForeignKey("operators.id"))
    owner_source: Mapped[str | None] = mapped_column(String(16))  # ocr | manual
    owner_match_confidence: Mapped[float | None] = mapped_column(Float)
    observed_condition: Mapped[ObservedCondition] = mapped_column(
        _enum(ObservedCondition), default=ObservedCondition.UNKNOWN
    )
    cable_count: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    pole: Mapped[Pole] = relationship(back_populates="bundles")
    owner: Mapped[Operator | None] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="bundle", order_by="Evidence.id")
    claims: Mapped[list["Claim"]] = relationship(back_populates="bundle", order_by="Claim.id")
    disputes: Mapped[list["Dispute"]] = relationship(back_populates="bundle", order_by="Dispute.id")


class Capture(Base):
    __tablename__ = "captures"
    id: Mapped[int] = mapped_column(primary_key=True)
    pole_id: Mapped[int] = mapped_column(ForeignKey("poles.id"), index=True)
    photo_path: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    content_type: Mapped[str] = mapped_column(String(32))
    size_bytes: Mapped[int] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    lighting: Mapped[Lighting] = mapped_column(_enum(Lighting), default=Lighting.DAY)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    detections: Mapped[list["Detection"]] = relationship(back_populates="capture")


class Detection(Base):
    """Hasil model CV/OCR. Bersifat masukan, tidak pernah menjadi dasar tunggal keputusan."""

    __tablename__ = "detections"
    id: Mapped[int] = mapped_column(primary_key=True)
    capture_id: Mapped[int] = mapped_column(ForeignKey("captures.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # pole | fat | bundle | label
    x: Mapped[float | None] = mapped_column(Float)  # bbox ternormalisasi 0..1
    y: Mapped[float | None] = mapped_column(Float)
    w: Mapped[float | None] = mapped_column(Float)
    h: Mapped[float | None] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    ocr_text: Mapped[str | None] = mapped_column(String(255))
    model_version: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    capture: Mapped[Capture] = relationship(back_populates="detections")


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    bundle_id: Mapped[int] = mapped_column(ForeignKey("bundles.id"), index=True)
    type: Mapped[EvidenceType] = mapped_column(_enum(EvidenceType))
    assertion: Mapped[Assertion] = mapped_column(_enum(Assertion))
    detail: Mapped[str | None] = mapped_column(Text)
    capture_id: Mapped[int | None] = mapped_column(ForeignKey("captures.id"))
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    bundle: Mapped[Bundle] = relationship(back_populates="evidence")


class Claim(Base):
    """Klaim operator per bundel, disertai bukti pelanggan/port dan tanggal migrasi."""

    __tablename__ = "claims"
    id: Mapped[int] = mapped_column(primary_key=True)
    bundle_id: Mapped[int] = mapped_column(ForeignKey("bundles.id"), index=True)
    operator_id: Mapped[int] = mapped_column(ForeignKey("operators.id"))
    declared_state: Mapped[ClaimState] = mapped_column(_enum(ClaimState))
    proof: Mapped[str | None] = mapped_column(Text)
    migration_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[ClaimStatus] = mapped_column(_enum(ClaimStatus), default=ClaimStatus.SUBMITTED)
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)

    bundle: Mapped[Bundle] = relationship(back_populates="claims")
    operator: Mapped[Operator] = relationship()


class Dispute(Base):
    """Sanggahan operator terhadap status sebuah bundel. Selama terbuka, bundel tidak boleh diusulkan turun."""

    __tablename__ = "disputes"
    id: Mapped[int] = mapped_column(primary_key=True)
    bundle_id: Mapped[int] = mapped_column(ForeignKey("bundles.id"), index=True)
    operator_id: Mapped[int] = mapped_column(ForeignKey("operators.id"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[DisputeStatus] = mapped_column(_enum(DisputeStatus), default=DisputeStatus.OPEN)
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)

    bundle: Mapped[Bundle] = relationship(back_populates="disputes")


class Hazard(Base):
    """Kabel menjuntai ke badan jalan. Ditangani sebagai urusan keselamatan, di luar klasifikasi."""

    __tablename__ = "hazards"
    id: Mapped[int] = mapped_column(primary_key=True)
    pole_id: Mapped[int | None] = mapped_column(ForeignKey("poles.id"), index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[Severity] = mapped_column(_enum(Severity), default=Severity.MEDIUM)
    source: Mapped[str] = mapped_column(String(32), default="officer")  # officer | lapor | 112 | other
    external_ref: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[HazardStatus] = mapped_column(_enum(HazardStatus), default=HazardStatus.OPEN)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class Verification(Base):
    __tablename__ = "verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    pole_id: Mapped[int] = mapped_column(ForeignKey("poles.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    verified_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict] = mapped_column(JSON)  # snapshot klasifikasi saat verifikasi
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
