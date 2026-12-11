"""Enum domain. Dipakai bersama oleh model basis data, skema API, dan mesin klasifikasi."""
from enum import Enum


class Role(str, Enum):
    ADMIN = "admin"
    OFFICER = "officer"  # petugas Diskominfo / tim lapangan
    OPERATOR = "operator"  # pengguna portal klaim operator/ISP
    VIEWER = "viewer"  # hanya membaca dashboard
    SERVICE = "service"  # layanan model CV/OCR


class PoleType(str, Enum):
    PLN = "pln"
    OLD = "old"
    ISP_IRON = "isp_iron"
    OTHER = "other"


class Lighting(str, Enum):
    DAY = "day"
    NIGHT = "night"


class EvidenceType(str, Enum):
    OPERATOR_DECLARATION = "operator_declaration"
    PHYSICAL_TERMINATION = "physical_termination"
    OPTICAL_CHECK = "optical_check"


class Assertion(str, Enum):
    ALIVE = "alive"  # kabel masih dipakai
    DEAD = "dead"  # kabel tidak dipakai / terbengkalai


class Source(str, Enum):
    """Kategori sumber bukti yang dianggap independen satu sama lain."""

    OPERATOR = "operator"
    PHYSICAL = "physical"
    OPTICAL = "optical"
    WINDOW = "window"  # sistem: jendela klaim lewat tanpa klaim


class ObservedCondition(str, Enum):
    UNKNOWN = "unknown"
    ABANDONED = "abandoned"
    DARK = "dark"  # kabel gelap: tidak boleh diturunkan
    BACKUP = "backup"  # kabel cadangan: tidak boleh diturunkan


class ClaimState(str, Enum):
    ACTIVE = "active"
    MIGRATING = "migrating"
    BACKUP = "backup"
    DARK = "dark"
    INACTIVE = "inactive"


class ClaimStatus(str, Enum):
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class DisputeStatus(str, Enum):
    OPEN = "open"
    RESOLVED = "resolved"


class HazardStatus(str, Enum):
    OPEN = "open"
    RESOLVED = "resolved"


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Klass(str, Enum):
    PENDING = "pending"  # belum human verified
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"
