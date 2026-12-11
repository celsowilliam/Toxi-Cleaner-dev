import { describe, expect, it } from "vitest";
import type { LinhaHw, Maquina } from "../ferramentas/scanner";
import { coincidencias, diasComPartida, filtrarPorConta, linhasDeHwid, linhasDeMaquinas, partidasDe } from "../smurf/cacaLogica";

const contas = (a: [string, string][], b: [string, string][] = [], c: [string, string][] = []) => [
  { letra: "A", partidas_horarios: a.map(([data, lobby]) => ({ data, lobby })) },
  { letra: "B", partidas_horarios: b.map(([data, lobby]) => ({ data, lobby })) },
  { letra: "C", partidas_horarios: c.map(([data, lobby]) => ({ data, lobby })) }];
const AGORA = new Date("2026-06-10T12:00:00");

describe("coincidência de partidas (42 min certo, até 55 provável)", () => {
  it("início com 15 min de diferença é certa, com os minutos em comum", () => {
    const r = coincidencias(partidasDe(contas([["2026-06-02T17:05:00", "1111111"]], [["2026-06-02T17:20:00", "2222222"]])));
    expect(r).toHaveLength(1);
    expect(r[0].tipo).toBe("certa");
    expect(r[0].minutos).toBe(27);                               // 17:20 até 17:47
  });
  it("início com 45 min de diferença só é provável (passou dos 42, cabe nos 55)", () => {
    const r = coincidencias(partidasDe(contas([["2026-06-02T17:00:00", "1111111"]], [["2026-06-02T17:45:00", "2222222"]])));
    expect(r.map((x) => x.tipo)).toEqual(["provavel"]);
  });
  it("início com 60 min de diferença não é coincidência", () => {
    expect(coincidencias(partidasDe(contas([["2026-06-02T17:00:00", "1111111"]], [["2026-06-02T18:00:00", "2222222"]])))).toEqual([]);
  });
  it("partidas da mesma conta nunca coincidem entre si", () => {
    expect(coincidencias(partidasDe(contas([["2026-06-02T17:00:00", "1111111"], ["2026-06-02T17:10:00", "3333333"]])))).toEqual([]);
  });
  it("vira o dia: 23:50 e 00:10 do dia seguinte coincidem", () => {
    const r = coincidencias(partidasDe(contas([["2026-06-02T23:50:00", "1111111"]], [["2026-06-03T00:10:00", "2222222"]])));
    expect(r).toHaveLength(1);
    expect(r[0].tipo).toBe("certa");
  });
  it("data inválida é ignorada e os dias saem em ordem", () => {
    const p = partidasDe(contas([["lixo", "1111111"], ["2026-06-04T10:00:00", "1111112"]], [["2026-06-02T10:00:00", "2222222"]]));
    expect(diasComPartida(p)).toEqual(["2026-06-02", "2026-06-04"]);
  });
});

describe("período do hardware e do HWID", () => {
  const m = (data: string, nome = "PC"): Maquina => ({ cpu: "i5", gpu: "RTX", ram: "16", windows: "11", nome, data });
  const maquinas = { A: [m("2026-06-01T10:00:00"), m("2026-05-01T10:00:00", "PC2"), m("2026-04-01T10:00:00", "PC3"), m("2026-01-01T10:00:00", "PC4")],
                     B: [m("2025-01-01T10:00:00", "PC5")] };
  it("últimos 3 de cada conta", () => {
    const f = filtrarPorConta(maquinas, (x) => x.data, "ult3", AGORA);
    expect(f.A.map((x) => x.nome)).toEqual(["PC", "PC2", "PC3"]);
  });
  it("últimos 3 meses, mas a conta sempre mantém o registro mais recente", () => {
    const f = filtrarPorConta(maquinas, (x) => x.data, "3meses", AGORA);
    expect(f.A.map((x) => x.nome)).toEqual(["PC", "PC2", "PC3"].slice(0, 3));     // 01/04 ainda está dentro de 3 meses
    expect(f.B.map((x) => x.nome)).toEqual(["PC5"]);                               // velha, mas é a única da conta
  });
  it("tudo", () => {
    expect(filtrarPorConta(maquinas, (x) => x.data, "tudo", AGORA).A).toHaveLength(4);
  });
  it("agrupa a mesma máquina de contas diferentes numa linha, do login mais recente ao mais antigo", () => {
    const l = linhasDeMaquinas({ A: [m("2026-06-01T10:00:00")], B: [m("2026-06-05T10:00:00")], C: [m("2026-01-01T10:00:00", "OUTRO")] }, "tudo", AGORA);
    expect(l).toHaveLength(2);
    expect(l[0].porConta).toEqual({ A: "2026-06-01T10:00:00", B: "2026-06-05T10:00:00" });
    expect(l[1].nome).toBe("OUTRO");
  });
  const hw = (tipo: string, valor: string, cel: Record<string, [string, string]>, generica = false): LinhaHw => ({
    tipo, rotulo: tipo, valor, curto: valor, bate: false, generica,
    celulas: Object.fromEntries(Object.entries(cel).map(([k, [p, u]]) => [k, { primeiro: p, ultimo: u, detalhe: "" }])) });
  it("HWID: Windows primeiro; filtro de 3 meses esconde só o antigo, mantendo o mais recente de cada conta e tipo", () => {
    const win = [hw("WINDOWS", "W1", { A: ["2025-01-01T00:00:00", "2026-06-01T00:00:00"] }), hw("WINDOWS", "W2", { A: ["2024-01-01T00:00:00", "2024-02-01T00:00:00"] })];
    const outros = [hw("SYSTEM UUID", "U1", { A: ["2024-01-01T00:00:00", "2026-06-01T00:00:00"], B: ["2023-01-01T00:00:00", "2023-02-01T00:00:00"] })];
    const l = linhasDeHwid(win, outros, "3meses", AGORA);
    expect(l.map((x) => x.valor)).toEqual(["W1", "U1"]);                           // W2 (2024) saiu; U1 fica porque é o único de B
    expect(Object.keys(l[1].celulas)).toEqual(["A", "B"]);
    expect(linhasDeHwid(win, outros, "tudo", AGORA).map((x) => x.valor)).toEqual(["W1", "W2", "U1"]);
  });
});
