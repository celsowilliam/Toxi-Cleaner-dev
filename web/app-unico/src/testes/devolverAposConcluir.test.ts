import { describe, expect, it } from "vitest";
import type { ClienteApi } from "../api";
import { devolverDaPartida } from "../toxi/rp";

// 10/12: Devolver pontos só acontece depois do Concluir, sem tela de conferência; reportados punidos nunca recebem.
function falso(jogadores: { id: number; sugestao: number | null }[]) {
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
  return { cliente, chamadas };
}

describe("devolverDaPartida", () => {
  it("devolve a sugestão a quem perdeu, menos os excluídos (reportados punidos)", async () => {
    const f = falso([{ id: 1, sugestao: 20 }, { id: 2, sugestao: 15 }, { id: 3, sugestao: null }, { id: 4, sugestao: 30 }]);
    const r = await devolverDaPartida(f.cliente, "28442542", ["4"], 1);
    expect(r.ok).toBe(true);
    const enviado = f.chamadas.find(([rota]) => rota === "/api/devolver_rp/enviar")![1] as { quantidades: Record<string, number> };
    expect(enviado.quantidades).toEqual({ "1": 20, "2": 15 });
  });

  it("sem ninguém a devolver, não envia nada", async () => {
    const f = falso([{ id: 4, sugestao: 30 }]);
    const r = await devolverDaPartida(f.cliente, "28442542", ["4"], 1);
    expect(r.ok).toBe(true);
    expect(f.chamadas.some(([rota]) => rota === "/api/devolver_rp/enviar")).toBe(false);
  });

  it("partida lida diferente da pedida: não envia", async () => {
    const f = falso([{ id: 1, sugestao: 20 }]);
    const r = await devolverDaPartida(f.cliente, "999", [], 1);
    expect(r.ok).toBe(false);
    expect(f.chamadas.some(([rota]) => rota === "/api/devolver_rp/enviar")).toBe(false);
  });
});
