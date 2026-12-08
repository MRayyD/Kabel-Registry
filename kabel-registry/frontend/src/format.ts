// Backend menyimpan waktu sebagai UTC tanpa zona. Ditampilkan dalam WIB.
const TZ = "Asia/Jakarta";

export function parseUtc(s: string | null | undefined): Date | null {
  if (!s) return null;
  const hasZone = /[zZ]|[+-]\d\d:?\d\d$/.test(s);
  const d = new Date(hasZone ? s : `${s}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}

const dateTimeFmt = new Intl.DateTimeFormat("id-ID", {
  timeZone: TZ,
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const dateFmt = new Intl.DateTimeFormat("id-ID", { timeZone: TZ, day: "numeric", month: "short", year: "numeric" });

export function fmtDateTime(s: string | null | undefined): string {
  const d = parseUtc(s);
  return d ? `${dateTimeFmt.format(d)} WIB` : "–";
}

export function fmtDate(s: string | null | undefined): string {
  if (!s) return "–";
  // tanggal saja (YYYY-MM-DD) jangan digeser zona waktunya
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    const [y, m, d] = s.split("-").map(Number);
    return new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(
      new Date(Date.UTC(y, m - 1, d)),
    );
  }
  const d = parseUtc(s);
  return d ? dateFmt.format(d) : "–";
}

/** Nilai untuk <input type="datetime-local">, dalam WIB. */
export function toWibInput(s: string | null | undefined): string {
  const d = parseUtc(s);
  if (!d) return "";
  const wib = new Date(d.getTime() + 7 * 3600 * 1000);
  return wib.toISOString().slice(0, 16);
}

/** Isi <input type="datetime-local"> dianggap WIB, dikirim sebagai ISO dengan offset +07:00. */
export function fromWibInput(v: string): string | null {
  return v ? `${v}:00+07:00` : null;
}

export function pct(n: number, d: number, digits = 0): string {
  if (!d) return "–";
  return `${((n / d) * 100).toFixed(digits).replace(".", ",")}%`;
}

export function num(n: number | null | undefined, digits = 2): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "–";
  return n.toFixed(digits).replace(".", ",");
}

export function coord(lat: number, lon: number): string {
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
}

export function windowState(end: string | null | undefined, start?: string | null): "unset" | "upcoming" | "open" | "closed" {
  const e = parseUtc(end);
  const s = parseUtc(start ?? null);
  const now = Date.now();
  if (!e) return "unset";
  if (s && now < s.getTime()) return "upcoming";
  return now <= e.getTime() ? "open" : "closed";
}
