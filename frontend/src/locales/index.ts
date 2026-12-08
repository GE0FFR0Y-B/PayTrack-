import { en } from "./en";
import { fr } from "./fr";

export type Lang = "fr" | "en";
export const LANGS: Lang[] = ["fr", "en"];
export const dictionaries: Record<Lang, Record<string, string>> = { fr, en };
