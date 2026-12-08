import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Field, Notice, PageHeader, Spinner, Table, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtBytes, fmtDateTime } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const REPORTS = ["reconciliation_summary", "unmatched", "duplicates", "amount_variances", "import_report", "transactions", "audit_log"];

export default function Reports() {
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const [sp] = useSearchParams();
  const [f, setF] = useState({ report_type: "reconciliation_summary", format: "pdf", date_from: "", date_to: "", source_id: "", currency: "", status: "", reconciliation_id: sp.get("reconciliation_id") ?? "", lang });
  const [err, setErr] = useState<ApiError | null>(null); const [busy, setBusy] = useState(false);
  const sources = useLoad(() => api<any[]>("/sources"), []);
  const recons = useLoad(() => (can("recon.view") ? api<any>("/reconciliations", { params: { page_size: 100 } }) : Promise.resolve({ items: [] })), []);
  const exports = useLoad(() => api<any>("/exports", { params: { page_size: 20 } }), []);
  const pending = exports.data?.items.some((e: any) => ["queued", "running"].includes(e.status));
  const reload = exports.reload;
  useEffect(() => { if (!pending) return; const h = setInterval(reload, 1500); return () => clearInterval(h); }, [pending, reload]);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null); setBusy(true);
    const { report_type, format, lang: l, ...filters } = f;
    try { await api("/exports", { body: { report_type, format, lang: l, filters } }); exports.reload(); } catch (er) { setErr(er as ApiError); } finally { setBusy(false); }
  };
  const download = async (id: string) => {
    try { const r = await api<{ url: string }>(`/exports/${id}/link`); window.location.assign(r.url); } catch (er) { setErr(er as ApiError); exports.reload(); }
  };
  const types = REPORTS.filter((r) => r !== "audit_log" || can("audit.view"));
  return (
    <>
      <PageHeader title={t("rep.title")} subtitle={t("rep.subtitle")} />
      <Card title={t("rep.new")}>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label={t("rep.type")} htmlFor="rt"><select id="rt" className="input" value={f.report_type} onChange={set("report_type")}>{types.map((r) => <option key={r} value={r}>{t(`rep.t.${r}`)}</option>)}</select></Field>
          <Field label={t("rep.format")} htmlFor="rf"><select id="rf" className="input" value={f.format} onChange={set("format")}><option value="pdf">PDF</option><option value="xlsx">Excel (XLSX)</option><option value="csv">CSV</option></select></Field>
          <Field label={t("rep.lang")} htmlFor="rl"><select id="rl" className="input" value={f.lang} onChange={set("lang")}><option value="fr">{t("lang.fr")}</option><option value="en">{t("lang.en")}</option></select></Field>
          {["reconciliation_summary", "unmatched", "amount_variances"].includes(f.report_type) && (
            <Field label={t("rec.title")} htmlFor="rr"><select id="rr" className="input" value={f.reconciliation_id} onChange={set("reconciliation_id")}><option value="">{t("rep.latest")}</option>{recons.data?.items.map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></Field>
          )}
          {["transactions", "import_report", "audit_log"].includes(f.report_type) && <>
            <Field label={t("common.date_from")} htmlFor="r1"><input id="r1" type="date" className="input" value={f.date_from} onChange={set("date_from")} /></Field>
            <Field label={t("common.date_to")} htmlFor="r2"><input id="r2" type="date" className="input" value={f.date_to} onChange={set("date_to")} /></Field></>}
          {f.report_type === "transactions" && <>
            <Field label={t("common.source")} htmlFor="r3"><select id="r3" className="input" value={f.source_id} onChange={set("source_id")}><option value="">{t("common.all")}</option>{sources.data?.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
            <Field label={t("common.currency")} htmlFor="r4"><input id="r4" className="input" maxLength={3} value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })} /></Field>
            <Field label={t("common.status")} htmlFor="r5"><select id="r5" className="input" value={f.status} onChange={set("status")}><option value="">{t("common.all")}</option>{["SUCCESS", "PENDING", "FAILED", "REVERSED"].map((s) => <option key={s} value={s}>{t(`enum.status.${s}`)}</option>)}</select></Field></>}
          <div className="flex items-end"><Button variant="primary" type="submit" disabled={busy}>{t("rep.generate")}</Button></div>
        </form>
        <p className="mt-3 text-xs text-slate-500">{t("rep.hint")}</p>
        {err && <div className="mt-3"><ErrorBox error={err} /></div>}
      </Card>
      <h2 className="mb-2 mt-6 text-sm font-semibold">{t("rep.history")}</h2>
      {exports.loading && !exports.data ? <Spinner /> : !exports.data?.items.length ? <Notice>{t("rep.none")}</Notice> : (
        <Table head={[t("rep.type"), t("rep.format"), t("common.status"), t("common.size"), t("common.date"), ""]}>
          {exports.data.items.map((e: any) => (
            <tr key={e.id}><td className="td">{t(`rep.t.${e.report_type}`)}</td><td className="td uppercase">{e.format} · {e.lang}</td><td className="td"><Badge tone={statusTone(e.status)}>{t(`rep.st.${e.status}`)}</Badge></td>
              <td className="td">{e.size_bytes ? fmtBytes(e.size_bytes, lang) : "—"}</td><td className="td whitespace-nowrap">{fmtDateTime(e.created_at, lang, membership?.timezone)}</td>
              <td className="td">{e.status === "ready" && <Button size="sm" onClick={() => download(e.id)}>{t("rep.download")}</Button>}</td></tr>
          ))}
        </Table>
      )}
    </>
  );
}
