import { useState, type FormEvent } from "react";
import { Badge, Button, Card, ConfirmButton, Empty, ErrorBox, Field, Modal, Notice, PageHeader, Spinner, Table, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const TYPES = ["internal", "provider_statement", "manual", "api"];

export default function Sources() {
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const manage = can("sources.manage");
  const list = useLoad(() => api<any[]>("/sources"), []);
  const templates = useLoad(() => api<any[]>("/mapping-templates"), []);
  const [show, setShow] = useState(false);
  const [runs, setRuns] = useState<{ id: string; rows: any[] } | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const toggle = async (s: any) => { setErr(null); try { await api(`/sources/${s.id}`, { method: "PATCH", body: { status: s.status === "active" ? "disabled" : "active" } }); list.reload(); } catch (e) { setErr(e as ApiError); } };
  const sync = async (s: any) => { setErr(null); try { await api(`/sources/${s.id}/sync`, { method: "POST" }); list.reload(); setTimeout(async () => setRuns({ id: s.id, rows: await api<any[]>(`/sources/${s.id}/sync-runs`) }), 800); } catch (e) { setErr(e as ApiError); } };
  const delTpl = async (id: string) => { await api(`/mapping-templates/${id}`, { method: "DELETE" }); templates.reload(); };
  return (
    <>
      <PageHeader title={t("src.title")} subtitle={t("src.subtitle")} actions={manage ? <Button variant="primary" onClick={() => setShow(true)}>{t("src.new")}</Button> : undefined} />
      {err && <div className="mb-3"><ErrorBox error={err} /></div>}
      {list.loading && !list.data ? <Spinner /> : !list.data?.length ? <Empty>{t("src.empty")}</Empty> : (
        <Table head={[t("src.label"), t("common.type"), t("src.provider"), t("common.status"), t("src.tx_count"), t("src.last_import"), ""]}>
          {list.data.map((s: any) => (
            <tr key={s.id}>
              <td className="td font-medium">{s.label}</td><td className="td">{t(`src.type.${s.type}`)}</td><td className="td">{s.provider || "—"}</td>
              <td className="td"><Badge tone={statusTone(s.status === "active" ? "completed" : "failed")}>{t(`src.st.${s.status}`)}</Badge></td>
              <td className="td text-right">{s.transactions}</td><td className="td whitespace-nowrap">{fmtDateTime(s.last_import_at, lang, membership?.timezone)}</td>
              <td className="td whitespace-nowrap">{manage && <>
                <Button size="sm" onClick={() => toggle(s)}>{s.status === "active" ? t("src.disable") : t("src.enable")}</Button>{" "}
                {s.type === "api" && s.status === "active" && <Button size="sm" onClick={() => sync(s)}>{t("src.sync")}</Button>}{" "}
                {s.type === "api" && <Button size="sm" onClick={async () => setRuns({ id: s.id, rows: await api<any[]>(`/sources/${s.id}/sync-runs`) })}>{t("src.runs")}</Button>}</>}</td>
            </tr>
          ))}
        </Table>
      )}
      {runs && <Card title={t("src.runs")} className="mt-5">{runs.rows.length ? <Table head={[t("common.date"), t("common.status"), t("src.fetched"), t("src.created"), t("src.skipped"), t("src.cursor")]}>{runs.rows.map((r) => <tr key={r.id}><td className="td">{fmtDateTime(r.started_at, lang, membership?.timezone)}</td><td className="td">{r.status}</td><td className="td">{r.fetched}</td><td className="td">{r.created}</td><td className="td">{r.skipped}</td><td className="td">{r.cursor_after ?? "—"}</td></tr>)}</Table> : <p className="text-sm text-slate-600">{t("common.no_data")}</p>}</Card>}
      <h2 className="mb-2 mt-6 text-sm font-semibold">{t("src.templates")}</h2>
      {!templates.data?.length ? <Notice>{t("src.no_templates")}</Notice> : (
        <Table head={[t("src.label"), t("common.source"), t("src.mapping"), ""]}>
          {templates.data.map((m: any) => <tr key={m.id}><td className="td font-medium">{m.name}</td><td className="td">{list.data?.find((s) => s.id === m.source_id)?.label ?? "—"}</td><td className="td text-xs">{Object.entries(m.config.mapping ?? {}).map(([k, v]) => `${k}←${v}`).join(", ")}</td><td className="td">{manage && <ConfirmButton size="sm" message={t("common.confirm_delete")} onConfirm={() => delTpl(m.id)}>{t("common.delete")}</ConfirmButton>}</td></tr>)}
        </Table>
      )}
      {show && <NewSource onClose={() => setShow(false)} onDone={() => { setShow(false); list.reload(); }} />}
    </>
  );
}

function NewSource({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const [f, setF] = useState({ label: "", type: "internal", provider: "" }); const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api("/sources", { body: f }); onDone(); } catch (er) { setErr(er as ApiError); } };
  return (
    <Modal title={t("src.new")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("src.label")}><input required className="input" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} /></Field>
        <Field label={t("common.type")}><select className="input" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{TYPES.map((x) => <option key={x} value={x}>{t(`src.type.${x}`)}</option>)}</select></Field>
        <Field label={t("src.provider")} hint={f.type === "api" ? t("src.provider_hint") : undefined}><input className="input" value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant="primary" type="submit">{t("common.save")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}
