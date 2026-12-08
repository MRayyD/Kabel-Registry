// Cerminan skema backend (app/schemas.py). Tanggal dari backend berupa UTC tanpa zona waktu.

export type Role = "admin" | "officer" | "operator" | "viewer" | "service";
export type Klass = "pending" | "green" | "yellow" | "red";
export type PoleType = "pln" | "old" | "isp_iron" | "other";
export type Lighting = "day" | "night";
export type EvidenceType = "operator_declaration" | "physical_termination" | "optical_check";
export type Assertion = "alive" | "dead";
export type ObservedCondition = "unknown" | "abandoned" | "dark" | "backup";
export type ClaimState = "active" | "migrating" | "backup" | "dark" | "inactive";
export type ClaimStatus = "submitted" | "accepted" | "rejected";
export type DisputeStatus = "open" | "resolved";
export type HazardStatus = "open" | "resolved";
export type Severity = "low" | "medium" | "high";
export type HazardSource = "officer" | "lapor" | "112" | "other";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  operator_id: number | null;
}

export interface Operator {
  id: number;
  name: string;
  kind: string;
  aliases: string[];
  contact: string | null;
}

export interface Segment {
  id: number;
  name: string;
  claim_window_start: string | null;
  claim_window_end: string | null;
}

export interface Classification {
  klass: Klass;
  provisional: Klass;
  reasons: string[];
  actions: string[];
  needs_optical_check: boolean;
  blocked_by_dispute: boolean;
  proposable_for_removal: boolean;
}

export interface Bundle {
  id: number;
  pole_id: number;
  label_text: string | null;
  ocr_confidence: number | null;
  owner_operator_id: number | null;
  owner_source: "ocr" | "manual" | "claim" | null;
  owner_match_confidence: number | null;
  observed_condition: ObservedCondition;
  cable_count: number | null;
  notes: string | null;
  classification: Classification | null;
}

export interface Pole {
  id: number;
  pole_code: string;
  latitude: number;
  longitude: number;
  segment_id: number | null;
  pole_type: PoleType;
  street_name: string | null;
  notes: string | null;
  revision: number;
  human_verified: boolean;
  verified_at: string | null;
  klass: Klass;
  provisional: Klass;
  bundles: Bundle[];
}

export interface PoleBrief {
  id: number;
  pole_code: string;
  latitude: number;
  longitude: number;
  segment_id: number | null;
  human_verified: boolean;
  klass: Klass;
  provisional: Klass;
  bundle_count: number;
  min_detection_confidence: number | null;
  has_open_hazard: boolean;
  distance_m: number | null;
}

export interface Evidence {
  id: number;
  bundle_id: number;
  type: EvidenceType;
  assertion: Assertion;
  detail: string | null;
  capture_id: number | null;
  created_at: string;
}

export interface Capture {
  id: number;
  pole_id: number;
  sha256: string;
  content_type: string;
  size_bytes: number;
  latitude: number | null;
  longitude: number | null;
  taken_at: string | null;
  lighting: Lighting;
  created_at: string;
}

export interface Detection {
  id: number;
  capture_id: number;
  kind: "pole" | "fat" | "bundle" | "label";
  confidence: number;
  x: number | null;
  y: number | null;
  w: number | null;
  h: number | null;
  ocr_text: string | null;
  model_version: string | null;
}

export interface Verification {
  id: number;
  pole_id: number;
  revision: number;
  verified_by: number;
  notes: string | null;
  result: { pole_class: Klass; bundles: { bundle_id: number; klass: Klass; reasons: string[] }[] };
  created_at: string;
}

export interface Claim {
  id: number;
  bundle_id: number;
  operator_id: number;
  declared_state: ClaimState;
  proof: string | null;
  migration_date: string | null;
  status: ClaimStatus;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface Dispute {
  id: number;
  bundle_id: number;
  operator_id: number;
  reason: string;
  status: DisputeStatus;
  resolution_note: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface Hazard {
  id: number;
  pole_id: number | null;
  latitude: number | null;
  longitude: number | null;
  description: string;
  severity: Severity;
  source: HazardSource;
  external_ref: string | null;
  status: HazardStatus;
  created_at: string;
  resolved_at: string | null;
}

export interface Summary {
  poles_total: number;
  poles_human_verified: number;
  poles_by_class: Record<Klass, number>;
  bundles_by_class: Record<Klass, number>;
  bundles_proposable_for_removal: number;
  bundles_needing_optical_check: number;
  bundles_blocked_by_dispute: number;
  captures_by_lighting: Partial<Record<Lighting, number>>;
  claims_awaiting_review: number;
  disputes_open: number;
  hazards_open: number;
}

export interface CutListItem {
  bundle_id: number;
  pole_id: number;
  pole_code: string;
  latitude: number;
  longitude: number;
  owner: string | null;
  reasons: string[];
  verified_at: string | null;
  evidence: { type: EvidenceType; assertion: Assertion; detail: string | null; at: string; capture_id: number | null }[];
  photo_capture_ids: number[];
}

export interface CutList {
  generated_at: string;
  disclaimer: string;
  count: number;
  items: CutListItem[];
}

export interface PortalBundle {
  bundle_id: number;
  pole_code: string;
  latitude: number;
  longitude: number;
  street_name: string | null;
  label_text: string | null;
  ownership: "mine" | "unclaimed";
  claim_window_end: string | null;
  claim_window_open: boolean;
  my_claims: { id: number; state: ClaimState; status: ClaimStatus }[];
}
