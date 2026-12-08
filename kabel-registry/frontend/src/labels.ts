import type {
  Assertion,
  ClaimState,
  ClaimStatus,
  DisputeStatus,
  EvidenceType,
  HazardSource,
  Klass,
  Lighting,
  ObservedCondition,
  PoleType,
  Role,
  Severity,
} from "./types";

export const KLASS_LABEL: Record<Klass, string> = {
  green: "Hijau",
  yellow: "Kuning",
  red: "Merah",
  pending: "Menunggu verifikasi",
};

export const KLASS_MEANING: Record<Klass, string> = {
  green: "Layak diusulkan turun",
  yellow: "Ditahan, kabel aktif",
  red: "Antrean klaim, jangan dipotong",
  pending: "Belum diverifikasi petugas",
};

export const KLASS_COLOR: Record<Klass, string> = {
  green: "#2e7d4f",
  yellow: "#c99a1e",
  red: "#b8402e",
  pending: "#8b8f96",
};

export const KLASS_ORDER: Klass[] = ["green", "yellow", "red", "pending"];

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Admin",
  officer: "Petugas",
  operator: "Operator",
  viewer: "Pemantau",
  service: "Layanan model",
};

export const POLE_TYPE_LABEL: Record<PoleType, string> = {
  pln: "Tiang PLN",
  old: "Tiang lama",
  isp_iron: "Tiang besi ISP",
  other: "Lainnya",
};

export const CONDITION_LABEL: Record<ObservedCondition, string> = {
  unknown: "Belum diketahui",
  abandoned: "Terbengkalai",
  dark: "Gelap",
  backup: "Cadangan",
};

export const CONDITION_HINT: Record<ObservedCondition, string> = {
  unknown: "Belum ada pengamatan kondisi.",
  abandoned: "Tidak tersambung ke perangkat mana pun. Satu-satunya kondisi yang boleh hijau.",
  dark: "Tidak ada cahaya, tetapi masih tersambung. Tidak boleh diturunkan.",
  backup: "Disiapkan operator untuk pemulihan. Tidak boleh diturunkan.",
};

export const EVIDENCE_LABEL: Record<EvidenceType, string> = {
  operator_declaration: "Deklarasi operator",
  physical_termination: "Bukti fisik terminasi",
  optical_check: "Cek optik di FAT/ODP",
};

export const ASSERTION_LABEL: Record<Assertion, string> = {
  alive: "Masih dipakai",
  dead: "Tidak dipakai",
};

export const CLAIM_STATE_LABEL: Record<ClaimState, string> = {
  active: "Aktif",
  migrating: "Sedang migrasi",
  backup: "Cadangan",
  dark: "Gelap",
  inactive: "Tidak aktif",
};

export const CLAIM_STATUS_LABEL: Record<ClaimStatus, string> = {
  submitted: "Menunggu tinjauan",
  accepted: "Diterima",
  rejected: "Ditolak",
};

export const DISPUTE_STATUS_LABEL: Record<DisputeStatus, string> = {
  open: "Terbuka",
  resolved: "Selesai",
};

export const SEVERITY_LABEL: Record<Severity, string> = {
  high: "Tinggi",
  medium: "Sedang",
  low: "Rendah",
};

export const HAZARD_SOURCE_LABEL: Record<HazardSource, string> = {
  officer: "Petugas",
  lapor: "Lapor!",
  "112": "Layanan 112",
  other: "Lainnya",
};

export const LIGHTING_LABEL: Record<Lighting, string> = { day: "Siang", night: "Malam" };

export const OWNER_SOURCE_LABEL: Record<string, string> = {
  ocr: "dari label (OCR)",
  manual: "diisi petugas",
  claim: "dari klaim diterima",
};

export const OPERATOR_KIND_LABEL: Record<string, string> = {
  major_isp: "ISP besar",
  small_isp: "ISP kecil",
  community: "RT/RW net",
  other: "Lainnya",
};

export const DETECTION_LABEL: Record<string, string> = {
  pole: "Tiang",
  fat: "Kotak FAT",
  bundle: "Bundel",
  label: "Label",
};

// Ambang dari backend (app/config.py). Dipakai untuk menandai, bukan memutuskan.
export const LOW_CONFIDENCE = 0.6;
export const OWNER_ACCEPT = 0.7;
