import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, getApiOrg, setApiOrg } from "./api";

export type Membership = { organization_id: string; organization_name: string; role: string; permissions: string[]; default_currency: string; timezone: string };
export type Me = { id: string; email: string; name: string; language: "fr" | "en"; is_platform_admin: boolean; memberships: Membership[] };

type AuthCtx = {
  me: Me | null; loading: boolean; membership: Membership | null;
  can: (perm: string) => boolean; refresh: () => Promise<void>; logout: () => Promise<void>; switchOrg: (id: string) => void; setMe: (m: Me | null) => void;
};
const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [orgId, setOrgId] = useState<string | null>(getApiOrg());

  const pick = (m: Me | null) => {
    if (m && m.memberships.length) {
      const saved = getApiOrg();
      const ok = m.memberships.find((x) => x.organization_id === saved) ?? m.memberships[0];
      setApiOrg(ok.organization_id);
      setOrgId(ok.organization_id);
    }
  };
  const refresh = useCallback(async () => {
    try { const m = await api<Me>("/me"); pick(m); setMe(m); } catch { setMe(null); } finally { setLoading(false); }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => {
    const h = () => setMe(null);
    window.addEventListener("pt-unauthorized", h);
    return () => window.removeEventListener("pt-unauthorized", h);
  }, []);

  const membership = me?.memberships.find((m) => m.organization_id === orgId) ?? me?.memberships[0] ?? null;
  const value: AuthCtx = {
    me, loading, membership,
    can: (p) => !!membership?.permissions.includes(p),
    refresh,
    logout: async () => { try { await api("/auth/logout", { method: "POST" }); } finally { setMe(null); } },
    switchOrg: (id) => { setApiOrg(id); setOrgId(id); window.location.assign("/"); },
    setMe: (m) => { pick(m); setMe(m); },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("AuthProvider manquant");
  return c;
}
