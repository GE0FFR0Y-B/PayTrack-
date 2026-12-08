import { LANGS } from "../locales";
import { useI18n } from "../lib/i18n";

/** Sélecteur FR/EN : bascule immédiate de toute l'interface (textes, dates, nombres, messages serveur). */
export function LanguageSwitch() {
  const { lang, setLang, t } = useI18n();
  return (
    <div role="group" aria-label={t("lang.label")} className="inline-flex overflow-hidden rounded-md border border-slate-300 text-xs font-semibold">
      {LANGS.map((l) => (
        <button key={l} type="button" aria-pressed={lang === l} onClick={() => setLang(l)} title={t(`lang.${l}`)}
          className={`px-2.5 py-1.5 ${lang === l ? "bg-brand-700 text-white" : "bg-white text-slate-700 hover:bg-slate-100"}`}>
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
