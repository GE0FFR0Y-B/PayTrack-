import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Badge, Button, Empty, ErrorBox, Field, Modal, PageHeader, Pagination, Spinner, Table, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtAmount, fmtDateTime } from "../lib/format";
import { useDebounced, useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const TYPES = ["CREDIT", "DEBIT", "REVERSAL", "REFUND", "FEE", "ADJUSTMENT"];
const STATUSES = ["SUCCESS", "PENDING", "FAILED", "REVERSED"];

export default function Transactions() {
  const { t, lang } = useI18n();
  const { membership, can } = useAuth();
  const [sp, setSp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") ?? "");
  const dq = useDebounced(q);
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<string | null>(null);
  const [manual, setManual] = useState(false);
  const get = (k: string) => sp.get(k) ?? "";
  const setParam = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }); setPage(1); };
  const sources = useLoad(() => api<any[]>("/sources"), []);
  const [exportErr, setExportErr] = useState<ApiError | null>(null);
  const nav = useNavigate();
  const exportCsv = async () => {
    setExportErr(null);
    try {
      await api("/exports", { body: { report_type: "transactions", format: "csv", lang, filters: { date_from: get("date_from"), date_to: get("date_to"), source_id: get("source_id"), status: get("status"), currency: get("currency") } } });
      nav("/reports");
    } catch (e) { setExportErr(e as ApiError); }
  };
  const list = useLoad(() => api<any>("/transactions", { params: { q: dq, page, page_size: 25, date_from: get("date_from"), date_to: get("date_to"), source_id: get("source_id"), status: get("status"), type: get("type"), currency: get("currency"), import_id: get("import_id"), excluded: get("excluded") } }),
    [dq, page, sp.toString()]);
  return (
    <>
      <PageHeader title={t("tx.title")} subtitle={t("tx.subtitle")} actions={<>
        {can("export.create") && <Button onClick={exportCsv}>{t("tx.export")}</Button>}
        {can("tx.edit") && <Button variant="primary" onClick={() => setManual(true)}>{t("tx.manual")}</Button>}</>} />
      {exportErr && <div className="mb-3"><ErrorBox error={exportErr} /></div>}
      <form className="card mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4" aria-label={t("common.filters")} onSubmit={(e) => e.preventDefault()}>
        <div className="lg:col-span-2"><label className="label" htmlFor="q">{t("common.search")}</label><input id="q" className="input" placeholder={t("tx.search_ph")} value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} /></div>
        <div><label className="label" htmlFor="f1">{t("common.date_from")}</label><input id="f1" type="date" className="input" value={get("date_from")} onChange={(e) => setParam("date_from", e.target.value)} /></div>
        <div><label className="label" htmlFor="f2">{t("common.date_to")}</label><input id="f2" type="date" className="input" value={get("date_to")} onChange={(e) => setParam("date_to", e.target.value)} /></div>
        <div><label className="label" htmlFor="f3">{t("common.source")}</label><select id="f3" className="input" value={get("source_id")} onChange={(e) => setParam("source_id", e.target.value)}><option value="">{t("common.all")}</option>{sources.data?.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></div>
        <div><label className="label" htmlFor="f4">{t("common.status")}</label><select id="f4" className="input" value={get("status")} onChange={(e) => setParam("status", e.target.value)}><option value="">{t("common.all")}</option>{STATUSES.map((s) => <option key={s} value={s}>{t(`enum.status.${s}`)}</option>)}</select></div>
        <div><label className="label" htmlFor="f5">{t("common.type")}</label><select id="f5" className="input" value={get("type")} onChange={(e) => setParam("type", e.target.value)}><option value="">{t("common.all")}</option>{TYPES.map((s) => <option key={s} value={s}>{t(`enum.type.${s}`)}</option>)}</select></div>
        <div><label className="label" htmlFor="f6">{t("common.currency")}</label><input id="f6" className="input" maxLength={3} value={get("currency")} onChange={(e) => setParam("currency", e.target.value.toUpperCase())} /></div>
      </form>
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : !list.data?.items.length ? <Empty>{t("tx.empty")}</Empty> : (
        <>
          <Table head={[t("common.reference"), t("common.date"), t("common.amount"), t("common.currency"), t("common.type"), t("common.status"), t("common.source"), t("common.counterparty")]}>
            {list.data.items.map((x: any) => (
              <tr key={x.id} className="hover:bg-slate-50">
                <td className="td"><button className="font-medium text-brand-700 underline" onClick={() => setDetail(x.id)}>{x.external_id || x.id.slice(0, 8)}</button>{x.is_excluded && <> <Badge tone="gray">{t("tx.excluded")}</Badge></>}{x.is_manual && <> <Badge tone="blue">{t("tx.manual_badge")}</Badge></>}</td>
                <td className="td whitespace-nowrap">{fmtDateTime(x.occurred_at, lang, membership?.timezone)}</td>
                <td className="td text-right tabular-nums">{fmtAmount(x.amount, lang)}</td>
                <td className="td">{x.currency}</td>
                <td className="td">{t(`enum.type.${x.type}`)}</td>
                <td className="td"><Badge tone={statusTone(x.status)}>{t(`enum.status.${x.status}`)}</Badge></td>
                <td className="td">{x.source_label}</td>
                <td className="td">{x.counterparty ?? "—"}</td>
              </tr>
            ))}
          </Table>
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
      {detail && <TxDetail id={detail} onClose={() => setDetail(null)} onChanged={list.reload} />}
      {manual && <ManualEntry onClose={() => setManual(false)} onDone={() => { setManual(false); list.reload(); }} />}
    </>
  );
}

function TxDetail({ id, onClose, onChanged }: { id: string; onClose: () => void; onChanged: () => void }) {
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const d = useLoad(() => api<any>(`/transactions/${id}`), [id]);
  const [edit, setEdit] = useState(false);
  const [form, setForm] = useState<any>({});
  const [err, setErr] = useState<ApiError | null>(null);
  const x = d.data;
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    const body: any = { justification: form.justification };
    ["amount", "status", "type", "fee"].forEach((k) => { if (form[k] !== undefined && form[k] !== "") body[k] = form[k]; });
    try { await api(`/transactions/${id}`, { method: "PATCH", body }); setEdit(false); setForm({}); d.reload(); onChanged(); } catch (er) { setErr(er as ApiError); }
  };
  return (
    <Modal title={t("tx.detail")} onClose={onClose} wide>
      {d.loading && !x ? <Spinner /> : d.error ? <ErrorBox error={d.error} /> : x && (
        <div className="space-y-4 text-sm">
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {[[t("common.reference"), x.external_id ?? "—"], [t("common.source"), x.source_label], [t("common.date"), fmtDateTime(x.occurred_at, lang, membership?.timezone)], [t("common.amount"), `${fmtAmount(x.amount, lang)} ${x.currency}`],
              [t("common.type"), t(`enum.type.${x.type}`)], [t("common.status"), t(`enum.status.${x.status}`)], [t("common.fee"), fmtAmount(x.fee, lang)], [t("common.counterparty"), x.counterparty ?? "—"]].map(([k, v]) => (
              <div key={k as string}><dt className="text-xs font-semibold uppercase text-slate-500">{k}</dt><dd>{v}</dd></div>))}
          </dl>
          {x.import && <p>{t("tx.from_import")} : <Link className="text-brand-700 underline" to={`/imports/${x.import.id}`}>{x.import.filename}</Link></p>}
          <details><summary className="cursor-pointer font-medium">{t("tx.raw")}</summary><pre className="mt-2 overflow-x-auto rounded bg-slate-100 p-3 text-xs">{JSON.stringify(x.raw_data, null, 2)}</pre><p className="mt-1 text-xs text-slate-500">{t("tx.raw_hint")}</p></details>
          {x.matches.length > 0 && <div><h3 className="mb-1 font-semibold">{t("tx.matches")}</h3>{x.matches.map((m: any) => <p key={m.id}><Link className="text-brand-700 underline" to={`/reconciliations/${m.reconciliation_id}`}>{t("tx.match_score", { s: m.score })}</Link> — {t(`decision.${m.decision}`)}</p>)}</div>}
          {x.duplicates.length > 0 && <div><h3 className="mb-1 font-semibold">{t("nav.duplicates")}</h3>{x.duplicates.map((m: any) => <p key={m.id}>{t(`level.${m.level}`)} · {m.score} — {t(`decision.${m.decision}`)}</p>)}</div>}
          {x.corrections.length > 0 && (
            <div><h3 className="mb-1 font-semibold">{t("tx.corrections")}</h3>
              {x.corrections.map((c: any) => <div key={c.id} className="mb-1 rounded border border-slate-200 p-2"><div className="text-xs text-slate-500">{fmtDateTime(c.at, lang, membership?.timezone)} · {c.by}</div>{Object.entries(c.changes).map(([k, v]: any) => <div key={k}>{k}: <s>{String(v.old)}</s> → <strong>{String(v.new)}</strong></div>)}<div className="italic">{c.justification}</div></div>)}
            </div>
          )}
          {can("tx.edit") && !edit && <Button onClick={() => setEdit(true)}>{t("tx.correct")}</Button>}
          {edit && (
            <form onSubmit={save} className="space-y-3 rounded border border-slate-200 p-3">
              <div className="grid gap-3 sm:grid-cols-4">
                <Field label={t("common.amount")}><input className="input" inputMode="decimal" placeholder={x.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
                <Field label={t("common.fee")}><input className="input" inputMode="decimal" placeholder={x.fee} onChange={(e) => setForm({ ...form, fee: e.target.value })} /></Field>
                <Field label={t("common.status")}><select className="input" onChange={(e) => setForm({ ...form, status: e.target.value })}><option value="">—</option>{STATUSES.map((s) => <option key={s} value={s}>{t(`enum.status.${s}`)}</option>)}</select></Field>
                <Field label={t("common.type")}><select className="input" onChange={(e) => setForm({ ...form, type: e.target.value })}><option value="">—</option>{TYPES.map((s) => <option key={s} value={s}>{t(`enum.type.${s}`)}</option>)}</select></Field>
              </div>
              <Field label={t("common.justification")} hint={t("tx.justif_hint")}><textarea required minLength={3} className="input" rows={2} onChange={(e) => setForm({ ...form, justification: e.target.value })} /></Field>
              {err && <ErrorBox error={err} />}
              <div className="flex gap-2"><Button variant="primary" type="submit">{t("common.save")}</Button><Button type="button" onClick={() => setEdit(false)}>{t("common.cancel")}</Button></div>
            </form>
          )}
        </div>
      )}
    </Modal>
  );
}

function ManualEntry({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const { membership } = useAuth();
  const sources = useLoad(() => api<any[]>("/sources"), []);
  const [f, setF] = useState<any>({ type: "CREDIT", status: "SUCCESS", currency: membership?.default_currency ?? "XOF", occurred_at: "", amount: "", source_id: "", justification: "", external_id: "" });
  const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api("/transactions", { body: { ...f, external_id: f.external_id || null } }); onDone(); } catch (er) { setErr(er as ApiError); } };
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <Modal title={t("tx.manual")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("common.source")}><select required className="input" value={f.source_id} onChange={set("source_id")}><option value="">—</option>{sources.data?.filter((s) => s.status === "active").map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("common.reference")}><input className="input" value={f.external_id} onChange={set("external_id")} /></Field>
          <Field label={t("common.date")}><input required type="datetime-local" className="input" value={f.occurred_at} onChange={set("occurred_at")} /></Field>
          <Field label={t("common.amount")}><input required inputMode="decimal" className="input" value={f.amount} onChange={set("amount")} /></Field>
          <Field label={t("common.currency")}><input required maxLength={3} className="input" value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })} /></Field>
          <Field label={t("common.type")}><select className="input" value={f.type} onChange={set("type")}>{TYPES.map((s) => <option key={s} value={s}>{t(`enum.type.${s}`)}</option>)}</select></Field>
          <Field label={t("common.status")}><select className="input" value={f.status} onChange={set("status")}>{STATUSES.map((s) => <option key={s} value={s}>{t(`enum.status.${s}`)}</option>)}</select></Field>
        </div>
        <Field label={t("common.justification")}><textarea required minLength={3} className="input" rows={2} value={f.justification} onChange={set("justification")} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant="primary" type="submit">{t("common.save")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}
