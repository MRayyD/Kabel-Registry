"""Mesin klasifikasi bundel kabel.

Fungsi murni tanpa akses basis data supaya mudah diuji. Aturan mengikuti Laporan Progres Tahap I:

* Hijau  : dua bukti bebas yang sejalan bahwa kabel tidak dipakai, salah satunya bukti fisik
           terminasi mati. Hanya kondisi terbengkalai yang boleh hijau; gelap dan cadangan tidak.
* Kuning : pemilik teridentifikasi dan kabel dinyatakan/terbukti aktif atau sedang migrasi.
* Merah  : hanya satu sumber bukti, dua sumber bertentangan, atau pemilik tidak diketahui.
* Ketiga kelas hanya berlaku setelah record human verified; sebelum itu statusnya PENDING.
* Hasil deteksi visual (CV/OCR) bukan bukti dan tidak ikut dihitung di sini.
* Hijau berarti "layak diusulkan untuk diturunkan", bukan perintah potong.
"""
from dataclasses import dataclass, field

from ..domain import Assertion, Klass, ObservedCondition, Source


@dataclass(frozen=True)
class Signal:
    source: Source
    assertion: Assertion


@dataclass
class BundleInputs:
    pole_verified: bool
    owner_known: bool
    observed_condition: ObservedCondition = ObservedCondition.UNKNOWN
    signals: list[Signal] = field(default_factory=list)  # sinyal terbaru per sumber
    claim_window_closed: bool = False
    has_operator_assertion: bool = False  # ada klaim atau deklarasi operator
    open_dispute: bool = False


@dataclass
class Classification:
    klass: Klass  # status resmi (PENDING bila belum human verified)
    provisional: Klass  # hasil aturan, tanpa mempertimbangkan verifikasi
    reasons: list[str]
    actions: list[str]
    needs_optical_check: bool = False
    blocked_by_dispute: bool = False
    proposable_for_removal: bool = False


_SOURCE_LABEL = {
    Source.OPERATOR: "deklarasi/klaim operator",
    Source.PHYSICAL: "bukti fisik di tiang",
    Source.OPTICAL: "pengecekan optik",
    Source.WINDOW: "jendela klaim lewat tanpa klaim",
}


def _names(sources) -> str:
    return ", ".join(_SOURCE_LABEL[s] for s in sorted(sources, key=lambda s: s.value))


def _apply_rules(inp: BundleInputs) -> tuple[Klass, list[str], bool]:
    signals = list(inp.signals)
    # Jendela klaim sudah lewat dan tidak ada pernyataan operator apa pun: dianggap tidak diakui.
    if inp.claim_window_closed and not inp.has_operator_assertion:
        signals.append(Signal(Source.WINDOW, Assertion.DEAD))

    alive = {s.source for s in signals if s.assertion == Assertion.ALIVE}
    dead = {s.source for s in signals if s.assertion == Assertion.DEAD}

    # Kabel gelap atau cadangan tidak boleh diturunkan, apa pun buktinya.
    if inp.observed_condition in (ObservedCondition.DARK, ObservedCondition.BACKUP):
        label = "gelap" if inp.observed_condition == ObservedCondition.DARK else "cadangan"
        if inp.owner_known:
            return Klass.YELLOW, [f"Kabel berstatus {label}; tidak boleh diturunkan."], False
        return Klass.RED, [f"Kabel berstatus {label} dan pemilik tidak diketahui."], False

    if alive and not dead:
        if inp.owner_known:
            return Klass.YELLOW, [f"Pemilik teridentifikasi dan kabel aktif/dinyatakan aktif ({_names(alive)})."], False
        return Klass.RED, ["Ada indikasi kabel masih dipakai, tetapi pemilik tidak diketahui."], False

    if alive and dead:
        if len(alive) >= 2 and len(alive) > len(dead):
            reasons = [f"Mayoritas sumber independen menyatakan kabel aktif ({_names(alive)})."]
            if inp.owner_known:
                return Klass.YELLOW, reasons, False
            return Klass.RED, reasons + ["Pemilik tidak diketahui."], False
        needs_optical = Source.OPTICAL not in (alive | dead)
        return (
            Klass.RED,
            [f"Sumber bukti bertentangan (aktif: {_names(alive)}; tidak aktif: {_names(dead)})."],
            needs_optical,
        )

    if dead:
        if len(dead) >= 2 and Source.PHYSICAL in dead:
            if inp.owner_known or Source.WINDOW in dead:
                return Klass.GREEN, [f"Dua bukti bebas sejalan: kabel tidak dipakai ({_names(dead)})."], False
            return Klass.RED, ["Pemilik tidak diketahui dan jendela klaim belum selesai."], False
        if len(dead) >= 2:
            return Klass.RED, ["Belum ada bukti fisik terminasi mati."], False
        return Klass.RED, [f"Hanya satu sumber bukti ({_names(dead)})."], False

    return Klass.RED, ["Belum ada bukti yang tercatat."], False


_ACTIONS = {
    Klass.PENDING: ["Menunggu verifikasi petugas."],
    Klass.GREEN: ["Layak diusulkan untuk diturunkan setelah diverifikasi petugas; keputusan akhir ada pada petugas dan Diskominfo."],
    Klass.YELLOW: ["Ditahan sampai migrasi atau jalur cadangan tercatat siap."],
    Klass.RED: ["Masuk antrean klaim; tidak boleh dipotong sampai jendela klaim selesai."],
}


def classify_bundle(inp: BundleInputs) -> Classification:
    provisional, reasons, needs_optical = _apply_rules(inp)
    klass = provisional if inp.pole_verified else Klass.PENDING
    reasons = list(reasons)
    actions = list(_ACTIONS[klass])

    if not inp.pole_verified:
        reasons.append(f"Hasil sementara: {provisional.value}. Belum human verified atau bukti berubah sejak verifikasi terakhir.")
    if needs_optical:
        actions.append("Lakukan pengecekan optik di kotak FAT/ODP untuk menengahi bukti yang bertentangan.")
    if inp.open_dispute:
        reasons.append("Ada sanggahan operator yang belum diselesaikan.")
        actions.append("Tunggu penyelesaian sanggahan sebelum diusulkan turun.")

    return Classification(
        klass=klass,
        provisional=provisional,
        reasons=reasons,
        actions=actions,
        needs_optical_check=needs_optical,
        blocked_by_dispute=inp.open_dispute,
        proposable_for_removal=(klass == Klass.GREEN and not inp.open_dispute),
    )


def summarize_pole(results: list[Classification]) -> tuple[Klass, Klass]:
    """Ringkasan tiang (resmi, sementara) dengan prinsip paling berhati-hati."""

    def worst(classes: list[Klass]) -> Klass:
        if not classes:
            return Klass.PENDING
        if Klass.PENDING in classes:
            return Klass.PENDING
        for k in (Klass.RED, Klass.YELLOW):
            if k in classes:
                return k
        return Klass.GREEN

    official = worst([r.klass for r in results])
    provisional_classes = [r.provisional for r in results]
    if not provisional_classes:
        provisional = Klass.PENDING
    elif Klass.RED in provisional_classes:
        provisional = Klass.RED
    elif Klass.YELLOW in provisional_classes:
        provisional = Klass.YELLOW
    else:
        provisional = Klass.GREEN
    return official, provisional
