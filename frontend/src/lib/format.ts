import type { Lang } from "../locales";

const loc = (l: Lang) => (l === "fr" ? "fr-FR" : "en-US");

/** Montant affiché (jamais additionné entre devises) ; l'API transporte des chaînes décimales exactes. */
export function fmtAmount(v: string | number | null | undefined, lang: Lang): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  if (!Number.isFinite(n)) return String(v);
  return new Intl.NumberFormat(loc(lang), { maximumFractionDigits: 4 }).format(n);
}

export function fmtMoney(v: string | number | null | undefined, cur: string | null | undefined, lang: Lang): string {
  return `${fmtAmount(v, lang)}${cur ? " " + cur : ""}`;
}

export function fmtDateTime(iso: string | null | undefined, lang: Lang, tz?: string): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(loc(lang), { dateStyle: "short", timeStyle: "short", timeZone: tz }).format(new Date(iso));
}

export function fmtDate(iso: string | null | undefined, lang: Lang, tz?: string): string {
  if (!iso) return "—";
  const plain = /^\d{4}-\d{2}-\d{2}$/.test(iso);
  const d = plain ? new Date(iso + "T12:00:00Z") : new Date(iso);
  return new Intl.DateTimeFormat(loc(lang), { dateStyle: "medium", timeZone: plain ? "UTC" : tz }).format(d);
}

export function fmtPct(v: number | null | undefined, lang: Lang): string {
  if (v === null || v === undefined) return "—";
  return new Intl.NumberFormat(loc(lang), { maximumFractionDigits: 2 }).format(v) + " %";
}

export function fmtBytes(n: number, lang: Lang = "fr"): string {
  const u = lang === "fr" ? ["o", "Ko", "Mo"] : ["B", "KB", "MB"];
  if (n < 1024) return `${n} ${u[0]}`;
  if (n < 1048576) return `${(n / 1024).toFixed(1)} ${u[1]}`;
  return `${(n / 1048576).toFixed(1)} ${u[2]}`;
}
