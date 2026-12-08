import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, qs, setApiLang, setApiOrg } from "../lib/api";

describe("client API", () => {
  const fetchMock = vi.fn();
  beforeEach(() => { vi.stubGlobal("fetch", fetchMock); fetchMock.mockReset(); document.cookie = "pt_csrf=tok123"; setApiOrg("org-1"); setApiLang("en"); });
  afterEach(() => { vi.unstubAllGlobals(); document.cookie = "pt_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT"; });

  it("envoie la langue, l'organisation et le CSRF sur les écritures uniquement", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    await api("/x", { body: { a: 1 } });
    let [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/x"); expect(init.headers["X-CSRF-Token"]).toBe("tok123"); expect(init.headers["X-Organization-Id"]).toBe("org-1"); expect(init.headers["Accept-Language"]).toBe("en");
    await api("/y");
    [, init] = fetchMock.mock.calls[1];
    expect(init.method).toBe("GET"); expect(init.headers["X-CSRF-Token"]).toBeUndefined();
  });
  it("transforme les erreurs serveur en ApiError avec code et corrélation", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: { code: "PERIOD_CLOSED", message: "Période clôturée", correlation_id: "abc" } }), { status: 409 }));
    await expect(api("/z", { method: "POST", body: {} })).rejects.toMatchObject({ status: 409, code: "PERIOD_CLOSED", correlationId: "abc" });
    await expect(api("/z", { method: "POST", body: {} })).rejects.toBeInstanceOf(ApiError);
  });
  it("signale une session expirée (401) à l'application", async () => {
    const spy = vi.fn(); window.addEventListener("pt-unauthorized", spy);
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ error: { code: "AUTH_REQUIRED", message: "x" } }), { status: 401 }));
    await expect(api("/me")).rejects.toBeInstanceOf(ApiError);
    expect(spy).toHaveBeenCalled();
  });
  it("construit une chaîne de requête sans valeurs vides", () => {
    expect(qs({ a: "1", b: "", c: undefined, d: 0 })).toBe("?a=1&d=0");
  });
});
