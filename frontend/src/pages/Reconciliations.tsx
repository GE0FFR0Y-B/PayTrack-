import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, Field, Modal, Notice, PageHeader, Pagination, Spinner, Stat, Table, severityTone, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtAmount, fmtDate, fmtDateTime, fmtPct } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

export function ReconciliationsList() {
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const nav = useNavigate();
  const [page, setPage] = useState(1);
  const [show, setShow] = useState(false);
  const list = useLoad(() => api<any>("/reconciliations", { params: { page, page_size: 20 } }), [page]);
  return (
    <>
      <PageHeader title={t("rec.title")} subtitle={t("rec.subtitle")} actions={can("recon.create") ? <Button variant="primary" onClick={() => setShow(true)}>{t("rec.new")}</Button> : undefined} />
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : !list.data?.items.length ? <Empty>{t("rec.empty")}</Empty> : (
        <>
          <Table head={[t("rec.name"), t("rec.period"), t("common.status"), t("dash.rate"), t("rec.anomalies"), t("common.date")]}>
            {list.data.items.map((r: any) => (
              <tr key={r.id}>
                <td className="td"><Link className="text-brand-700 underline" to={`/reconciliations/${r.id}`}>{r.name}</Link><div className="text-xs text-slate-500">{r.source_a.label} ↔ {r.source_b.label}</div></td>
                <td className="td whitespace-nowrap">{fmtDate(r.period_start, lang)} → {fmtDate(r.period_end, lang)}</td>
                <td className="td"><Badge tone={statusTone(r.status)}>{t(`rec.st.${r.status}`)}</Badge></td>
                <td className="td">{fmtPct(r.summary?.rate, lang)}</td><td className="td">{r.summary?.anomalies?.open ?? "—"} / {r.summary?.anomalies?.total ?? "—"}</td>
                <td className="td whitespace-nowrap">{fmtDateTime(r.created_at, lang, membership?.timezone)}</td>
              </tr>
            ))}
          </Table>
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
      {show && <NewReconciliation onClose={() => setShow(false)} onCreated={(id) => nav(`/reconciliations/${id}`)} />}
    </>
  );
}

function NewReconciliation({ onClose, onCreated }: { onClose: () => void; onCreated: (id: string) => void }) {
  const { t } = useI18n();
  const sources = useLoad(() => api<any[]>("/sources"), []);
  const [f, setF] = useState({ name: "", period_start: "", period_end: "", source_a_id: "", source_b_id: "" });
  const [err, setErr] = useState<ApiError | null>(null); const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => { e.preventDefault(); setBusy(true); setErr(null); try { const r = await api<any>("/reconciliations", { body: { ...f, name: f.name || null } }); onCreated(r.id); } catch (er) { setErr(er as ApiError); setBusy(false); } };
  const opts = sources.data?.filter((s) => s.status === "active") ?? [];
  const ready = f.period_start && f.period_end && f.source_a_id && f.source_b_id;
  const vol = useLoad(async () => {
    if (!ready) return null;
    const q = (sid: string) => api<any>("/transactions", { params: { source_id: sid, date_from: f.period_start, date_to: f.period_end, excluded: "false", page_size: 1 } }).then((r) => r.total as number);
    return { a: await q(f.source_a_id), b: await q(f.source_b_id) };
  }, [f.period_start, f.period_end, f.source_a_id, f.source_b_id]);
  return (
    <Modal title={t("rec.new")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("rec.name")}><input className="input" value={f.name} onChange={set("name")} placeholder={t("rec.name_ph")} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("common.date_from")}><input required type="date" className="input" value={f.period_start} onChange={set("period_start")} /></Field>
          <Field label={t("common.date_to")}><input required type="date" className="input" value={f.period_end} onChange={set("period_end")} /></Field>
        </div>
        <Field label={t("rec.source_a")} hint={t("rec.source_a_hint")}><select required className="input" value={f.source_a_id} onChange={set("source_a_id")}><option value="">—</option>{opts.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
        <Field label={t("rec.source_b")} hint={t("rec.source_b_hint")}><select required className="input" value={f.source_b_id} onChange={set("source_b_id")}><option value="">—</option>{opts.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></Field>
        {vol.data && <Notice tone={vol.data.a && vol.data.b ? "blue" : "amber"}>{t("rec.volume", { a: vol.data.a, b: vol.data.b })}{!(vol.data.a && vol.data.b) && <> {t("rec.volume_warn")}</>}</Notice>}
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant="primary" type="submit" disabled={busy}>{t("rec.start")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}

export function ReconciliationDetail() {
  const { id } = useParams();
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const [tab, setTab] = useState<"matches" | "anomalies" | "close">("matches");
  const [level, setLevel] = useState(""); const [decision, setDecision] = useState(""); const [page, setPage] = useState(1);
  const [decide, setDecide] = useState<{ m: any; d: "confirmed" | "rejected" } | null>(null);
  const [closing, setClosing] = useState(false); const [adj, setAdj] = useState(false);
  const r = useLoad(() => api<any>(`/reconciliations/${id}`), [id]);
  const running = r.data && ["queued", "running"].includes(r.data.status);
  const reload = r.reload;
  useEffect(() => { if (!running) return; const h = setInterval(reload, 1500); return () => clearInterval(h); }, [running, reload]);
  const matches = useLoad(() => (r.data && !running ? api<any>(`/reconciliations/${id}/matches`, { params: { level, decision, page, page_size: 20 } }) : Promise.resolve(null)), [id, level, decision, page, running]);
  const anoms = useLoad(() => (r.data && !running ? api<any>("/anomalies", { params: { reconciliation_id: id, page_size: 100 } }) : Promise.resolve(null)), [id, running, r.data?.summary?.anomalies?.open]);
  const adjustments = useLoad(() => (r.data?.status === "closed" ? api<any[]>(`/reconciliations/${id}/adjustments`) : Promise.resolve([])), [id, r.data?.status]);
  const x = r.data; const s = x?.summary;
  const rerun = async () => { await api(`/reconciliations/${id}/rerun`, { method: "POST" }); r.reload(); };
  return (
    <>
      <PageHeader title={x?.name ?? t("rec.title")} subtitle={x ? `${fmtDate(x.period_start, lang)} → ${fmtDate(x.period_end, lang)} · ${x.source_a.label} ↔ ${x.source_b.label}` : undefined}
        actions={<><Link className="btn btn-secondary" to="/reconciliations">{t("common.back")}</Link>
          {x && can("recon.create") && x.status !== "closed" && !running && <Button onClick={rerun}>{t("rec.rerun")}</Button>}
          {x && can("export.create") && <Link className="btn btn-secondary" to={`/reports?reconciliation_id=${id}`}>{t("nav.reports")}</Link>}</>} />
      {r.loading && !x ? <Spinner /> : r.error ? <ErrorBox error={r.error} /> : x && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-3"><Badge tone={statusTone(x.status)}>{t(`rec.st.${x.status}`)}</Badge>{running && <Spinner label={t("rec.running")} />}<span className="text-xs text-slate-500">{t("rec.rules", { v: x.rule_version || "—" })}</span>
            {x.status === "closed" && <span className="text-sm">{t("rec.closed_by", { who: x.closed_by ?? "—", when: fmtDateTime(x.closed_at, lang, membership?.timezone) })}</span>}</div>
          {x.status === "failed" && <Notice tone="red">{t("rec.failed")}</Notice>}
          {s && s.eligible_total >= 0 && x.status !== "queued" && x.status !== "running" && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
                <Stat label={t("dash.eligible")} value={fmtAmount(s.eligible_total, lang)} hint={`A ${s.eligible_a} · B ${s.eligible_b}`} />
                <Stat label={t("dash.matched")} value={fmtAmount(s.matched_total, lang)} tone="green" />
                <Stat label={t("dash.unmatched")} value={fmtAmount(s.unmatched_total, lang)} tone={s.unmatched_total ? "amber" : undefined} hint={t("dash.to_review", { n: s.to_review_total })} />
                <Stat label={t("dash.rate")} value={fmtPct(s.rate, lang)} />
                <Stat label={t("rec.anomalies")} value={`${s.anomalies.open} / ${s.anomalies.total}`} tone={s.anomalies.open ? "red" : "green"} hint={t("rec.open_total")} />
              </div>
              {Object.keys(s.unmatched_value).length > 0 && <p className="text-sm text-slate-700">{t("rec.unmatched_value")} : {Object.entries(s.unmatched_value).map(([c, v]) => `${fmtAmount(v as string, lang)} ${c}`).join(" · ")} <span className="text-xs text-slate-500">({t("dash.no_mix")})</span></p>}
              <div role="tablist" aria-label="tabs" className="flex gap-1 border-b border-slate-200">
                {(["matches", "anomalies", "close"] as const).map((k) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-4 py-2 text-sm ${tab === k ? "border-brand-700 font-semibold text-brand-800" : "border-transparent text-slate-600"}`}>{t(`rec.tab.${k}`)}{k === "anomalies" && anoms.data ? ` (${anoms.data.total})` : ""}</button>)}
              </div>
              {tab === "matches" && (
                <div>
                  <div className="mb-3 flex gap-3">
                    <select aria-label={t("common.level")} className="input w-auto" value={level} onChange={(e) => { setLevel(e.target.value); setPage(1); }}><option value="">{t("common.all")} ({t("common.level")})</option><option value="strong">{t("level.strong")}</option><option value="review">{t("level.review")}</option></select>
                    <select aria-label={t("common.decision")} className="input w-auto" value={decision} onChange={(e) => { setDecision(e.target.value); setPage(1); }}><option value="">{t("common.all")} ({t("common.decision")})</option>{["proposed", "confirmed", "rejected"].map((v) => <option key={v} value={v}>{t(`decision.${v}`)}</option>)}</select>
                  </div>
                  {matches.loading && !matches.data ? <Spinner /> : !matches.data?.items.length ? <Empty>{t("rec.no_matches")}</Empty> : (
                    <>
                      <Table head={[t("rec.tx_a"), t("rec.tx_b"), t("common.amount"), t("common.score"), t("common.level"), t("common.decision"), ""]}>
                        {matches.data.items.map((m: any) => (
                          <tr key={m.id}>
                            <td className="td">{m.tx_a.external_id || "—"}<div className="text-xs text-slate-500">{fmtDateTime(m.tx_a.occurred_at, lang, membership?.timezone)}</div></td>
                            <td className="td">{m.tx_b.external_id || "—"}<div className="text-xs text-slate-500">{fmtDateTime(m.tx_b.occurred_at, lang, membership?.timezone)}</div></td>
                            <td className="td text-right tabular-nums">{fmtAmount(m.tx_a.amount, lang)} {m.tx_a.currency}{m.tx_a.amount !== m.tx_b.amount && <div className="text-xs text-red-800">≠ {fmtAmount(m.tx_b.amount, lang)} {m.tx_b.currency}</div>}</td>
                            <td className="td"><details><summary className="cursor-pointer">{m.score}</summary><ul className="mt-1 text-xs">{m.signals.items?.map((i: any) => <li key={i.name}>{t(`sig.${i.name}`)} : {i.weight}/{i.max}</li>)}<li className="text-slate-500">{m.stage}</li></ul></details></td>
                            <td className="td"><Badge tone={m.level === "strong" ? "green" : "amber"}>{t(`level.${m.level}`)}</Badge>{m.signals.ambiguous && <> <Badge tone="amber">{t("rec.ambiguous")}</Badge></>}</td>
                            <td className="td"><Badge tone={statusTone(m.decision)}>{t(`decision.${m.decision}`)}</Badge></td>
                            <td className="td whitespace-nowrap">{can("recon.decide") && x.status !== "closed" && <><Button size="sm" onClick={() => setDecide({ m, d: "confirmed" })}>{t("rec.confirm")}</Button> <Button size="sm" onClick={() => setDecide({ m, d: "rejected" })}>{t("rec.reject")}</Button></>}</td>
                          </tr>
                        ))}
                      </Table>
                      <Pagination page={matches.data.page} pageSize={matches.data.page_size} total={matches.data.total} onPage={setPage} />
                    </>
                  )}
                </div>
              )}
              {tab === "anomalies" && (anoms.loading && !anoms.data ? <Spinner /> : !anoms.data?.items.length ? <Empty>{t("anom.none")}</Empty> : (
                <Table head={[t("common.type"), t("common.severity"), t("common.status"), t("common.explanation")]}>
                  {anoms.data.items.map((a: any) => <tr key={a.id}><td className="td"><Link className="text-brand-700 underline" to={`/anomalies/${a.id}`}>{a.type_label}</Link></td><td className="td"><Badge tone={severityTone(a.severity)}>{a.severity_label}</Badge></td><td className="td"><Badge tone={statusTone(a.status)}>{a.status_label}</Badge></td><td className="td">{a.explanation}</td></tr>)}
                </Table>
              ))}
              {tab === "close" && (
                <Card title={t("rec.close_title")}>
                  {x.status === "closed" ? (
                    <div className="space-y-3 text-sm">
                      <Notice tone="green">{t("rec.closed_notice")}</Notice>
                      {x.close_notes && <p><strong>{t("rec.close_notes")} :</strong> {x.close_notes}</p>}
                      {x.close_result?.reservations && <Notice tone="amber">{t("rec.reservations", { n: x.close_result.open_anomalies })}</Notice>}
                      <h3 className="font-semibold">{t("rec.adjustments")}</h3>
                      {adjustments.data?.length ? <Table head={[t("common.date"), t("common.amount"), t("common.reason"), t("common.by")]}>{adjustments.data.map((a: any) => <tr key={a.id}><td className="td">{fmtDateTime(a.created_at, lang, membership?.timezone)}</td><td className="td">{fmtAmount(a.amount, lang)} {a.currency}</td><td className="td">{a.reason}</td><td className="td">{a.by}</td></tr>)}</Table> : <p className="text-slate-600">{t("rec.no_adjustments")}</p>}
                      {can("recon.close") && <Button onClick={() => setAdj(true)}>{t("rec.add_adjustment")}</Button>}
                    </div>
                  ) : (
                    <div className="space-y-3 text-sm"><p>{t("rec.close_help")}</p>
                      {s.anomalies.open > 0 && <Notice tone="amber">{t("rec.close_open", { n: s.anomalies.open })}</Notice>}
                      {can("recon.close") ? <Button variant="primary" onClick={() => setClosing(true)}>{t("rec.close_btn")}</Button> : <p className="text-slate-600">{t("common.forbidden")}</p>}</div>
                  )}
                </Card>
              )}
            </>
          )}
        </div>
      )}
      {decide && <DecideModal m={decide.m} d={decide.d} onClose={() => setDecide(null)} onDone={() => { setDecide(null); matches.reload(); r.reload(); anoms.reload(); }} />}
      {closing && x && <CloseModal id={x.id} open={s?.anomalies.open ?? 0} onClose={() => setClosing(false)} onDone={() => { setClosing(false); r.reload(); }} />}
      {adj && x && <AdjustModal id={x.id} onClose={() => setAdj(false)} onDone={() => { setAdj(false); adjustments.reload(); }} />}
    </>
  );
}

function DecideModal({ m, d, onClose, onDone }: { m: any; d: "confirmed" | "rejected"; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const [comment, setComment] = useState(""); const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api(`/matches/${m.id}/decision`, { body: { decision: d, comment: comment || null } }); onDone(); } catch (er) { setErr(er as ApiError); } };
  return (
    <Modal title={d === "confirmed" ? t("rec.confirm_title") : t("rec.reject_title")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm">{m.tx_a.external_id || "—"} ↔ {m.tx_b.external_id || "—"} · {t("common.score")} {m.score}</p>
        <Field label={t("common.comment")} hint={d === "confirmed" ? t("rec.comment_hint") : undefined}><textarea className="input" rows={3} value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant={d === "rejected" ? "danger" : "primary"} type="submit">{d === "confirmed" ? t("rec.confirm") : t("rec.reject")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}

function CloseModal({ id, open, onClose, onDone }: { id: string; open: number; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const [notes, setNotes] = useState(""); const [ack, setAck] = useState(false); const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api(`/reconciliations/${id}/close`, { body: { notes: notes || null, acknowledge_open_anomalies: ack } }); onDone(); } catch (er) { setErr(er as ApiError); } };
  return (
    <Modal title={t("rec.close_title")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <Notice tone="amber">{t("rec.close_warning")}</Notice>
        {open > 0 && <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={ack} onChange={(e) => setAck(e.target.checked)} />{t("rec.close_ack", { n: open })}</label>}
        <Field label={t("rec.close_notes")} hint={open > 0 ? t("rec.close_notes_hint") : undefined}><textarea className="input" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant="primary" type="submit">{t("rec.close_btn")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}

function AdjustModal({ id, onClose, onDone }: { id: string; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const { membership } = useAuth();
  const [f, setF] = useState({ amount: "", currency: membership?.default_currency ?? "XOF", reason: "" }); const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api(`/reconciliations/${id}/adjustments`, { body: f }); onDone(); } catch (er) { setErr(er as ApiError); } };
  return (
    <Modal title={t("rec.add_adjustment")} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-2 gap-3"><Field label={t("common.amount")}><input required inputMode="decimal" className="input" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field><Field label={t("common.currency")}><input required maxLength={3} className="input" value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })} /></Field></div>
        <Field label={t("common.reason")}><textarea required minLength={3} className="input" rows={3} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant="primary" type="submit">{t("common.save")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}
