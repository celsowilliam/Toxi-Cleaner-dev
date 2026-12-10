import { describe, expect, it } from "vitest";
import type { ClienteApi } from "../api";
import { devolverDaPartida } from "../toxi/rp";

// 10/12: Devolver pontos só depois do Concluir, sem tela de conferência. Só devolve se o time do REPORTANTE perdeu
// (o RP dele na partida caiu); reportados punidos nunca recebem.
type J = { id: number; time: string; pontos: number | null; sugestao: number | null };
const perde = (id: number, time: string, pontos: number): J => ({ id, time, pontos, sugestao: -pontos });
const ganha = (id: number, time: string, pontos: number): J => ({ id, time, pontos, sugestao: null });

function falso(jogadores: J[]) {
  const chamadas: [string, unknown][] = [];
  let fase = "buscando";
  const cliente = {
    ler: async (rota: string, corpo: unknown) => {
      chamadas.push([rota, corpo]);
      if (rota === "/api/devolver_rp/buscar") { fase = "pronta"; return {}; }
      if (rota === "/api/devolver_rp/preparar") { fase = "terminou"; return { token: "t" }; }
      if (rota === "/api/devolver_rp/estado") return { fase, partida: 28442542, jogadores, erro: null, limite: 500, resumo: { sucesso: 2, erro: 0, pulados: 0 } };
      throw new Error("rota inesperada");
    },
    agir: async (rota: string, corpo: unknown) => { chamadas.push([rota, corpo]); return {}; },
  } as unknown as ClienteApi;
  const enviou = () => chamadas.find(([rota]) => rota === "/api/devolver_rp/enviar")?.[1] as { quantidades: Record<string, number> } | undefined;
  return { cliente, enviou };
}
const TIME = [perde(1, "A", -20), perde(2, "A", -15), perde(4, "A", -30), ganha(5, "B", 20), ganha(6, "B", 18)];

describe("devolverDaPartida", () => {
  it("o time do reportante perdeu: devolve a quem perdeu, menos os reportados punidos", async () => {
    const f = falso(TIME);
    const r = await devolverDaPartida(f.cliente, "28442542", ["4"], "1", 1);
    expect(r.ok).toBe(true);
    expect(f.enviou()!.quantidades).toEqual({ "1": 20, "2": 15 });
  });

  it("o reportante ganhou pontos: o time dele ganhou, não devolve nada", async () => {
    const f = falso(TIME);
    const r = await devolverDaPartida(f.cliente, "28442542", [], "5", 1);
    expect(r).toEqual({ ok: true, texto: "Pontos não devolvidos: o time do reportante ganhou." });
    expect(f.enviou()).toBeUndefined();
  });

  it("reportante fora da partida: não devolve e diz por quê", async () => {
    const f = falso(TIME);
    const r = await devolverDaPartida(f.cliente, "28442542", [], "999", 1);
    expect(r.texto).toMatch(/não aparece/);
    expect(f.enviou()).toBeUndefined();
  });

  it("RP do reportante ilegível: para sem devolver", async () => {
    const f = falso([{ id: 1, time: "A", pontos: null, sugestao: null }]);
    const r = await devolverDaPartida(f.cliente, "28442542", [], "1", 1);
    expect(r.ok).toBe(false);
    expect(f.enviou()).toBeUndefined();
  });

  it("partida lida diferente da pedida: não envia", async () => {
    const f = falso(TIME);
    const r = await devolverDaPartida(f.cliente, "999", [], "1", 1);
    expect(r.ok).toBe(false);
    expect(f.enviou()).toBeUndefined();
  });
});
