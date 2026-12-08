import { useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, Modal, Notice, PageHeader, Pagination, Spinner, Table, Field, severityTone, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtAmount, fmtDateTime } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const TYPES = ["MISSING_INTERNAL", "MISSING_PROVIDER", "AMOUNT_MISMATCH", "DATE_MISMATCH", "STATUS_MISMATCH", "DUPLICATE_CANDIDATE", "FEE_VARIANCE", "REFUND_OR_REVERSAL", "CURRENCY_MISMATCH"];

export function AnomaliesList() {
  const { t, lang } = useI18n();
  const { membership } = useAuth();
  const [sp, setSp] = useSearchParams();
  const [page, setPage] = useState(1);
  const get = (k: string) => sp.get(k) ?? "";
  const setParam = (k: string, v: string) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }); setPage(1); };
  const assignees = useLoad(() => api<any[]>("/organization/assignees"), []);
  const list = useLoad(() => api<any>("/anomalies", { params: { assigned_to: get("assigned_to"), type: get("type"), severity: get("severity"), status: get("status"), reconciliation_id: get("reconciliation_id"), min_age_days: get("min_age_days"), page, page_size: 25 } }), [sp.toString(), page]);
  return (
    <>
      <PageHeader title={t("anom.title")} subtitle={t("anom.subtitle")} />
      <form className="card mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4" aria-label={t("common.filters")} onSubmit={(e) => e.preventDefault()}>
        <div><label className="label" htmlFor="a1">{t("common.type")}</label><select id="a1" className="input" value={get("type")} onChange={(e) => setParam("type", e.target.value)}><option value="">{t("common.all")}</option>{TYPES.map((x) => <option key={x} value={x}>{t(`enum.anomaly.${x}`)}</option>)}</select></div>
        <div><label className="label" htmlFor="a2">{t("common.severity")}</label><select id="a2" className="input" value={get("severity")} onChange={(e) => setParam("severity", e.target.value)}><option value="">{t("common.all")}</option>{["high", "medium", "low"].map((x) => <option key={x} value={x}>{t(`enum.severity.${x}`)}</option>)}</select></div>
        <div><label className="label" htmlFor="a3">{t("common.status")}</label><select id="a3" className="input" value={get("status")} onChange={(e) => setParam("status", e.target.value)}><option value="">{t("common.all")}</option><option value="active">{t("anom.active")}</option>{["open", "in_review", "resolved"].map((x) => <option key={x} value={x}>{t(`enum.astatus.${x}`)}</option>)}</select></div>
        <div><label className="label" htmlFor="a5">{t("anom.owner")}</label><select id="a5" className="input" value={get("assigned_to")} onChange={(e) => setParam("assigned_to", e.target.value)}><option value="">{t("common.all")}</option>{assignees.data?.map((u: any) => <option key={u.user_id} value={u.user_id}>{u.name || u.email}</option>)}</select></div>
        <div><label className="label" htmlFor="a4">{t("anom.min_age")}</label><input id="a4" type="number" min={0} className="input" value={get("min_age_days")} onChange={(e) => setParam("min_age_days", e.target.value)} /></div>
      </form>
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : !list.data?.items.length ? <Empty>{t("anom.none")}</Empty> : (
        <>
          <Table head={[t("common.type"), t("common.severity"), t("common.status"), t("common.amount"), t("common.explanation"), t("common.date")]}>
            {list.data.items.map((a: any) => (
              <tr key={a.id} className="hover:bg-slate-50">
                <td className="td"><Link className="font-medium text-brand-700 underline" to={`/anomalies/${a.id}`}>{a.type_label}</Link></td>
                <td className="td"><Badge tone={severityTone(a.severity)}>{a.severity_label}</Badge></td>
                <td className="td"><Badge tone={statusTone(a.status)}>{a.status_label}</Badge></td>
                <td className="td text-right tabular-nums">{fmtAmount(a.amount_value, lang)} {a.currency}</td>
                <td className="td max-w-xl">{a.explanation}</td>
                <td className="td whitespace-nowrap">{fmtDateTime(a.detected_at, lang, membership?.timezone)}</td>
              </tr>
            ))}
          </Table>
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
    </>
  );
}

function TxCard({ title, tx }: { title: string; tx: any }) {
  const { t, lang } = useI18n();
  const { membership } = useAuth();
  if (!tx) return <Card title={title}><p className="text-sm text-slate-500">{t("anom.no_tx")}</p></Card>;
  return (
    <Card title={title}>
      <dl className="grid grid-cols-2 gap-2 text-sm">
        <div><dt className="text-xs uppercase text-slate-500">{t("common.reference")}</dt><dd>{tx.external_id || "—"}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.source")}</dt><dd>{tx.source_label}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.amount")}</dt><dd className="tabular-nums">{fmtAmount(tx.amount, lang)} {tx.currency}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.date")}</dt><dd>{fmtDateTime(tx.occurred_at, lang, membership?.timezone)}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.type")}</dt><dd>{t(`enum.type.${tx.type}`)}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.status")}</dt><dd>{t(`enum.status.${tx.status}`)}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.fee")}</dt><dd>{fmtAmount(tx.fee, lang)}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">{t("common.counterparty")}</dt><dd>{tx.counterparty ?? "—"}</dd></div>
      </dl>
    </Card>
  );
}

export function AnomalyDetail() {
  const { id } = useParams();
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const d = useLoad(() => api<any>(`/anomalies/${id}`), [id]);
  const assignees = useLoad(() => (can("recon.decide") ? api<any[]>("/organization/assignees") : Promise.resolve([])), []);
  const [comment, setComment] = useState(""); const [err, setErr] = useState<ApiError | null>(null);
  const [decide, setDecide] = useState<"confirmed" | "rejected" | null>(null);
  const a = d.data;
  const closed = a?.reconciliation?.status === "closed";
  const patch = async (body: any) => { setErr(null); try { await api(`/anomalies/${id}`, { method: "PATCH", body }); d.reload(); } catch (e) { setErr(e as ApiError); } };
  const addComment = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api(`/anomalies/${id}/comments`, { body: { body: comment } }); setComment(""); d.reload(); } catch (er) { setErr(er as ApiError); } };
  return (
    <>
      <PageHeader title={a?.type_label ?? t("anom.title")} subtitle={a ? <span className="flex flex-wrap items-center gap-2"><Badge tone={severityTone(a.severity)}>{a.severity_label}</Badge><Badge tone={statusTone(a.status)}>{a.status_label}</Badge>{a.reconciliation && <Link className="text-brand-700 underline" to={`/reconciliations/${a.reconciliation.id}`}>{a.reconciliation.name}</Link>}</span> : undefined}
        actions={<Link className="btn btn-secondary" to="/anomalies">{t("common.back")}</Link>} />
      {d.loading && !a ? <Spinner /> : d.error ? <ErrorBox error={d.error} /> : a && (
        <div className="space-y-5">
          {closed && <Notice tone="amber">{t("anom.closed")}</Notice>}
          <Card title={t("anom.why")}>
            <p className="text-sm">{a.explanation}</p>
            <p className="mt-2 text-sm"><strong>{t("anom.suggested")} :</strong> {a.suggested_action}</p>
            <p className="mt-2 text-xs text-slate-500">{t("anom.rule")} : <code>{a.rule_code}</code>{a.confidence != null && <> · {t("common.score")} {a.confidence}</>}</p>
          </Card>
          <div className="grid gap-5 md:grid-cols-2"><TxCard title={t("anom.side_a")} tx={a.tx_a} /><TxCard title={t("anom.side_b")} tx={a.tx_b} /></div>
          {a.related?.length > 0 && <Card title={t("anom.related")}>{a.related.map((r: any) => <p key={r.id} className="text-sm">{r.external_id || r.id.slice(0, 8)} — {fmtAmount(r.amount, lang)} {r.currency} — {fmtDateTime(r.occurred_at, lang, membership?.timezone)} — {t(`enum.type.${r.type}`)}</p>)}</Card>}
          {a.compared_fields?.length > 0 && (
            <Card title={t("anom.compared")}>
              <Table head={[t("anom.field"), "A", "B", t("anom.result")]}>
                {a.compared_fields.map((c: any) => <tr key={c.field} className={c.equal ? "" : "bg-amber-50"}><td className="td font-medium">{t(`sig.${c.field}`)}</td><td className="td">{c.a ?? "—"}</td><td className="td">{c.b ?? "—"}</td><td className="td">{c.equal ? <Badge tone="green">{t("anom.equal")}</Badge> : <Badge tone="amber">{t("anom.differs")}</Badge>}</td></tr>)}
              </Table>
            </Card>
          )}
          {a.match && (
            <Card title={t("anom.match")} actions={can("recon.decide") && !closed ? <><Button size="sm" onClick={() => setDecide("confirmed")}>{t("rec.confirm")}</Button><Button size="sm" onClick={() => setDecide("rejected")}>{t("rec.reject")}</Button></> : undefined}>
              <p className="text-sm">{t("common.score")} <strong>{a.match.score}</strong> · {t(`level.${a.match.level}`)} · {t(`decision.${a.match.decision}`)} · <span className="text-slate-500">{a.match.stage} / {a.match.rule_version}</span></p>
              <ul className="mt-2 text-sm">{a.match.signals.items?.map((i: any) => <li key={i.name}>{i.matched ? "✔" : "✘"} {t(`sig.${i.name}`)} — {i.weight}/{i.max}</li>)}</ul>
            </Card>
          )}
          {can("recon.decide") && !closed && (
            <Card title={t("anom.handling")}>
              <div className="flex flex-wrap items-end gap-3">
                <Field label={t("anom.assign")}><select className="input" value={a.assigned_to ?? ""} onChange={(e) => patch(e.target.value ? { assigned_to: e.target.value } : { unassign: true })}><option value="">{t("anom.unassigned")}</option>{assignees.data?.map((u: any) => <option key={u.user_id} value={u.user_id}>{u.name || u.email}</option>)}</select></Field>
                {a.status !== "in_review" && <Button onClick={() => patch({ status: "in_review" })}>{t("anom.set_review")}</Button>}
                {a.status !== "resolved" ? <Button variant="primary" onClick={() => patch({ status: "resolved" })}>{t("anom.resolve")}</Button> : <Button onClick={() => patch({ status: "open" })}>{t("anom.reopen")}</Button>}
              </div>
              {err && <div className="mt-3"><ErrorBox error={err} /></div>}
            </Card>
          )}
          <Card title={t("anom.history")}>
            <ol className="space-y-3 text-sm">
              {a.history.map((h: any, i: number) => (
                <li key={i} className="border-l-2 border-slate-300 pl-3">
                  <div className="text-xs text-slate-500">{fmtDateTime(h.at, lang, membership?.timezone)} · {h.by ?? "—"}</div>
                  {h.kind === "comment" ? <p>{h.text}</p> : <p><strong>{t(`audit.action.${h.action}`)}</strong> {Object.entries(h.details ?? {}).map(([k, v]: any) => typeof v === "object" ? `${k}: ${v.old ?? "—"} → ${v.new ?? "—"}` : `${k}: ${v}`).join(" ; ")}</p>}
                </li>
              ))}
              {!a.history.length && <li className="text-slate-500">{t("anom.no_history")}</li>}
            </ol>
            {can("recon.decide") && (
              <form onSubmit={addComment} className="mt-4 flex gap-2"><input className="input" required aria-label={t("common.comment")} placeholder={t("anom.comment_ph")} value={comment} onChange={(e) => setComment(e.target.value)} /><Button type="submit" variant="primary">{t("anom.comment")}</Button></form>
            )}
          </Card>
        </div>
      )}
      {decide && a?.match && <MatchDecision matchId={a.match.id} d={decide} onClose={() => setDecide(null)} onDone={() => { setDecide(null); d.reload(); }} />}
    </>
  );
}

function MatchDecision({ matchId, d, onClose, onDone }: { matchId: string; d: "confirmed" | "rejected"; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const [comment, setComment] = useState(""); const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api(`/matches/${matchId}/decision`, { body: { decision: d, comment: comment || null } }); onDone(); } catch (er) { setErr(er as ApiError); } };
  return (
    <Modal title={d === "confirmed" ? t("rec.confirm_title") : t("rec.reject_title")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("common.comment")} hint={d === "confirmed" ? t("rec.comment_hint") : undefined}><textarea className="input" rows={3} value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant={d === "rejected" ? "danger" : "primary"} type="submit">{d === "confirmed" ? t("rec.confirm") : t("rec.reject")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}
