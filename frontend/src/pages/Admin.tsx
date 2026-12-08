import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Card, ConfirmButton, ErrorBox, Field, Notice, PageHeader, Pagination, Spinner, Table } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDateTime } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const ROLES = ["owner", "accountant", "clerk", "auditor"];

export function Users() {
  const { t, lang } = useI18n();
  const { me, membership } = useAuth();
  const members = useLoad(() => api<any[]>("/organization/members"), []);
  const invites = useLoad(() => api<any[]>("/organization/invitations"), []);
  const [f, setF] = useState({ email: "", role: "accountant" }); const [err, setErr] = useState<ApiError | null>(null); const [link, setLink] = useState<string | null>(null);
  const invite = async (e: FormEvent) => { e.preventDefault(); setErr(null); setLink(null); try { const r = await api<any>("/organization/invitations", { body: f }); setLink(r.dev_link ?? null); setF({ ...f, email: "" }); invites.reload(); } catch (er) { setErr(er as ApiError); } };
  const act = async (fn: () => Promise<unknown>) => { setErr(null); try { await fn(); members.reload(); invites.reload(); } catch (er) { setErr(er as ApiError); } };
  return (
    <>
      <PageHeader title={t("users.title")} subtitle={t("users.subtitle")} />
      {err && <div className="mb-3"><ErrorBox error={err} /></div>}
      <Card title={t("users.invite")}>
        <form onSubmit={invite} className="grid gap-3 sm:grid-cols-4">
          <div className="sm:col-span-2"><Field label={t("auth.email")} htmlFor="ie"><input id="ie" type="email" required className="input" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field></div>
          <Field label={t("users.role")} htmlFor="ir"><select id="ir" className="input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{t(`role.${r}`)}</option>)}</select></Field>
          <div className="flex items-end"><Button variant="primary" type="submit">{t("users.send")}</Button></div>
        </form>
        {link && <div className="mt-3"><Notice tone="amber"><strong>{t("auth.dev_link")}</strong><br /><span className="break-all">{window.location.origin + link.replace(/^https?:\/\/[^/]+/, "")}</span></Notice></div>}
        <p className="mt-3 text-xs text-slate-500">{t("users.roles_help")}</p>
      </Card>
      <h2 className="mb-2 mt-6 text-sm font-semibold">{t("users.members")}</h2>
      {members.loading && !members.data ? <Spinner /> : (
        <Table head={[t("auth.email"), t("auth.name"), t("users.role"), t("common.date"), ""]}>
          {members.data?.map((m) => (
            <tr key={m.user_id}><td className="td">{m.email}{m.user_id === me?.id && <> <Badge tone="blue">{t("users.you")}</Badge></>}</td><td className="td">{m.name || "—"}</td>
              <td className="td"><select aria-label={t("users.role")} className="input w-auto" value={m.role} onChange={(e) => act(() => api(`/organization/members/${m.user_id}`, { method: "PATCH", body: { role: e.target.value } }))}>{ROLES.map((r) => <option key={r} value={r}>{t(`role.${r}`)}</option>)}</select></td>
              <td className="td">{fmtDateTime(m.since, lang, membership?.timezone)}</td>
              <td className="td"><ConfirmButton size="sm" variant="danger" message={t("users.confirm_remove")} onConfirm={() => act(() => api(`/organization/members/${m.user_id}`, { method: "DELETE" }))}>{t("users.remove")}</ConfirmButton></td></tr>
          ))}
        </Table>
      )}
      <h2 className="mb-2 mt-6 text-sm font-semibold">{t("users.pending")}</h2>
      {!invites.data?.length ? <Notice>{t("users.no_pending")}</Notice> : (
        <Table head={[t("auth.email"), t("users.role"), t("users.expires"), ""]}>
          {invites.data.map((i) => <tr key={i.id}><td className="td">{i.email}</td><td className="td">{t(`role.${i.role}`)}</td><td className="td">{fmtDateTime(i.expires_at, lang, membership?.timezone)}</td><td className="td"><Button size="sm" onClick={() => act(() => api(`/organization/invitations/${i.id}`, { method: "DELETE" }))}>{t("users.revoke")}</Button></td></tr>)}
        </Table>
      )}
    </>
  );
}

export function Audit() {
  const nav = useNavigate();
  const { t, lang } = useI18n();
  const { membership } = useAuth();
  const [f, setF] = useState({ action: "", actor: "", result: "", date_from: "", date_to: "" }); const [page, setPage] = useState(1);
  const list = useLoad(() => api<any>("/audit-logs", { params: { ...f, page, page_size: 30 } }), [f.action, f.actor, f.result, f.date_from, f.date_to, page]);
  const set = (k: string) => (e: { target: { value: string } }) => { setF({ ...f, [k]: e.target.value }); setPage(1); };
  return (
    <>
      <PageHeader title={t("audit.title")} subtitle={t("audit.subtitle")} actions={<>
        <Button onClick={async () => { await api("/exports", { body: { report_type: "audit_log", format: "csv", lang, filters: { date_from: f.date_from, date_to: f.date_to } } }); nav("/reports"); }}>{t("audit.export")}</Button></>} />
      <form className="card mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5" aria-label={t("common.filters")} onSubmit={(e) => e.preventDefault()}>
        <Field label={t("common.action")} htmlFor="au1"><input id="au1" className="input" placeholder="import, match, export…" value={f.action} onChange={set("action")} /></Field>
        <Field label={t("common.actor")} htmlFor="au2"><input id="au2" className="input" value={f.actor} onChange={set("actor")} /></Field>
        <Field label={t("common.result")} htmlFor="au3"><select id="au3" className="input" value={f.result} onChange={set("result")}><option value="">{t("common.all")}</option>{["success", "failure", "denied"].map((r) => <option key={r} value={r}>{t(`audit.result.${r}`)}</option>)}</select></Field>
        <Field label={t("common.date_from")} htmlFor="au4"><input id="au4" type="date" className="input" value={f.date_from} onChange={set("date_from")} /></Field>
        <Field label={t("common.date_to")} htmlFor="au5"><input id="au5" type="date" className="input" value={f.date_to} onChange={set("date_to")} /></Field>
      </form>
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : (
        <>
          <Table head={[t("common.date"), t("common.actor"), t("common.action"), t("common.resource"), t("common.result"), t("common.details")]}>
            {list.data.items.map((a: any) => (
              <tr key={a.id}><td className="td whitespace-nowrap">{fmtDateTime(a.timestamp, lang, membership?.timezone)}</td><td className="td">{a.actor ?? "—"}</td>
                <td className="td"><div className="font-medium">{t(`audit.action.${a.action}`)}</div><code className="text-xs text-slate-500">{a.action}</code></td>
                <td className="td text-xs">{a.entity_type} {a.entity_id?.slice(0, 8)}</td>
                <td className="td"><Badge tone={a.result === "success" ? "green" : a.result === "denied" ? "amber" : "red"}>{t(`audit.result.${a.result}`)}</Badge></td>
                <td className="td max-w-md"><details><summary className="cursor-pointer text-xs">{t("common.details")}</summary><pre className="mt-1 whitespace-pre-wrap break-all text-xs">{JSON.stringify(a.metadata, null, 1)}</pre><p className="text-xs text-slate-500">{a.ip} · {a.correlation_id}</p></details></td></tr>
            ))}
          </Table>
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
    </>
  );
}

export function NotFound() {
  const { t } = useI18n();
  return <Notice tone="amber">{t("common.not_found")}</Notice>;
}
