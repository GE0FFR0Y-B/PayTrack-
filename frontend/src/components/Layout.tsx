import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useI18n } from "../lib/i18n";
import { LanguageSwitch } from "./LanguageSwitch";

const NAV: { to: string; key: string; perm: string }[] = [
  { to: "/", key: "nav.dashboard", perm: "report.view" },
  { to: "/transactions", key: "nav.transactions", perm: "tx.view" },
  { to: "/imports", key: "nav.imports", perm: "import.view" },
  { to: "/reconciliations", key: "nav.reconciliations", perm: "recon.view" },
  { to: "/anomalies", key: "nav.anomalies", perm: "recon.view" },
  { to: "/duplicates", key: "nav.duplicates", perm: "tx.view" },
  { to: "/reports", key: "nav.reports", perm: "export.create" },
  { to: "/sources", key: "nav.sources", perm: "sources.view" },
  { to: "/users", key: "nav.users", perm: "users.manage" },
  { to: "/settings", key: "nav.settings", perm: "org.manage" },
  { to: "/audit", key: "nav.audit", perm: "audit.view" },
];

export function Layout() {
  const { me, membership, can, logout, switchOrg } = useAuth();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const items = NAV.filter((n) => can(n.perm));
  return (
    <div className="min-h-screen md:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:p-2">{t("common.skip")}</a>
      <aside className="border-b border-slate-200 bg-white md:min-h-screen md:w-60 md:shrink-0 md:border-b-0 md:border-r">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2 text-lg font-bold text-brand-800">
            <span aria-hidden className="grid h-7 w-7 place-items-center rounded bg-brand-700 text-sm text-white">✓</span> PayTrack
          </div>
          <button className="btn btn-secondary btn-sm md:hidden" aria-expanded={open} aria-controls="mainnav" onClick={() => setOpen(!open)}>{t("nav.menu")}</button>
        </div>
        <nav id="mainnav" aria-label={t("nav.main")} className={`${open ? "block" : "hidden"} px-2 pb-3 md:block`}>
          {items.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} onClick={() => setOpen(false)}
              className={({ isActive }) => `mb-0.5 block rounded-md px-3 py-2 text-sm ${isActive ? "bg-brand-50 font-semibold text-brand-800" : "text-slate-700 hover:bg-slate-100"}`}>
              {t(n.key)}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
          <div className="flex items-center gap-2 text-sm">
            {me && me.memberships.length > 1 ? (
              <select aria-label={t("nav.organization")} className="input w-auto" value={membership?.organization_id} onChange={(e) => switchOrg(e.target.value)}>
                {me.memberships.map((m) => <option key={m.organization_id} value={m.organization_id}>{m.organization_name}</option>)}
              </select>
            ) : <strong>{membership?.organization_name}</strong>}
            {membership && <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">{t(`role.${membership.role}`)}</span>}
            {membership && <span className="hidden text-xs text-slate-600 md:inline" title={t("nav.timezone_hint")}>{t("nav.timezone")} : {membership.timezone} · {membership.default_currency}</span>}
          </div>
          <div className="flex items-center gap-3">
            <LanguageSwitch />
            <NavLink to="/profile" className="hidden text-sm text-slate-700 underline sm:inline">{me?.name || me?.email}</NavLink>
            <button className="btn btn-secondary btn-sm" onClick={() => logout()}>{t("nav.logout")}</button>
          </div>
        </header>
        <main id="main" className="mx-auto max-w-7xl p-4 md:p-6"><Outlet /></main>
      </div>
    </div>
  );
}
