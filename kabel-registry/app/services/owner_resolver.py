"""Mencocokkan teks label (hasil OCR atau input manual) ke operator.

Prinsip: lebih baik tidak menebak. Bila keyakinan rendah atau ada dua kandidat yang
sama kuat, pemilik dianggap belum pasti dan petugas mengisi manual.
"""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class OwnerMatch:
    operator_id: int | None
    confidence: float  # keyakinan OCR x skor pencocokan
    matched_alias: str | None = None


def normalize(text: str) -> str:
    text = text.casefold()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _alias_score(label: str, alias: str) -> float:
    if not label or not alias:
        return 0.0
    if label == alias or f" {alias} " in f" {label} ":
        return 1.0  # alias muncul utuh sebagai kata/frasa di label
    return SequenceMatcher(None, label, alias).ratio()


def resolve_owner(
    label_text: str | None,
    ocr_confidence: float | None,
    operators: list[tuple[int, list[str]]],
    accept_threshold: float = 0.7,
    min_gap: float = 0.1,
) -> OwnerMatch:
    """operators: daftar (operator_id, [nama dan alias])."""
    if not label_text or not label_text.strip():
        return OwnerMatch(None, 0.0)
    label = normalize(label_text)
    base = 1.0 if ocr_confidence is None else max(0.0, min(1.0, ocr_confidence))

    scored: list[tuple[float, int, str]] = []
    for op_id, aliases in operators:
        best, best_alias = 0.0, ""
        for alias in aliases:
            s = _alias_score(label, normalize(alias))
            if s > best:
                best, best_alias = s, alias
        scored.append((best, op_id, best_alias))
    if not scored:
        return OwnerMatch(None, 0.0)

    scored.sort(reverse=True)
    top_score, top_id, top_alias = scored[0]
    confidence = round(base * top_score, 4)
    second = scored[1][0] if len(scored) > 1 else 0.0

    if confidence < accept_threshold or (top_score - second) < min_gap:
        return OwnerMatch(None, confidence, None)
    return OwnerMatch(top_id, confidence, top_alias)
