import { useState } from "react";
import { Link } from "react-router-dom";
import { BarChart, HBar } from "../components/Charts";
import { Badge, Card, Empty, ErrorBox, Notice, PageHeader, Spinner, Stat, statusTone } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtAmount, fmtDate, fmtDateTime, fmtPct } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

export default function Dashboard() {
  const { t, lang } = useI18n();
  const { membership } = useAuth();
  const [f, setF] = useState({ date_from: "", date_to: "", source_id: "", currency: "", status: "" });
  const sources = useLoad(() => api<any[]>("/sources"), []);
  const d = useLoad(() => api<any>("/reports/summary", { params: f }), [f.date_from, f.date_to, f.source_id, f.currency, f.status]);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const s = d.data?.reconciliation?.summary;
  const maxAnom = Math.max(1, ...(d.data?.anomalies_by_type ?? []).map((a: any) => a.count));
  return (
    <>
      <PageHeader title={t("dash.title")} subtitle={t("dash.subtitle")} />
      <form className="card mb-5 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5" aria-label={t("common.filters")} onSubmit={(e) => e.preventDefault()}>
        <div><label className="label" htmlFor="df">{t("common.date_from")}</label><input id="df" className="input" type="date" value={f.date_from} onChange={set("date_from")} /></div>
        <div><label className="label" htmlFor="dt">{t("common.date_to")}</label><input id="dt" className="input" type="date" value={f.date_to} onChange={set("date_to")} /></div>
        <div><label className="label" htmlFor="ds">{t("common.source")}</label>
          <select id="ds" className="input" value={f.source_id} onChange={set("source_id")}><option value="">{t("common.all")}</option>{sources.data?.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</select></div>
        <div><label className="label" htmlFor="dc">{t("common.currency")}</label><input id="dc" className="input" maxLength={3} placeholder={membership?.default_currency} value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })} /></div>
        <div><label className="label" htmlFor="dst">{t("common.status")}</label>
          <select id="dst" className="input" value={f.status} onChange={set("status")}><option value="">{t("common.all")}</option>{["SUCCESS", "PENDING", "FAILED", "REVERSED"].map((x) => <option key={x} value={x}>{t(`enum.status.${x}`)}</option>)}</select></div>
      </form>
      {d.loading && !d.data ? <Spinner /> : d.error ? <ErrorBox error={d.error} onRetry={d.reload} /> : d.data && (
        <div className="space-y-5">
          {(d.data.data_quality.partial_imports > 0 || d.data.data_quality.failed_imports > 0 || d.data.data_quality.days_without_data > 0) && (
            <Notice tone="amber">
              <strong>{t("dash.incomplete")}</strong>{" "}
              {t("dash.incomplete_detail", { partial: d.data.data_quality.partial_imports, failed: d.data.data_quality.failed_imports, days: d.data.data_quality.days_without_data })}
            </Notice>
          )}
          {!d.data.by_currency.length ? <Empty>{t("dash.empty")} <Link className="text-brand-700 underline" to="/imports/new">{t("imports.new")}</Link></Empty> : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <Stat label={t("dash.eligible")} value={s ? fmtAmount(s.eligible_total, lang) : "—"} hint={d.data.reconciliation ? d.data.reconciliation.name : t("dash.no_recon")} />
                <Stat label={t("dash.matched")} value={s ? fmtAmount(s.matched_total, lang) : "—"} tone="green" />
                <Stat label={t("dash.unmatched")} value={s ? fmtAmount(s.unmatched_total, lang) : "—"} tone={s && s.unmatched_total ? "amber" : undefined} hint={s ? t("dash.to_review", { n: s.to_review_total }) : undefined} />
                <Stat label={t("dash.rate")} value={s ? fmtPct(s.rate, lang) : "—"} tone={s && s.rate !== null && s.rate < 95 ? "red" : "green"} />
              </div>
              <div className="grid gap-5 lg:grid-cols-3">
                <Card title={t("dash.by_currency")} className="lg:col-span-1">
                  <table className="w-full text-sm"><thead><tr><th className="pb-2 text-left text-xs uppercase text-slate-600">{t("common.currency")}</th><th className="pb-2 text-right text-xs uppercase text-slate-600">{t("common.count")}</th><th className="pb-2 text-right text-xs uppercase text-slate-600">{t("dash.gross")}</th></tr></thead>
                    <tbody>{d.data.by_currency.map((c: any) => <tr key={c.currency}><td className="py-1 font-medium">{c.currency}</td><td className="py-1 text-right">{fmtAmount(c.count, lang)}</td><td className="py-1 text-right">{fmtAmount(c.gross_amount, lang)}</td></tr>)}</tbody></table>
                  <p className="mt-2 text-xs text-slate-500">{t("dash.no_mix")}</p>
                  <h3 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wide text-slate-600">{t("common.status")}</h3>
                  {d.data.by_status.map((x: any) => <div key={x.status} className="flex justify-between py-0.5 text-sm"><Badge tone={statusTone(x.status)}>{x.label}</Badge><span>{fmtAmount(x.count, lang)}</span></div>)}
                </Card>
                <Card title={`${t("dash.daily")} (${d.data.chart_currency})`} className="lg:col-span-2"><BarChart title={t("dash.daily")} data={d.data.daily.map((x: any) => ({ label: x.date, value: Number(x.amount), muted: x.no_data }))} /><p className="mt-1 text-xs text-slate-500">{t("dash.daily_hint")}</p></Card>
              </div>
              <div className="grid gap-5 lg:grid-cols-2">
                <Card title={t("dash.anomalies")} actions={<Link className="text-xs text-brand-700 underline" to="/anomalies?status=active">{t("common.see_all")}</Link>}>
                  {d.data.anomalies_by_type.length ? d.data.anomalies_by_type.map((a: any) => (
                    <HBar key={a.type} label={a.label} value={a.count} max={maxAnom} text={`${a.count} · ${Object.entries(a.value).map(([c, v]) => `${fmtAmount(v as string, lang)} ${c}`).join(" / ") || "—"}`} tone="#b45309" />
                  )) : <p className="text-sm text-slate-600">{t("dash.no_anomalies")}</p>}
                </Card>
                <Card title={t("dash.duplicates")} actions={<Link className="text-xs text-brand-700 underline" to="/duplicates">{t("common.see_all")}</Link>}>
                  {(["to_review", "confirmed_duplicate"] as const).map((k) => (
                    <div key={k} className="flex items-center justify-between border-b border-slate-100 py-2 text-sm last:border-0">
                      <span>{t(`dup.${k}`)}</span>
                      <span className="font-medium">{d.data.duplicates[k].count} · {Object.entries(d.data.duplicates[k].value).map(([c, v]) => `${fmtAmount(v as string, lang)} ${c}`).join(" / ") || "—"}</span>
                    </div>
                  ))}
                  <p className="mt-2 text-xs text-slate-500">{t("dash.dup_hint")}</p>
                </Card>
              </div>
              <Card title={t("dash.recent_imports")} actions={<Link className="text-xs text-brand-700 underline" to="/imports">{t("common.see_all")}</Link>}>
                {d.data.recent_imports.map((i: any) => (
                  <div key={i.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-2 text-sm last:border-0">
                    <Link className="text-brand-700 underline" to={`/imports/${i.id}`}>{i.filename}</Link>
                    <span className="text-slate-600">{fmtDateTime(i.created_at, lang, membership?.timezone)}</span>
                    <Badge tone={statusTone(i.status)}>{t(`enum.import.${i.status}`)}</Badge>
                    <span className="text-slate-600">{i.counts?.imported ?? 0} / {i.counts?.total ?? 0}</span>
                  </div>
                ))}
              </Card>
              {d.data.reconciliation && <p className="text-sm text-slate-600">{t("dash.last_recon")} : <Link className="text-brand-700 underline" to={`/reconciliations/${d.data.reconciliation.id}`}>{d.data.reconciliation.name}</Link> ({fmtDate(d.data.reconciliation.period_start, lang)} → {fmtDate(d.data.reconciliation.period_end, lang)})</p>}
            </>
          )}
        </div>
      )}
    </>
  );
}
