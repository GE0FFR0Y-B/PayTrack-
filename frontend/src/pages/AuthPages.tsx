import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { LanguageSwitch } from "../components/LanguageSwitch";
import { Button, ErrorBox, Field, Notice, Spinner } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth, type Me } from "../lib/auth";
import { useI18n } from "../lib/i18n";
import { useLoad } from "../lib/hooks";

function Shell({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="grid min-h-screen place-items-center p-4">
      <div className="w-full max-w-md">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xl font-bold text-brand-800"><span aria-hidden className="grid h-8 w-8 place-items-center rounded bg-brand-700 text-white">✓</span>PayTrack</div>
          <LanguageSwitch />
        </div>
        <div className="card p-6">
          <h1 className="mb-1 text-lg font-semibold">{title}</h1>
          <p className="mb-4 text-sm text-slate-600">{t("auth.tagline")}</p>
          {children}
        </div>
      </div>
    </div>
  );
}

function useSubmit() {
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError(null);
    try { await fn(); } catch (e) { setError(e as ApiError); } finally { setBusy(false); }
  };
  return { error, busy, run };
}

async function syncLanguage(me: Me, lang: string) {
  if (me.language !== lang) { try { await api("/me", { method: "PATCH", body: { language: lang } }); } catch { /* non bloquant */ } }
}

export function Login() {
  const { t, lang } = useI18n();
  const { me, setMe } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const { error, busy, run } = useSubmit();
  if (me) return <Navigate to="/" replace />;
  const submit = (e: FormEvent) => { e.preventDefault(); run(async () => { const m = await api<Me>("/auth/login", { body: { email, password } }); await syncLanguage(m, lang); setMe(m); nav("/"); }); };
  return (
    <Shell title={t("auth.login_title")}>
      <form onSubmit={submit} className="space-y-4">
        <Field label={t("auth.email")} htmlFor="email"><input id="email" className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label={t("auth.password")} htmlFor="password"><input id="password" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {error && <ErrorBox error={error} />}
        <Button variant="primary" className="w-full" disabled={busy} type="submit">{busy ? t("common.loading") : t("auth.login")}</Button>
      </form>
      <div className="mt-4 flex justify-between text-sm"><Link className="text-brand-700 underline" to="/forgot-password">{t("auth.forgot")}</Link><Link className="text-brand-700 underline" to="/register">{t("auth.create_account")}</Link></div>
    </Shell>
  );
}

export function Register() {
  const { t, lang } = useI18n();
  const { me, setMe } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ name: "", email: "", password: "", organization_name: "", default_currency: "XOF", timezone: "Africa/Porto-Novo" });
  const { error, busy, run } = useSubmit();
  if (me) return <Navigate to="/" replace />;
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = (e: FormEvent) => { e.preventDefault(); run(async () => { const m = await api<Me>("/auth/register", { body: { ...f, language: lang } }); setMe(m); nav("/"); }); };
  return (
    <Shell title={t("auth.register_title")}>
      <form onSubmit={submit} className="space-y-3">
        <Field label={t("auth.name")} htmlFor="name"><input id="name" className="input" value={f.name} onChange={set("name")} /></Field>
        <Field label={t("auth.organization")} htmlFor="org"><input id="org" className="input" required minLength={2} value={f.organization_name} onChange={set("organization_name")} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("auth.currency")} htmlFor="cur"><input id="cur" className="input" maxLength={3} value={f.default_currency} onChange={(e) => setF({ ...f, default_currency: e.target.value.toUpperCase() })} /></Field>
          <Field label={t("auth.timezone")} htmlFor="tz"><input id="tz" className="input" value={f.timezone} onChange={set("timezone")} /></Field>
        </div>
        <Field label={t("auth.email")} htmlFor="email"><input id="email" className="input" type="email" autoComplete="username" required value={f.email} onChange={set("email")} /></Field>
        <Field label={t("auth.password")} htmlFor="password" hint={t("auth.password_hint")}><input id="password" className="input" type="password" autoComplete="new-password" required minLength={10} value={f.password} onChange={set("password")} /></Field>
        {error && <ErrorBox error={error} />}
        <Button variant="primary" className="w-full" disabled={busy} type="submit">{t("auth.register")}</Button>
      </form>
      <p className="mt-4 text-sm"><Link className="text-brand-700 underline" to="/login">{t("auth.have_account")}</Link></p>
    </Shell>
  );
}

export function Forgot() {
  const { t } = useI18n();
  const [email, setEmail] = useState(""); const [done, setDone] = useState<{ dev_link?: string } | null>(null);
  const { error, busy, run } = useSubmit();
  return (
    <Shell title={t("auth.forgot_title")}>
      {done ? (
        <div className="space-y-3">
          <Notice tone="green">{t("auth.forgot_sent")}</Notice>
          {done.dev_link && <Notice tone="amber"><strong>{t("auth.dev_link")}</strong><br /><a className="break-all underline" href={done.dev_link}>{done.dev_link}</a></Notice>}
        </div>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); run(async () => setDone(await api("/auth/forgot-password", { body: { email } }))); }} className="space-y-4">
          <Field label={t("auth.email")} htmlFor="email"><input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          {error && <ErrorBox error={error} />}
          <Button variant="primary" className="w-full" disabled={busy} type="submit">{t("auth.send_link")}</Button>
        </form>
      )}
      <p className="mt-4 text-sm"><Link className="text-brand-700 underline" to="/login">{t("auth.back_login")}</Link></p>
    </Shell>
  );
}

export function ResetPassword() {
  const { t } = useI18n();
  const [sp] = useSearchParams(); const nav = useNavigate();
  const [password, setPassword] = useState(""); const [ok, setOk] = useState(false);
  const { error, busy, run } = useSubmit();
  return (
    <Shell title={t("auth.reset_title")}>
      {ok ? <div className="space-y-3"><Notice tone="green">{t("auth.reset_done")}</Notice><Button variant="primary" onClick={() => nav("/login")}>{t("auth.login")}</Button></div> : (
        <form onSubmit={(e) => { e.preventDefault(); run(async () => { await api("/auth/reset-password", { body: { token: sp.get("token") ?? "", password } }); setOk(true); }); }} className="space-y-4">
          <Field label={t("auth.new_password")} htmlFor="pw" hint={t("auth.password_hint")}><input id="pw" className="input" type="password" autoComplete="new-password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
          {error && <ErrorBox error={error} />}
          <Button variant="primary" className="w-full" disabled={busy} type="submit">{t("auth.reset")}</Button>
        </form>
      )}
    </Shell>
  );
}

export function AcceptInvitation() {
  const { t } = useI18n();
  const [sp] = useSearchParams(); const nav = useNavigate(); const { setMe } = useAuth();
  const token = sp.get("token") ?? "";
  const info = useLoad(() => api<{ email: string; role: string; organization_name: string; account_exists: boolean }>(`/auth/invitation/${encodeURIComponent(token)}`), [token]);
  const [name, setName] = useState(""); const [password, setPassword] = useState("");
  const { error, busy, run } = useSubmit();
  return (
    <Shell title={t("auth.invite_title")}>
      {info.loading ? <Spinner /> : info.error ? <ErrorBox error={info.error} /> : info.data && (
        <form onSubmit={(e) => { e.preventDefault(); run(async () => { const m = await api<Me>("/auth/accept-invitation", { body: { token, password, name } }); setMe(m); nav("/"); }); }} className="space-y-4">
          <Notice>{t("auth.invite_text", { org: info.data.organization_name, role: t(`role.${info.data.role}`), email: info.data.email })}</Notice>
          {!info.data.account_exists && <Field label={t("auth.name")} htmlFor="n"><input id="n" className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>}
          <Field label={info.data.account_exists ? t("auth.password") : t("auth.new_password")} htmlFor="pw" hint={info.data.account_exists ? undefined : t("auth.password_hint")}>
            <input id="pw" className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          {error && <ErrorBox error={error} />}
          <Button variant="primary" className="w-full" disabled={busy} type="submit">{t("auth.accept")}</Button>
        </form>
      )}
    </Shell>
  );
}
