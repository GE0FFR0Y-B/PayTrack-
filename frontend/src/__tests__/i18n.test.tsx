import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { LanguageSwitch } from "../components/LanguageSwitch";
import { I18nProvider, translate, useI18n } from "../lib/i18n";
import { dictionaries } from "../locales";
import { fmtAmount, fmtDate, fmtPct } from "../lib/format";

const walk = (d: string): string[] => readdirSync(d).flatMap((n) => { const p = join(d, n); return statSync(p).isDirectory() ? walk(p) : [p]; });

describe("dictionnaires FR/EN", () => {
  it("ont exactement les mêmes clés", () => {
    const fr = Object.keys(dictionaries.fr).sort(); const en = Object.keys(dictionaries.en).sort();
    expect(en).toEqual(fr);
  });
  it("n'ont aucune valeur vide et conservent les mêmes paramètres {x}", () => {
    for (const [k, v] of Object.entries(dictionaries.fr)) {
      const e = dictionaries.en[k];
      expect(v.trim(), k).not.toBe(""); expect(e.trim(), k).not.toBe("");
      const params = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
      expect(params(e), k).toEqual(params(v));
    }
  });
  it("couvrent toutes les clés statiques utilisées dans le code", () => {
    const src = walk("src").filter((f) => /\.tsx?$/.test(f) && !f.includes("locales") && !f.includes("__tests__")).map((f) => readFileSync(f, "utf8")).join("\n");
    const keys = [...src.matchAll(/\bt\(\s*"([a-zA-Z0-9_.]+)"/g)].map((m) => m[1]);
    expect(keys.length).toBeGreaterThan(100);
    expect(keys.filter((k) => !(k in dictionaries.fr))).toEqual([]);
  });
});

describe("traduction", () => {
  it("remplace les paramètres et se replie sur le français puis sur la clé", () => {
    expect(translate("fr", "common.total", { n: 3 })).toBe("3 résultat(s)");
    expect(translate("en", "common.total", { n: 3 })).toBe("3 result(s)");
    expect(translate("en", "cle.inexistante")).toBe("cle.inexistante");
  });
});

function Probe() { const { t, lang } = useI18n(); return <p data-testid="p">{lang}:{t("nav.dashboard")}</p>; }

describe("sélecteur de langue", () => {
  beforeEach(() => localStorage.clear());
  it("bascule FR ↔ EN immédiatement et mémorise le choix", async () => {
    const seen: string[] = [];
    render(<I18nProvider initial="fr" onChange={(l) => seen.push(l)}><LanguageSwitch /><Probe /></I18nProvider>);
    expect(screen.getByTestId("p")).toHaveTextContent("fr:Tableau de bord");
    await userEvent.click(screen.getByRole("button", { name: /EN/ }));
    expect(screen.getByTestId("p")).toHaveTextContent("en:Dashboard");
    expect(screen.getByRole("button", { name: /EN/ })).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem("pt_lang")).toBe("en"); expect(seen).toEqual(["en"]);
    await userEvent.click(screen.getByRole("button", { name: /FR/ }));
    expect(screen.getByTestId("p")).toHaveTextContent("fr:Tableau de bord");
  });
});

describe("formats localisés", () => {
  it("formatent nombres, pourcentages et dates selon la langue", () => {
    expect(fmtAmount("15000.5", "en")).toBe("15,000.5");
    expect(fmtAmount("15000.5", "fr").replace(/\s/g, " ")).toBe("15 000,5");
    expect(fmtPct(80, "fr").replace(/\s/g, " ")).toBe("80 %");
    expect(fmtAmount(null, "fr")).toBe("—");
    expect(fmtDate("2026-10-01", "en")).toBe("Oct 1, 2026");
    expect(fmtDate("2026-10-01", "fr")).toBe("1 oct. 2026");
  });
});
