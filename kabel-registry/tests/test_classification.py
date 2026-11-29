import pytest

from app.domain import Assertion as A
from app.domain import Klass, ObservedCondition as C, Source as S
from app.services.classification import BundleInputs, Signal, classify_bundle, summarize_pole


def inp(signals=(), owner=True, verified=True, cond=C.UNKNOWN, window_closed=False, op_assert=False, dispute=False):
    return BundleInputs(
        pole_verified=verified,
        owner_known=owner,
        observed_condition=cond,
        signals=[Signal(s, a) for s, a in signals],
        claim_window_closed=window_closed,
        has_operator_assertion=op_assert,
        open_dispute=dispute,
    )


# ---- Hijau --------------------------------------------------------------
def test_green_operator_inactive_plus_physical_dead():
    r = classify_bundle(inp([(S.OPERATOR, A.DEAD), (S.PHYSICAL, A.DEAD)], op_assert=True))
    assert r.klass == Klass.GREEN and r.proposable_for_removal


def test_green_window_expired_without_claim_plus_physical_dead_owner_unknown():
    r = classify_bundle(inp([(S.PHYSICAL, A.DEAD)], owner=False, window_closed=True))
    assert r.klass == Klass.GREEN


def test_green_optical_plus_physical_dead():
    r = classify_bundle(inp([(S.OPTICAL, A.DEAD), (S.PHYSICAL, A.DEAD)]))
    assert r.klass == Klass.GREEN


def test_not_green_without_physical_evidence():
    r = classify_bundle(inp([(S.OPERATOR, A.DEAD), (S.OPTICAL, A.DEAD)], op_assert=True))
    assert r.klass == Klass.RED


def test_not_green_when_window_open_and_owner_unknown():
    r = classify_bundle(inp([(S.PHYSICAL, A.DEAD)], owner=False, window_closed=False))
    assert r.klass == Klass.RED


def test_window_closed_but_operator_declared_means_no_window_signal():
    # Operator sudah membuat pernyataan (hidup), jadi jendela klaim tidak dihitung sebagai bukti mati.
    r = classify_bundle(inp([(S.OPERATOR, A.ALIVE), (S.PHYSICAL, A.DEAD)], window_closed=True, op_assert=True))
    assert r.klass == Klass.RED and r.needs_optical_check


@pytest.mark.parametrize("cond", [C.DARK, C.BACKUP])
def test_dark_and_backup_never_green(cond):
    r = classify_bundle(inp([(S.OPERATOR, A.DEAD), (S.PHYSICAL, A.DEAD)], cond=cond, op_assert=True))
    assert r.klass == Klass.YELLOW and not r.proposable_for_removal


def test_dark_with_unknown_owner_is_red():
    assert classify_bundle(inp([(S.PHYSICAL, A.DEAD)], owner=False, cond=C.DARK)).klass == Klass.RED


# ---- Kuning -------------------------------------------------------------
def test_yellow_owner_known_and_declared_active():
    r = classify_bundle(inp([(S.OPERATOR, A.ALIVE)], op_assert=True))
    assert r.klass == Klass.YELLOW


def test_yellow_when_two_sources_agree_alive_over_one_dead():
    r = classify_bundle(inp([(S.OPERATOR, A.ALIVE), (S.OPTICAL, A.ALIVE), (S.PHYSICAL, A.DEAD)], op_assert=True))
    assert r.klass == Klass.YELLOW


# ---- Merah --------------------------------------------------------------
def test_red_single_source():
    r = classify_bundle(inp([(S.PHYSICAL, A.DEAD)]))
    assert r.klass == Klass.RED


def test_red_no_evidence():
    assert classify_bundle(inp()).klass == Klass.RED


def test_red_conflicting_sources_requests_optical_check():
    r = classify_bundle(inp([(S.OPERATOR, A.ALIVE), (S.PHYSICAL, A.DEAD)], op_assert=True))
    assert r.klass == Klass.RED and r.needs_optical_check


def test_red_conflict_after_optical_does_not_request_again():
    r = classify_bundle(inp([(S.OPERATOR, A.ALIVE), (S.PHYSICAL, A.DEAD), (S.OPTICAL, A.DEAD)], op_assert=True))
    assert r.klass == Klass.RED and not r.needs_optical_check


def test_red_alive_but_owner_unknown():
    assert classify_bundle(inp([(S.PHYSICAL, A.ALIVE)], owner=False)).klass == Klass.RED


# ---- Verifikasi, sanggahan, ringkasan tiang -----------------------------
def test_unverified_is_pending_but_keeps_provisional():
    r = classify_bundle(inp([(S.OPERATOR, A.DEAD), (S.PHYSICAL, A.DEAD)], verified=False, op_assert=True))
    assert r.klass == Klass.PENDING and r.provisional == Klass.GREEN and not r.proposable_for_removal


def test_open_dispute_blocks_removal_but_keeps_class():
    r = classify_bundle(inp([(S.OPERATOR, A.DEAD), (S.PHYSICAL, A.DEAD)], op_assert=True, dispute=True))
    assert r.klass == Klass.GREEN and r.blocked_by_dispute and not r.proposable_for_removal


def test_cv_never_counts_as_evidence():
    # CV tidak punya Source sendiri: tanpa bukti lain hasilnya tetap merah.
    assert classify_bundle(inp([])).klass == Klass.RED


def test_pole_summary_is_conservative():
    g = classify_bundle(inp([(S.OPERATOR, A.DEAD), (S.PHYSICAL, A.DEAD)], op_assert=True))
    y = classify_bundle(inp([(S.OPERATOR, A.ALIVE)], op_assert=True))
    rd = classify_bundle(inp())
    assert summarize_pole([g, g])[0] == Klass.GREEN
    assert summarize_pole([g, y])[0] == Klass.YELLOW
    assert summarize_pole([g, y, rd])[0] == Klass.RED
    assert summarize_pole([])[0] == Klass.PENDING
