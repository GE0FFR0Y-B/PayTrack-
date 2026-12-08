import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, Field, Notice, PageHeader, Pagination, Spinner, Stat, Table, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtBytes, fmtDateTime } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const FIELDS = ["external_id", "occurred_at", "amount", "currency", "type", "status", "fee", "counterparty"] as const;
const REQUIRED = ["occurred_at", "amount"];
const TYPES = ["CREDIT", "DEBIT", "REVERSAL", "REFUND", "FEE", "ADJUSTMENT"];
const STATUSES = ["SUCCESS", "PENDING", "FAILED", "REVERSED"];

export function ImportsList() {
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const [page, setPage] = useState(1);
  const list = useLoad(() => api<any>("/imports", { params: { page, page_size: 20 } }), [page]);
  return (
    <>
      <PageHeader title={t("imports.title")} subtitle={t("imports.subtitle")} actions={can("import.create") ? <Link className="btn btn-primary" to="/imports/new">{t("imports.new")}</Link> : undefined} />
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : !list.data?.items.length ? <Empty>{t("imports.empty")}</Empty> : (
        <>
          <Table head={[t("imports.file"), t("common.source"), t("common.status"), t("imports.rows"), t("imports.imported"), t("imports.rejected"), t("imports.dups"), t("common.date")]}>
            {list.data.items.map((i: any) => (
              <tr key={i.id}>
                <td className="td"><Link className="text-brand-700 underline" to={`/imports/${i.id}`}>{i.filename}</Link><div className="text-xs text-slate-500">{fmtBytes(i.size_bytes, lang)}</div></td>
                <td className="td">{i.source_label}</td>
                <td className="td"><Badge tone={statusTone(i.status)}>{t(`enum.import.${i.status}`)}</Badge></td>
                <td className="td text-right">{i.counts.total ?? "—"}</td><td className="td text-right">{i.counts.imported ?? "—"}</td>
                <td className="td text-right">{i.counts.rejected ?? "—"}</td><td className="td text-right">{i.counts.duplicates_exact ?? "—"}</td>
                <td className="td whitespace-nowrap">{fmtDateTime(i.created_at, lang, membership?.timezone)}</td>
              </tr>
            ))}
          </Table>
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
    </>
  );
}

export function ImportDetail() {
  const { id } = useParams();
  const { t, lang } = useI18n();
  const { membership } = useAuth();
  const [rowStatus, setRowStatus] = useState("");
  const [page, setPage] = useState(1);
  const d = useLoad(() => api<any>(`/imports/${id}`), [id]);
  const rows = useLoad(() => api<any>(`/imports/${id}/rows`, { params: { status: rowStatus, page, page_size: 25 } }), [id, rowStatus, page, d.data?.status]);
  const active = d.data && ["queued", "processing"].includes(d.data.status);
  const reload = d.reload;
  useEffect(() => { if (!active) return; const h = setInterval(reload, 1500); return () => clearInterval(h); }, [active, reload]);
  const x = d.data;
  const retry = async () => { try { await api(`/imports/${id}/retry`, { method: "POST" }); d.reload(); } catch { /* affiché au rechargement */ } };
  return (
    <>
      <PageHeader title={x ? x.filename : t("imports.title")} subtitle={x ? `${x.source_label} · ${fmtDateTime(x.created_at, lang, membership?.timezone)}${x.created_by ? " · " + x.created_by : ""} · ${t("imports.template")} : ${x.template_name ?? t("imports.no_template")} · SHA-256 ${x.file_hash}…` : undefined}
        actions={<><Link className="btn btn-secondary" to="/imports">{t("common.back")}</Link>{x?.status === "failed" && x.file_available && <Button variant="primary" onClick={retry}>{t("imports.retry")}</Button>}</>} />
      {d.loading && !x ? <Spinner /> : d.error ? <ErrorBox error={d.error} /> : x && (
        <div className="space-y-5">
          <div className="flex items-center gap-3"><Badge tone={statusTone(x.status)}>{t(`enum.import.${x.status}`)}</Badge>{active && <Spinner label={t("imports.processing")} />}{x.error && <span className="text-sm text-red-800">{t(`imports.err.${x.error}`)}</span>}</div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label={t("imports.rows")} value={x.counts.total ?? "—"} /><Stat label={t("imports.imported")} value={x.counts.imported ?? "—"} tone="green" />
            <Stat label={t("imports.rejected")} value={x.counts.rejected ?? "—"} tone={x.counts.rejected ? "red" : undefined} /><Stat label={t("imports.dups")} value={x.counts.duplicates_exact ?? "—"} tone={x.counts.duplicates_exact ? "amber" : undefined} />
            <Stat label={t("imports.dup_candidates")} value={x.counts.duplicate_candidates ?? "—"} hint={x.duration_ms != null ? `${t("imports.duration")} : ${x.duration_ms} ms` : undefined} />
          </div>
          {x.counts.duplicates_exact > 0 && <Notice tone="amber">{t("imports.dups_notice")}</Notice>}
          {x.counts.warnings > 0 && <Notice tone="amber">{t("imports.warn_notice", { n: x.counts.warnings })}</Notice>}
          {x.issues_by_code?.length > 0 && (
            <Card title={t("imports.issues")} actions={<a className="btn btn-secondary btn-sm" href={`/api/v1/imports/${id}/errors.csv`}>{t("imports.download_errors")}</a>}>
              <ul className="list-inside list-disc text-sm">{x.issues_by_code.map((c: any) => <li key={c.code}>{t(`imports.code.${c.code}`)} : <strong>{c.count}</strong></li>)}</ul>
            </Card>
          )}
          <Card title={t("imports.row_details")} actions={
            <select aria-label={t("common.status")} className="input w-auto" value={rowStatus} onChange={(e) => { setRowStatus(e.target.value); setPage(1); }}>
              <option value="">{t("common.all")}</option><option value="error">{t("imports.st.error")}</option><option value="duplicate_exact">{t("imports.st.duplicate_exact")}</option><option value="warning">{t("imports.st.warning")}</option></select>}>
            {rows.loading && !rows.data ? <Spinner /> : !rows.data?.items.length ? <p className="text-sm text-slate-600">{t("imports.no_issues")}</p> : (
              <>
                <Table head={[t("common.row"), t("common.status"), t("common.reason"), t("common.content")]}>
                  {rows.data.items.map((r: any) => <tr key={r.id}><td className="td">{r.row_number}</td><td className="td"><Badge tone={r.status === "error" ? "red" : "amber"}>{t(`imports.st.${r.status}`)}</Badge></td><td className="td">{r.message}</td><td className="td max-w-md break-all text-xs text-slate-600">{Object.values(r.raw).join(" ; ")}</td></tr>)}
                </Table>
                <Pagination page={rows.data.page} pageSize={rows.data.page_size} total={rows.data.total} onPage={setPage} />
              </>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

type Preview = any;

export function ImportWizard() {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const nav = useNavigate();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const sources = useLoad(() => api<any[]>("/sources"), []);
  const [sourceId, setSourceId] = useState(""); const [templateId, setTemplateId] = useState(""); const [force, setForce] = useState(false);
  const templates = useLoad(() => (sourceId ? api<any[]>("/mapping-templates", { params: { source_id: sourceId } }) : Promise.resolve([])), [sourceId]);
  const fileRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false); const [picked, setPicked] = useState("");
  const [imp, setImp] = useState<any>(null); const [pv, setPv] = useState<Preview>(null); const [opts, setOpts] = useState<any>(null);
  const [busy, setBusy] = useState(false); const [err, setErr] = useState<ApiError | null>(null); const [saveAs, setSaveAs] = useState("");

  const upload = async () => {
    const file = fileRef.current?.files?.[0];
    if (!file || !sourceId) return;
    setBusy(true); setErr(null);
    try {
      const fd = new FormData(); fd.append("file", file); fd.append("source_id", sourceId); if (templateId) fd.append("template_id", templateId); if (force) fd.append("force", "true");
      const r = await api<any>("/imports", { form: fd });
      setImp(r.import); setPv(r.preview); setOpts(r.preview.options); setStep(2);
    } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  };
  const repreview = async (o = opts) => {
    setBusy(true); setErr(null);
    try { const r = await api<any>(`/imports/${imp.id}/preview`, { body: { options: o } }); setPv(r.preview); setOpts(r.preview.options); } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  };
  const confirm = async () => {
    setBusy(true); setErr(null);
    try { await api(`/imports/${imp.id}/confirm`, { body: { options: opts, save_template_as: saveAs || undefined } }); nav(`/imports/${imp.id}`); } catch (e) { setErr(e as ApiError); setBusy(false); }
  };
  const cancel = async () => { if (imp && !window.confirm(t("wiz.cancel_confirm"))) return; if (imp) { try { await api(`/imports/${imp.id}/cancel`, { method: "POST" }); } catch { /* ignoré */ } } nav("/imports"); };
  const setO = (patch: any) => setOpts({ ...opts, ...patch });
  const mapField = (f: string, col: string) => { const m = { ...opts.mapping }; if (col) m[f] = col; else delete m[f]; setO({ mapping: m }); };
  const unknown = (code: string, kind: "type" | "status") => Array.from(new Set((pv?.rows ?? []).filter((r: any) => r.error?.code === code).map((r: any) => r.error.params.value))) as string[];
  const valueMap = (kind: "type" | "status", raw: string, v: string) => setO({ value_maps: { ...(opts.value_maps ?? {}), [kind]: { ...(opts.value_maps?.[kind] ?? {}), [raw]: v } } });
  const sampleCols: string[] = pv?.headers ?? [];

  return (
    <>
      <PageHeader title={t("wiz.title")} subtitle={t("wiz.subtitle")} />
      <ol className="mb-5 flex gap-2 text-sm" aria-label="steps">{[1, 2, 3].map((n) => <li key={n} aria-current={step === n ? "step" : undefined} className={`rounded-full border px-3 py-1 ${step === n ? "border-brand-700 bg-brand-50 font-semibold text-brand-800" : "border-slate-300 text-slate-600"}`}>{n}. {t(`wiz.step${n}`)}</li>)}</ol>
      {err && <div className="mb-4"><ErrorBox error={err} />{err.code === "IMPORT_DUPLICATE_FILE" && <label className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />{t("wiz.force")}</label>}</div>}
      {!can("import.create") ? <Notice tone="red">{t("common.forbidden")}</Notice> : step === 1 ? (
        <Card title={t("wiz.step1")}>
          <div className="grid max-w-2xl gap-4">
            <Field label={t("common.source")} htmlFor="src"><select id="src" className="input" value={sourceId} onChange={(e) => { setSourceId(e.target.value); setTemplateId(""); }}><option value="">—</option>{sources.data?.filter((s) => s.status === "active").map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
            <Field label={t("wiz.template")} htmlFor="tpl" hint={t("wiz.template_hint")}><select id="tpl" className="input" value={templateId} onChange={(e) => setTemplateId(e.target.value)}><option value="">{t("wiz.no_template")}</option>{templates.data?.map((m: any) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></Field>
            <Field label={t("wiz.file")} htmlFor="file" hint={t("wiz.file_hint")}>
              <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
                onDrop={(e) => { e.preventDefault(); setDrag(false); if (fileRef.current && e.dataTransfer.files.length) { fileRef.current.files = e.dataTransfer.files; setPicked(e.dataTransfer.files[0].name); } }}
                className={`rounded-md border-2 border-dashed p-4 text-center text-sm ${drag ? "border-brand-700 bg-brand-50" : "border-slate-300"}`}>
                <p className="mb-2 text-slate-600">{t("wiz.drop")}</p>
                <input id="file" ref={fileRef} type="file" accept=".csv,.xlsx" className="input" onChange={(e) => setPicked(e.target.files?.[0]?.name ?? "")} />
                {picked && <p className="mt-2 font-medium text-slate-800">{picked}</p>}
              </div>
            </Field>
            <div><Button variant="primary" disabled={busy || !sourceId} onClick={upload}>{busy ? t("common.loading") : t("wiz.analyse")}</Button></div>
          </div>
        </Card>
      ) : step === 2 && pv && opts ? (
        <div className="space-y-5">
          <Card title={t("wiz.detected")}>
            <div className="grid gap-4 sm:grid-cols-4">
              <Field label={t("wiz.format")}><div className="text-sm">{pv.kind.toUpperCase()}</div></Field>
              {pv.kind === "csv" ? <>
                <Field label={t("wiz.encoding")}><input className="input" value={opts.encoding ?? pv.encoding ?? ""} onChange={(e) => setO({ encoding: e.target.value })} /></Field>
                <Field label={t("wiz.delimiter")}><select className="input" value={opts.delimiter ?? pv.delimiter ?? ","} onChange={(e) => setO({ delimiter: e.target.value })}>{[[",", ","], [";", ";"], ["\t", "TAB"], ["|", "|"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
              </> : <Field label={t("wiz.sheet")}><select className="input" value={opts.sheet ?? pv.sheet ?? ""} onChange={(e) => setO({ sheet: e.target.value })}>{pv.sheets.map((s: string) => <option key={s}>{s}</option>)}</select></Field>}
              <Field label={t("wiz.header_row")}><input className="input" type="number" min={1} value={opts.header_row} onChange={(e) => setO({ header_row: Number(e.target.value) })} /></Field>
            </div>
            {pv.notes?.length > 0 && <div className="mt-3"><Notice tone="amber">{pv.notes.map((n: string) => t(`wiz.note.${n}`)).join(" ")}</Notice></div>}
            <p className="mt-3 text-sm text-slate-600">{t("wiz.total_rows", { n: pv.total_rows })}</p>
          </Card>
          <Card title={t("wiz.mapping")} actions={<Button size="sm" onClick={() => repreview()} disabled={busy}>{t("wiz.refresh")}</Button>}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {FIELDS.map((f) => (
                <Field key={f} label={<>{t(`wiz.f.${f}`)}{REQUIRED.includes(f) && <span aria-hidden> *</span>}</>}>
                  <select className="input" value={opts.mapping[f] ?? ""} onChange={(e) => mapField(f, e.target.value)}><option value="">{t("wiz.not_mapped")}</option>{sampleCols.map((c) => <option key={c} value={c}>{c}</option>)}</select>
                </Field>
              ))}
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Field label={t("wiz.date_format")} hint={t("wiz.date_format_hint")}><select className="input" value={opts.date_format} onChange={(e) => setO({ date_format: e.target.value })}>{["auto", "iso", "dmy", "mdy", "ymd"].map((v) => <option key={v} value={v}>{t(`wiz.df.${v}`)}</option>)}</select></Field>
              <Field label={t("wiz.timezone")} hint={t("wiz.timezone_hint")}><input className="input" value={opts.timezone} onChange={(e) => setO({ timezone: e.target.value })} /></Field>
              <Field label={t("wiz.decimal")} hint={t("wiz.decimal_hint")}><select className="input" value={opts.decimal_separator} onChange={(e) => setO({ decimal_separator: e.target.value })}><option value="auto">{t("wiz.df.auto")}</option><option value=".">{t("wiz.dec_dot")}</option><option value=",">{t("wiz.dec_comma")}</option></select></Field>
              <Field label={t("wiz.amount_sign")}><select className="input" value={opts.amount_sign} onChange={(e) => setO({ amount_sign: e.target.value })}><option value="as_is">{t("wiz.sign_as_is")}</option><option value="debit_negative">{t("wiz.sign_debit_neg")}</option></select></Field>
              {!opts.mapping.currency && <Field label={t("wiz.default_currency")}><input className="input" maxLength={3} value={opts.defaults?.currency ?? ""} onChange={(e) => setO({ defaults: { ...opts.defaults, currency: e.target.value.toUpperCase() } })} /></Field>}
              {!opts.mapping.type && <Field label={t("wiz.default_type")}><select className="input" value={opts.defaults?.type ?? ""} onChange={(e) => setO({ defaults: { ...opts.defaults, type: e.target.value } })}><option value="">—</option>{TYPES.map((v) => <option key={v} value={v}>{t(`enum.type.${v}`)}</option>)}</select></Field>}
              {!opts.mapping.status && <Field label={t("wiz.default_status")}><select className="input" value={opts.defaults?.status ?? ""} onChange={(e) => setO({ defaults: { ...opts.defaults, status: e.target.value } })}><option value="">—</option>{STATUSES.map((v) => <option key={v} value={v}>{t(`enum.status.${v}`)}</option>)}</select></Field>}
              <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={opts.mask_counterparty} onChange={(e) => setO({ mask_counterparty: e.target.checked })} />{t("wiz.mask")}</label>
            </div>
            {pv.missing_fields.length > 0 && <div className="mt-4"><Notice tone="amber">{t("wiz.missing", { f: pv.missing_fields.map((f: string) => t(`wiz.f.${f}`)).join(", ") })}</Notice></div>}
            {(["type", "status"] as const).map((k) => { const vals = unknown(k === "type" ? "ROW_BAD_TYPE" : "ROW_BAD_STATUS", k); return vals.length > 0 && (
              <div key={k} className="mt-4 rounded border border-amber-300 bg-amber-50 p-3"><h3 className="mb-2 text-sm font-semibold">{t(`wiz.unknown_${k}`)}</h3>
                {vals.map((v) => <div key={v} className="mb-1 flex items-center gap-2 text-sm"><code className="rounded bg-white px-1">{v}</code> →
                  <select className="input w-auto" value={opts.value_maps?.[k]?.[v] ?? ""} onChange={(e) => valueMap(k, v, e.target.value)}><option value="">—</option>{(k === "type" ? TYPES : STATUSES).map((x) => <option key={x} value={x}>{t(`enum.${k}.${x}`)}</option>)}</select></div>)}
                <Button size="sm" onClick={() => repreview()}>{t("wiz.refresh")}</Button></div>); })}
          </Card>
          <div className="flex gap-2"><Button onClick={cancel}>{t("common.cancel")}</Button><Button variant="primary" disabled={busy} onClick={() => { repreview(); setStep(3); }}>{t("wiz.to_preview")}</Button></div>
        </div>
      ) : pv ? (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label={t("wiz.rows_total")} value={pv.total_rows} /><Stat label={t("wiz.valid_sample", { n: pv.rows.length })} value={pv.summary.valid ?? 0} tone="green" /><Stat label={t("wiz.errors_sample")} value={pv.summary.error ?? 0} tone={pv.summary.error ? "red" : undefined} />
          </div>
          {pv.summary.error > 0 && <Notice tone="amber">{t("wiz.errors_notice")}</Notice>}
          <Card title={t("wiz.preview", { n: pv.rows.length })}>
            <Table head={[t("common.row"), t("common.status"), t("common.reference"), t("common.date"), t("common.amount"), t("common.currency"), t("common.type"), t("common.status"), t("common.fee")]}>
              {pv.rows.slice(0, 50).map((r: any) => r.status === "valid" ? (
                <tr key={r.row_number}><td className="td">{r.row_number}</td><td className="td"><Badge tone="green">{t("wiz.ok")}</Badge></td><td className="td">{r.normalized.external_id ?? "—"}</td><td className="td whitespace-nowrap">{fmtDateTime(r.normalized.occurred_at, lang)}</td><td className="td text-right">{r.normalized.amount}</td><td className="td">{r.normalized.currency}</td><td className="td">{t(`enum.type.${r.normalized.type}`)}</td><td className="td">{t(`enum.status.${r.normalized.status}`)}</td><td className="td">{r.normalized.fee}</td></tr>
              ) : (
                <tr key={r.row_number} className="bg-red-50"><td className="td">{r.row_number}</td><td className="td"><Badge tone="red">{t("wiz.err")}</Badge></td><td className="td text-red-900" colSpan={7}>{r.error.message}</td></tr>
              ))}
            </Table>
          </Card>
          {can("sources.manage") && <Field label={t("wiz.save_template")} hint={t("wiz.save_template_hint")}><input className="input max-w-md" value={saveAs} onChange={(e) => setSaveAs(e.target.value)} /></Field>}
          <div className="flex gap-2"><Button onClick={() => setStep(2)}>{t("common.back")}</Button><Button onClick={cancel}>{t("common.cancel")}</Button><Button variant="primary" disabled={busy || pv.missing_fields.length > 0} onClick={confirm}>{t("wiz.confirm")}</Button></div>
        </div>
      ) : <Spinner />}
    </>
  );
}
