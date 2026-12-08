import { useState, type FormEvent } from "react";
import { Badge, Button, Card, Empty, ErrorBox, Field, Modal, Notice, PageHeader, Pagination, Spinner, Table, statusTone } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtAmount, fmtDateTime } from "../lib/format";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

export default function Duplicates() {
  const { t, lang } = useI18n();
  const { can, membership } = useAuth();
  const [tab, setTab] = useState<"candidates" | "exact">("candidates");
  const [decision, setDecision] = useState("to_review"); const [level, setLevel] = useState(""); const [page, setPage] = useState(1);
  const [dlg, setDlg] = useState<{ c: any; d: string } | null>(null);
  const list = useLoad(() => (tab === "candidates" ? api<any>("/duplicates", { params: { decision, level, page, page_size: 15 } }) : api<any>("/duplicates/exact", { params: { page, page_size: 20 } })), [tab, decision, level, page]);
  return (
    <>
      <PageHeader title={t("dup.title")} subtitle={t("dup.subtitle")} />
      <Notice>{t("dup.principle")}</Notice>
      <div role="tablist" className="mb-4 mt-4 flex gap-1 border-b border-slate-200">
        {(["candidates", "exact"] as const).map((k) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => { setTab(k); setPage(1); }} className={`-mb-px border-b-2 px-4 py-2 text-sm ${tab === k ? "border-brand-700 font-semibold text-brand-800" : "border-transparent text-slate-600"}`}>{t(`dup.tab.${k}`)}</button>)}
      </div>
      {tab === "candidates" && (
        <div className="mb-3 flex gap-3">
          <select aria-label={t("common.decision")} className="input w-auto" value={decision} onChange={(e) => { setDecision(e.target.value); setPage(1); }}><option value="">{t("common.all")}</option>{["to_review", "confirmed_duplicate", "distinct"].map((v) => <option key={v} value={v}>{t(`decision.${v}`)}</option>)}</select>
          <select aria-label={t("common.level")} className="input w-auto" value={level} onChange={(e) => { setLevel(e.target.value); setPage(1); }}><option value="">{t("common.all")} ({t("common.level")})</option><option value="strong">{t("level.strong")}</option><option value="probable">{t("level.probable")}</option></select>
        </div>
      )}
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : !list.data?.items.length ? <Empty>{t("dup.none")}</Empty> : tab === "candidates" ? (
        <div className="space-y-4">
          {list.data.items.map((c: any) => (
            <Card key={c.id} title={<span className="flex items-center gap-2">{t(`level.${c.level}`)} · {t("common.score")} {c.score} <Badge tone={statusTone(c.decision === "to_review" ? "open" : "resolved")}>{t(`decision.${c.decision}`)}</Badge></span>}
              actions={can("duplicates.decide") ? <><Button size="sm" onClick={() => setDlg({ c, d: "confirmed_duplicate" })}>{t("dup.confirm")}</Button><Button size="sm" onClick={() => setDlg({ c, d: "distinct" })}>{t("dup.distinct")}</Button>{c.decision !== "to_review" && <Button size="sm" onClick={() => setDlg({ c, d: "to_review" })}>{t("dup.reset")}</Button>}</> : undefined}>
              <div className="grid gap-4 md:grid-cols-2">
                {[["A", c.tx_a], ["B", c.tx_b]].map(([k, x]: any) => (
                  <div key={k} className={`rounded border p-3 text-sm ${x.is_excluded ? "border-red-300 bg-red-50" : "border-slate-200"}`}>
                    <div className="mb-1 flex items-center gap-2 font-semibold">{x.external_id || x.id.slice(0, 8)} {x.is_excluded && <Badge tone="red">{t("tx.excluded")}</Badge>}</div>
                    <div>{fmtAmount(x.amount, lang)} {x.currency} · {t(`enum.type.${x.type}`)} · {t(`enum.status.${x.status}`)}</div>
                    <div className="text-slate-600">{fmtDateTime(x.occurred_at, lang, membership?.timezone)} · {x.counterparty ?? "—"}</div>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-sm"><strong>{t("dup.common")} :</strong> {c.signals.common?.map((n: string) => t(`sig.${n}`)).join(", ") || "—"}</p>
              <p className="text-sm"><strong>{t("dup.differing")} :</strong> {c.signals.differing?.map((n: string) => t(`sig.${n}`)).join(", ") || "—"} <span className="text-slate-500">({t("dup.delta", { s: c.signals.delta_seconds })})</span></p>
              {c.comment && <p className="mt-1 text-sm italic">{c.comment} {c.decided_by && <span className="text-slate-500">— {c.decided_by}</span>}</p>}
            </Card>
          ))}
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </div>
      ) : (
        <>
          <Table head={[t("imports.file"), t("common.row"), t("common.details"), t("dup.original")]}>
            {list.data.items.map((r: any) => <tr key={r.id}><td className="td">{r.filename}</td><td className="td">{r.row_number}</td><td className="td">{r.message}</td><td className="td">{r.original ? `${r.original.external_id} — ${fmtAmount(r.original.amount, lang)} ${r.original.currency}` : "—"}</td></tr>)}
          </Table>
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
      {dlg && <DupDialog c={dlg.c} d={dlg.d} onClose={() => setDlg(null)} onDone={() => { setDlg(null); list.reload(); }} />}
    </>
  );
}

function DupDialog({ c, d, onClose, onDone }: { c: any; d: string; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const [comment, setComment] = useState(""); const [keep, setKeep] = useState<"a" | "b">("a"); const [err, setErr] = useState<ApiError | null>(null);
  const submit = async (e: FormEvent) => { e.preventDefault(); setErr(null); try { await api(`/duplicates/${c.id}/decision`, { body: { decision: d, comment: comment || null, keep } }); onDone(); } catch (er) { setErr(er as ApiError); } };
  return (
    <Modal title={t(`decision.${d}`)} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {d === "confirmed_duplicate" && (
          <fieldset><legend className="label">{t("dup.keep")}</legend>
            {(["a", "b"] as const).map((k) => <label key={k} className="mr-4 text-sm"><input type="radio" name="keep" checked={keep === k} onChange={() => setKeep(k)} /> {t("dup.keep_tx", { r: (k === "a" ? c.tx_a : c.tx_b).external_id || k.toUpperCase() })}</label>)}
            <p className="mt-1 text-xs text-slate-500">{t("dup.exclude_hint")}</p></fieldset>
        )}
        <Field label={t("common.comment")}><textarea className="input" rows={3} value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
        {err && <ErrorBox error={err} />}
        <div className="flex gap-2"><Button variant="primary" type="submit">{t("common.validate")}</Button><Button type="button" onClick={onClose}>{t("common.cancel")}</Button></div>
      </form>
    </Modal>
  );
}
