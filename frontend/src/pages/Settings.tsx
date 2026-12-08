import { useEffect, useState, type FormEvent } from "react";
import { Button, Card, ErrorBox, Field, Notice, PageHeader, Spinner } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useLoad } from "../lib/hooks";
import { useI18n } from "../lib/i18n";

const WEIGHTS = ["ref_exact", "amount_currency", "time_window", "type_status", "composite_amount_currency", "composite_time", "composite_type", "composite_status", "composite_counterparty"];

export default function Settings() {
  const { t } = useI18n();
  const org = useLoad(() => api<any>("/organization"), []);
  const [f, setF] = useState<any>(null); const [err, setErr] = useState<ApiError | null>(null); const [saved, setSaved] = useState(false);
  useEffect(() => { if (org.data) setF(JSON.parse(JSON.stringify(org.data))); }, [org.data]);
  if (org.loading && !f) return <Spinner />;
  if (org.error) return <ErrorBox error={org.error} />;
  if (!f) return null;
  const setS = (path: string[], v: any) => { const n = JSON.parse(JSON.stringify(f)); let o = n.settings; path.slice(0, -1).forEach((p) => (o = o[p])); o[path[path.length - 1]] = v; setF(n); };
  const m = f.settings.matching;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null); setSaved(false);
    try { await api("/organization", { method: "PUT", body: { name: f.name, default_currency: f.default_currency, timezone: f.timezone, settings: f.settings } }); setSaved(true); org.reload(); } catch (er) { setErr(er as ApiError); }
  };
  const num = (path: string[], v: string) => setS(path, v === "" ? 0 : Number(v));
  return (
    <>
      <PageHeader title={t("set.title")} subtitle={t("set.subtitle")} />
      <form onSubmit={submit} className="space-y-5">
        <Card title={t("set.org")}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t("auth.organization")}><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label={t("auth.currency")}><input className="input" maxLength={3} value={f.default_currency} onChange={(e) => setF({ ...f, default_currency: e.target.value.toUpperCase() })} /></Field>
            <Field label={t("auth.timezone")}><input className="input" value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} /></Field>
          </div>
        </Card>
        <Card title={t("set.matching")}>
          <Notice>{t("set.matching_hint")}</Notice>
          <div className="mt-4 grid gap-3 sm:grid-cols-4">
            <Field label={t("set.window")} hint={t("set.window_hint")}><input type="number" min={1} className="input" value={m.window_minutes} onChange={(e) => num(["matching", "window_minutes"], e.target.value)} /></Field>
            <Field label={t("set.strong")}><input type="number" min={1} max={100} className="input" value={m.thresholds.strong} onChange={(e) => num(["matching", "thresholds", "strong"], e.target.value)} /></Field>
            <Field label={t("set.review")}><input type="number" min={1} max={100} className="input" value={m.thresholds.review} onChange={(e) => num(["matching", "thresholds", "review"], e.target.value)} /></Field>
            <Field label={t("set.tolerance")} hint={t("set.tolerance_hint")}><input className="input" inputMode="decimal" value={m.amount_tolerance} onChange={(e) => setS(["matching", "amount_tolerance"], e.target.value)} /></Field>
            <Field label={t("set.fee_rate")} hint={t("set.fee_rate_hint")}><input className="input" inputMode="decimal" value={m.fee_rate_percent ?? ""} onChange={(e) => setS(["matching", "fee_rate_percent"], e.target.value === "" ? null : e.target.value)} /></Field>
            <Field label={t("set.high_threshold")}><input className="input" inputMode="decimal" value={f.settings.severity.high_amount_threshold} onChange={(e) => setS(["severity", "high_amount_threshold"], e.target.value)} /></Field>
            <label className="flex items-center gap-2 self-end pb-2 text-sm sm:col-span-2"><input type="checkbox" checked={m.auto_confirm_strong} onChange={(e) => setS(["matching", "auto_confirm_strong"], e.target.checked)} />{t("set.auto_confirm")}</label>
          </div>
          <details className="mt-4"><summary className="cursor-pointer text-sm font-medium">{t("set.weights")}</summary>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">{WEIGHTS.map((w) => <Field key={w} label={t(`set.w.${w}`)}><input type="number" min={0} max={100} className="input" value={m.weights[w]} onChange={(e) => num(["matching", "weights", w], e.target.value)} /></Field>)}</div></details>
        </Card>
        <Card title={t("set.dups")}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t("set.dup_strong")}><input type="number" min={1} className="input" value={f.settings.duplicates.strong_window_seconds} onChange={(e) => num(["duplicates", "strong_window_seconds"], e.target.value)} /></Field>
            <Field label={t("set.dup_probable")}><input type="number" min={1} className="input" value={f.settings.duplicates.probable_window_seconds} onChange={(e) => num(["duplicates", "probable_window_seconds"], e.target.value)} /></Field>
            <Field label={t("set.dup_min")}><input type="number" min={1} max={100} className="input" value={f.settings.duplicates.probable_min_score} onChange={(e) => num(["duplicates", "probable_min_score"], e.target.value)} /></Field>
          </div>
        </Card>
        <Card title={t("set.other")}>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.settings.import.allow_partial} onChange={(e) => setS(["import", "allow_partial"], e.target.checked)} />{t("set.partial")}</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.settings.notifications.high_anomalies_email} onChange={(e) => setS(["notifications", "high_anomalies_email"], e.target.checked)} />{t("set.notify")}</label>
            <Field label={t("set.retention")}><input type="number" min={1} className="input" value={f.settings.retention.raw_files_days} onChange={(e) => num(["retention", "raw_files_days"], e.target.value)} /></Field>
          </div>
        </Card>
        {err && <ErrorBox error={err} />}
        {saved && <Notice tone="green">{t("common.saved")}</Notice>}
        <Button variant="primary" type="submit">{t("common.save")}</Button>
      </form>
    </>
  );
}

export function Profile() {
  const { t, lang, setLang } = useI18n();
  const { me, refresh } = useAuth();
  const [name, setName] = useState(me?.name ?? "");
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState<string | null>(null); const [err, setErr] = useState<ApiError | null>(null);
  const run = async (fn: () => Promise<void>) => { setErr(null); setMsg(null); try { await fn(); setMsg(t("common.saved")); } catch (e) { setErr(e as ApiError); } };
  return (
    <>
      <PageHeader title={t("profile.title")} subtitle={me?.email} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title={t("profile.identity")}>
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => { await api("/me", { method: "PATCH", body: { name, language: lang } }); await refresh(); }); }}>
            <Field label={t("auth.name")}><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label={t("lang.label")}><select className="input" value={lang} onChange={(e) => setLang(e.target.value as "fr" | "en")}><option value="fr">{t("lang.fr")}</option><option value="en">{t("lang.en")}</option></select></Field>
            <Button variant="primary" type="submit">{t("common.save")}</Button>
          </form>
        </Card>
        <Card title={t("profile.password")}>
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); run(async () => { await api("/me/password", { body: pw }); setPw({ current_password: "", new_password: "" }); }); }}>
            <Field label={t("profile.current")}><input type="password" autoComplete="current-password" className="input" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label={t("auth.new_password")} hint={t("auth.password_hint")}><input type="password" autoComplete="new-password" minLength={10} className="input" required value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <Button variant="primary" type="submit">{t("profile.change")}</Button>
          </form>
        </Card>
      </div>
      <div className="mt-4 space-y-2">{err && <ErrorBox error={err} />}{msg && <Notice tone="green">{msg}</Notice>}</div>
    </>
  );
}
