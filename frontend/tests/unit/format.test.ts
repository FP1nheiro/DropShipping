import { describe, expect, it } from "vitest";
import {
  DASH,
  fmtDate,
  fmtDateTime,
  fmtInt,
  fmtMoney,
  fmtNumber,
  fmtPercent,
  fmtRelative,
  fmtScore,
  normalizeDecimalInput,
  toDisplayNumber,
} from "@/lib/format";

const nb = (s: string) => s.replace(/ | /g, " ");

describe("null-safety", () => {
  it.each([null, undefined, "", "   ", "abc", Number.NaN])("retorna travessão para %s", (v) => {
    expect(fmtNumber(v as never)).toBe(DASH);
    expect(fmtMoney(v as never, "USD")).toBe(DASH);
    expect(fmtPercent(v as never)).toBe(DASH);
  });
  it("datas ausentes ou inválidas", () => {
    expect(fmtDate(null)).toBe(DASH);
    expect(fmtDateTime(undefined)).toBe(DASH);
    expect(fmtDateTime("lixo")).toBe(DASH);
    expect(fmtRelative(null)).toBe(DASH);
  });
  it("toDisplayNumber aceita strings decimais da API", () => {
    expect(toDisplayNumber("27.99")).toBe(27.99);
    expect(toDisplayNumber(0)).toBe(0);
    expect(toDisplayNumber(null)).toBeNull();
  });
});

describe("separadores pt-BR", () => {
  it("milhar com ponto e decimal com vírgula", () => {
    expect(fmtNumber("1234567.891", 2)).toBe("1.234.567,89");
    expect(fmtInt("12100")).toBe("12.100");
    expect(fmtScore("79.31531726190476")).toBe("79,3");
  });
  it("negativos", () => {
    expect(fmtNumber("-1234.5", 2, 2)).toBe("-1.234,50");
    expect(nb(fmtMoney("-106.05", "BRL"))).toBe("-R$ 106,05");
    expect(fmtPercent("-0.69")).toBe("-69,0%");
  });
  it("percentual a partir de fração", () => {
    expect(fmtPercent("0.6394923186852447")).toBe("63,9%");
    expect(fmtPercent("1", 0)).toBe("100%");
    expect(fmtPercent("0")).toBe("0,0%");
  });
});

describe("moedas", () => {
  it("BRL usa símbolo; demais mostram o código ISO", () => {
    expect(nb(fmtMoney("32.45", "BRL"))).toBe("R$ 32,45");
    expect(nb(fmtMoney("27.99", "USD"))).toBe("USD 27,99");
    expect(nb(fmtMoney("1234.5", "eur"))).toBe("EUR 1.234,50");
    expect(nb(fmtMoney("19.6428571428", "GBP"))).toBe("GBP 19,64");
  });
  it("moeda ausente ou inválida não quebra", () => {
    expect(fmtMoney("10", null)).toBe("10,00");
    expect(fmtMoney("10", "XYZW")).toBe("10,00 XYZW");
  });
});

describe("datas em America/Recife", () => {
  it("data pura não sofre deslocamento de fuso", () => {
    expect(fmtDate("2026-11-28")).toBe("28/11/2026");
  });
  it("datetime UTC convertido para UTC-3", () => {
    expect(nb(fmtDateTime("2026-11-28T02:09:16.562048Z"))).toBe("27/11/2026, 23:09");
    expect(fmtDate("2026-11-28T02:09:16Z")).toBe("27/11/2026");
  });
  it("relativo", () => {
    const now = new Date("2026-11-28T05:00:00Z");
    expect(fmtRelative("2026-11-28T02:00:00Z", now)).toBe("há 3 horas");
    expect(fmtRelative("2026-11-26T05:00:00Z", now)).toBe("anteontem");
  });
});

describe("entrada decimal do operador", () => {
  it.each([
    ["1,5", "1.5"],
    ["1.5", "1.5"],
    ["1.234,56", "1234.56"],
    [" 0,049 ", "0.049"],
    ["-2", "-2"],
    ["", null],
    ["abc", null],
    ["1,2,3", null],
  ])("%s → %s", (i, o) => {
    expect(normalizeDecimalInput(i)).toBe(o);
  });
});
