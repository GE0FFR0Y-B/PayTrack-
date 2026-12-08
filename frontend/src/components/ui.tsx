import { cloneElement, isValidElement, useEffect, useId, useRef, type ButtonHTMLAttributes, type ReactElement, type ReactNode } from "react";
import { useI18n } from "../lib/i18n";
import type { ApiError } from "../lib/api";

export function Button({ variant = "secondary", size, className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger"; size?: "sm" }) {
  return <button {...p} className={`btn btn-${variant} ${size === "sm" ? "btn-sm" : ""} ${className}`} />;
}

export function Card({ title, actions, children, className = "" }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-800">{title}</h2>
          <div className="flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap gap-2">{actions}</div>
    </div>
  );
}

const TONES: Record<string, string> = {
  gray: "bg-slate-100 text-slate-800 border-slate-300", green: "bg-green-50 text-green-900 border-green-300", red: "bg-red-50 text-red-900 border-red-300",
  amber: "bg-amber-50 text-amber-900 border-amber-300", blue: "bg-blue-50 text-blue-900 border-blue-300",
};
/** Les états sont toujours exprimés par un texte (pas seulement par la couleur) — accessibilité. */
export function Badge({ tone = "gray", children }: { tone?: keyof typeof TONES; children: ReactNode }) {
  return <span className={`inline-block whitespace-nowrap rounded border px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}>{children}</span>;
}

export const severityTone = (s: string) => (s === "high" ? "red" : s === "medium" ? "amber" : "gray");
export const statusTone = (s: string) => (["SUCCESS", "completed", "resolved", "confirmed", "ready", "succeeded"].includes(s) ? "green"
  : ["FAILED", "failed", "rejected"].includes(s) ? "red" : ["PENDING", "queued", "running", "processing", "in_review", "proposed", "partial", "open"].includes(s) ? "amber" : "gray");

export function Spinner({ label }: { label?: string }) {
  const { t } = useI18n();
  return <div role="status" className="flex items-center gap-2 p-4 text-sm text-slate-600"><span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-700" />{label ?? t("common.loading")}</div>;
}

export function ErrorBox({ error, onRetry }: { error: ApiError | Error | string; onRetry?: () => void }) {
  const { t } = useI18n();
  const msg = typeof error === "string" ? error : error.message;
  const corr = typeof error === "object" && "correlationId" in error ? (error as ApiError).correlationId : undefined;
  const details = typeof error === "object" && "details" in error && Array.isArray((error as ApiError).details)
    ? (error as ApiError).details as Array<{ field?: string; message?: string; type?: string }>
    : [];
  return (
    <div role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900">
      <p>{msg}</p>
      {details.length > 0 && <ul className="mt-2 list-inside list-disc text-xs">{details.map((d, i) => <li key={i}>{d.field || d.type || t("common.details")}{d.message ? `: ${d.message}` : ""}</li>)}</ul>}
      {corr && <p className="mt-1 text-xs text-red-800">{t("common.correlation")} : {corr}</p>}
      {onRetry && <Button size="sm" className="mt-2" onClick={onRetry}>{t("common.retry")}</Button>}
    </div>
  );
}

export function Notice({ tone = "blue", children }: { tone?: "blue" | "amber" | "green" | "red"; children: ReactNode }) {
  return <div role="note" className={`rounded-md border p-3 text-sm ${TONES[tone]}`}>{children}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-md border border-dashed border-slate-300 p-8 text-center text-sm text-slate-600">{children}</div>;
}

/** Associe automatiquement le libellé au champ (accessibilité : lecteurs d'écran, clic sur le libellé). */
export function Field({ label, children, hint, htmlFor }: { label: ReactNode; children: ReactNode; hint?: ReactNode; htmlFor?: string }) {
  const auto = useId();
  const id = htmlFor ?? auto;
  const control = isValidElement(children) && ["input", "select", "textarea"].includes(children.type as string) && !(children.props as any).id
    ? cloneElement(children as ReactElement<any>, { id, "aria-describedby": hint ? `${id}-hint` : undefined })
    : children;
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      {control}
      {hint && <p id={`${id}-hint`} className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const { t } = useI18n();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav aria-label="pagination" className="mt-3 flex items-center justify-between text-sm text-slate-600">
      <span>{t("common.total", { n: total })}</span>
      <div className="flex items-center gap-2">
        <Button size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>{t("common.prev")}</Button>
        <span>{t("common.page_of", { p: page, n: pages })}</span>
        <Button size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t("common.next")}</Button>
      </div>
    </nav>
  );
}

export function Modal({ title, onClose, children, wide }: { title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const { t } = useI18n();
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const h = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", h);
    return () => { document.removeEventListener("keydown", h); prev?.focus(); };
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-4" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : undefined} className={`card mt-10 w-full ${wide ? "max-w-4xl" : "max-w-lg"} outline-none`}>
        <header className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <h2 className="text-base font-semibold">{title}</h2>
          <button className="rounded p-1 text-slate-600 hover:bg-slate-100" onClick={onClose} aria-label={t("common.close")}>✕</button>
        </header>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
      <table className="min-w-full">
        <thead><tr>{head.map((h, i) => <th key={i} scope="col" className="th">{h}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export function Stat({ label, value, hint, tone }: { label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: "red" | "green" | "amber" }) {
  const color = tone === "red" ? "text-red-800" : tone === "green" ? "text-green-800" : tone === "amber" ? "text-amber-800" : "text-slate-900";
  return (
    <div className="card p-4">
      <div className="text-xs font-semibold uppercase tracking-wide text-slate-600">{label}</div>
      <div className={`mt-1 text-2xl font-semibold ${color}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function ConfirmButton({ children, message, onConfirm, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { message: string; onConfirm: () => void; variant?: "primary" | "secondary" | "danger"; size?: "sm" }) {
  return <Button {...p} onClick={() => { if (window.confirm(message)) onConfirm(); }}>{children}</Button>;
}
