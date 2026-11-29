from app.services.owner_resolver import normalize, resolve_owner

OPS = [
    (1, ["Telkom Indonesia", "Telkom", "IndiHome"]),
    (2, ["Biznet", "Biznet Networks"]),
    (3, ["Moratel", "PT Mora Telematika"]),
]


def test_normalize():
    assert normalize("  PT. TELKOM-Indonesia!! ") == "pt telkom indonesia"


def test_exact_alias_in_label():
    m = resolve_owner("KABEL FO TELKOM", 0.95, OPS)
    assert m.operator_id == 1 and m.confidence >= 0.9


def test_low_ocr_confidence_is_not_used():
    assert resolve_owner("BIZNET", 0.4, OPS).operator_id is None


def test_noisy_text_fuzzy_match():
    assert resolve_owner("Bizneet", 0.95, OPS).operator_id == 2


def test_unknown_label_not_guessed():
    assert resolve_owner("XYZ 123", 0.99, OPS).operator_id is None


def test_empty_label():
    assert resolve_owner("   ", 0.9, OPS).operator_id is None


def test_ambiguous_candidates_not_guessed():
    ops = [(1, ["Net One"]), (2, ["Net One"])]
    assert resolve_owner("Net One", 1.0, ops).operator_id is None
