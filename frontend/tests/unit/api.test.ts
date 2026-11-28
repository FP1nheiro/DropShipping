import { describe, expect, it } from "vitest";
import { ApiError, buildQuery, errorDetailLines, parseApiError } from "@/lib/api";

describe("parseApiError", () => {
  it("lê o envelope estruturado do backend", () => {
    const body = JSON.stringify({
      error: { code: "conflict", message: "já existe execução ativa (#3)", details: { run_id: 3 }, request_id: "abc123" },
    });
    const e = parseApiError(409, body, "hdr");
    expect(e).toBeInstanceOf(ApiError);
    expect(e.status).toBe(409);
    expect(e.code).toBe("conflict");
    expect(e.message).toBe("já existe execução ativa (#3)");
    expect(e.details).toEqual({ run_id: 3 });
    expect(e.requestId).toBe("abc123");
  });
  it("usa X-Request-ID do header se o corpo não tiver", () => {
    const e = parseApiError(422, JSON.stringify({ error: { code: "validation_failed", message: "inválido", details: null, request_id: null } }), "rid-h");
    expect(e.requestId).toBe("rid-h");
  });
  it("corpo não-JSON vira erro HTTP genérico", () => {
    const e = parseApiError(502, "<html>Bad gateway</html>");
    expect(e.code).toBe("http_502");
    expect(e.message).toContain("502");
    expect(e.requestId).toBeNull();
  });
  it("corpo vazio", () => {
    const e = parseApiError(500, "");
    expect(e.message).toBe("Erro HTTP 500");
  });
  it("formato FastAPI {detail}", () => {
    const e = parseApiError(404, JSON.stringify({ detail: "Not Found" }));
    expect(e.message).toBe("Not Found");
  });
});

describe("errorDetailLines", () => {
  it("validação pydantic (loc/msg)", () => {
    expect(errorDetailLines([{ loc: ["body", "price_final"], msg: "Field required" }])).toEqual(["price_final: Field required"]);
  });
  it("erros por linha de importação", () => {
    expect(errorDetailLines([{ row: 2, field: "rate", message: "valor inválido" }])).toEqual(["linha 2 · rate: valor inválido"]);
  });
  it("lista de strings e nulo", () => {
    expect(errorDetailLines(["campo_x"])).toEqual(["campo_x"]);
    expect(errorDetailLines(null)).toEqual([]);
  });
});

describe("buildQuery", () => {
  it("ignora vazios e junta arrays por vírgula", () => {
    expect(buildQuery({ market: "US", status: ["review_ready", "blocked"], q: "", x: null, y: undefined, page: 2 })).toBe(
      "?market=US&status=review_ready%2Cblocked&page=2",
    );
  });
  it("sem parâmetros", () => {
    expect(buildQuery({ a: "", b: [] })).toBe("");
  });
});
