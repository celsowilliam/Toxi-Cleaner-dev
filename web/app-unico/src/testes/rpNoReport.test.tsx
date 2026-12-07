import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import { PorPartida } from "../toxi/TelaDevolverRp";

// Devolver pontos aberto dentro do report. IDs inventados.
const estado = (partida: number) => ({ fase: "pronta", partida, progresso: "", erro: null, limite: 100, resultados: [], resumo: null,
  motivos: [{ valor: "", rotulo: "Não definido" }],
  jogadores: [{ id: 11, time: "A", pontos: -20, sugestao: 20 }, { id: 33, time: "A", pontos: -9, sugestao: 9 }, { id: 22, time: "B", pontos: 15, sugestao: null }] });

const abrir = (partida: number) => {
  const chamadas: string[] = [];
  const agir = vi.fn();
  const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir,
    ler: vi.fn(async (rota: string) => { chamadas.push(rota); return rota.endsWith("/estado") ? estado(partida) : {}; }) } as unknown as ClienteApi;
  render(<PorPartida cliente={cliente} partidaInicial="555" reportados={["11"]} nomes={{ "11": "NickFalso" }} />);
  return { chamadas, agir };
};
const campo = (id: number) => screen.getByLabelText(`RP de ${id}`) as HTMLInputElement;

afterEach(cleanup);

describe("Devolver pontos no report", () => {
  it("preenche quem perdeu, menos o reportado, que fica marcado; nada é enviado", async () => {
    const f = abrir(555);
    await vi.waitFor(() => expect(campo(33).value).toBe("9"));
    expect(campo(11).value).toBe("");
    expect(campo(22).value).toBe("");
    expect(within(campo(11).closest("tr")!).getByText("Reportado")).toBeTruthy();
    expect(screen.getByText("+9 RP")).toBeTruthy();
    expect(f.chamadas).toContain("/api/devolver_rp/buscar");
    fireEvent.click(screen.getByRole("button", { name: "Preencher quem perdeu" }));
    expect(campo(11).value).toBe("");
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("o que o app tem é de OUTRA partida: nenhum campo aparece", async () => {
    const f = abrir(999);
    await vi.waitFor(() => expect(f.chamadas).toContain("/api/devolver_rp/buscar"));
    expect(screen.queryByLabelText("RP de 11")).toBeNull();
    expect(screen.queryByRole("button", { name: "Devolver RP" })).toBeNull();
  });
});
