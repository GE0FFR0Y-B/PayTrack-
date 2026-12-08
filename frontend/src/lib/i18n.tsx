import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { dictionaries, type Lang } from "../locales";
import { setApiLang } from "./api";

export function detectLang(): Lang {
  const saved = typeof localStorage !== "undefined" ? localStorage.getItem("pt_lang") : null;
  if (saved === "fr" || saved === "en") return saved;
  const nav = typeof navigator !== "undefined" ? navigator.language?.slice(0, 2) : "fr";
  return nav === "en" ? "en" : "fr";
}

/** Traduction avec paramètres {nom}. Repli : langue par défaut (fr) puis la clé elle-même. */
export function translate(lang: Lang, key: string, params?: Record<string, string | number>): string {
  let s = dictionaries[lang][key] ?? dictionaries.fr[key] ?? key;
  if (params) for (const [k, v] of Object.entries(params)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (key: string, params?: Record<string, string | number>) => string };
const I18nContext = createContext<Ctx | null>(null);

export function I18nProvider({ children, initial, onChange }: { children: ReactNode; initial?: Lang; onChange?: (l: Lang) => void }) {
  const [lang, setLangState] = useState<Lang>(initial ?? detectLang());
  useEffect(() => { setApiLang(lang); document.documentElement.lang = lang; }, [lang]);
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    setApiLang(l);
    localStorage.setItem("pt_lang", l);
    onChange?.(l);
  }, [onChange]);
  const t = useCallback((key: string, params?: Record<string, string | number>) => translate(lang, key, params), [lang]);
  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): Ctx {
  const c = useContext(I18nContext);
  if (!c) throw new Error("I18nProvider manquant");
  return c;
}
