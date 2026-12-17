import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TelaArquivos, TelaDiagnostico } from "../ferramentas/Telas";

// Servidor falso no formato do Replay (app_unico/secoes/ferramentas_replay/LEIAME.md). Apagar é ação: o token vem de
// /api/acao/preparar, que hoje responde 501 (AcaoIndisponivel); o teste também cobre o caminho com token.
type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;

function falso(rotas: Rotas, acao?: (rota: string, p: Record<string, unknown>, t: string) => unknown) {
  const chamadas: [string, Record<string, unknown>][] = [];
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, p: Record<string, unknown> = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (nome === "acao/preparar") {
        if (!acao) throw new AcaoIndisponivel();
        return { token: "tok-acao" };
      }
      const f = rotas[nome];
      if (!f) throw new ErroApi(404, "nao_encontrado");
      return f(p);
    }) as ClienteApi["ler"],
    agir: vi.fn(async (rota: string, p: Record<string, unknown>, t: string) => acao!(rota, p, t)) as unknown as ClienteApi["agir"],
  };
  return { cliente, chamadas };
}

const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);
const previaAntigos = () => ({ replay_classico: "fechado", previa_id: "pv1", total_mb: 300,
  demos: [{ id: "d1", nome: "demo 1", mb: 200, motivo: "analisada há 20 dias" }],
  partidas: [{ id: "9000001", mb: 100, motivo: "há 70 dias" }], bloqueadas_sem_resumo: ["9000009"] });

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Ferramentas > Espaço no PC (arquivos antigos)", () => {
  it("lista o que passou do prazo, com um X em cada linha e o Excluir todas; nada some sem confirmar", async () => {
    const { cliente, chamadas } = falso({ "ferramentas_replay/antigos_previa": previaAntigos });
    com(cliente, <TelaArquivos />);
    expect(await screen.findByText("Demo demo 1")).toBeTruthy();
    expect(screen.getByText(/#9000009/)).toBeTruthy();                    // sem resumo: fica
    expect(screen.getByRole("button", { name: "Excluir Demo demo 1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Excluir Replay da partida 9000001" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Excluir todas/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Excluir Demo demo 1" }));
    expect(await screen.findByText(/Não dá para desfazer/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(chamadas.map(([n]) => n)).toEqual(["ferramentas_replay/antigos_previa"]);
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("o X exclui só aquele item: pede o token, usa com os mesmos ids e atualiza a lista", async () => {
    let n = 0;
    const { cliente, chamadas } = falso({
      "ferramentas_replay/antigos_previa": () => (n++ ? { ...previaAntigos(), demos: [] } : previaAntigos()),
      "ferramentas_replay/antigos_preparar": () => ({ ok: true, token: "tok-antigos", demos: 1, partidas: 0, mb: 200 }),
    }, () => ({ ok: true, demos: 1, partidas: 0, mb: 200, sem_resumo: [] }));
    com(cliente, <TelaArquivos />);
    fireEvent.click(await screen.findByRole("button", { name: "Excluir Demo demo 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "Excluir" }));
    expect(await screen.findByText(/1 item excluído/)).toBeTruthy();
    expect(chamadas.find(([nome]) => nome === "ferramentas_replay/antigos_preparar")![1]).toEqual({ demos: ["d1"] });
    expect(cliente.agir).toHaveBeenCalledWith("/api/ferramentas_replay/antigos_apagar", { demos: ["d1"] }, "tok-antigos");
    await waitFor(() => expect(screen.queryByText("Demo demo 1")).toBeNull());
  });

  it("Excluir todas manda só {todos: true}, nunca a lista nem caminho", async () => {
    const { cliente } = falso({
      "ferramentas_replay/antigos_previa": previaAntigos,
      "ferramentas_replay/antigos_preparar": () => ({ ok: true, token: "tok-todos", demos: 1, partidas: 1, mb: 300 }),
    }, () => ({ ok: true, demos: 1, partidas: 1, mb: 300, sem_resumo: [] }));
    com(cliente, <TelaArquivos />);
    fireEvent.click(await screen.findByRole("button", { name: /Excluir todas/ }));
    expect(await screen.findByText(/todas as 2/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Excluir" }));
    expect(await screen.findByText(/2 itens excluídos/)).toBeTruthy();
    expect(cliente.agir).toHaveBeenCalledWith("/api/ferramentas_replay/antigos_apagar", { todos: true }, "tok-todos");
  });

  it("com o Replay ilegível, os botões de excluir ficam travados", async () => {
    const { cliente } = falso({ "ferramentas_replay/antigos_previa": () => ({ ...previaAntigos(), replay_classico: "ilegivel" }) });
    com(cliente, <TelaArquivos />);
    expect(await screen.findByText(/apagar fica bloqueado/)).toBeTruthy();
    expect((screen.getByRole("button", { name: /Excluir todas/ }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Excluir Demo demo 1" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("Ferramentas > Diagnóstico de voz", () => {
  it("a tela explica em linguagem simples para que serve, sem pedir nada ao app", () => {
    const { cliente } = falso({});
    com(cliente, <TelaDiagnostico />);
    const ajuda = screen.getByRole("region", { name: "Para que serve" }).textContent!;
    expect(ajuda).toContain("Use quando a voz ou o texto de um jogador não aparecer numa partida já gerada.");
    expect(ajuda).toContain("sem nick");
    expect(ajuda).toContain("Não muda nada.");
    expect(cliente.ler).not.toHaveBeenCalled();
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("só aceita número de partida e mostra o resumo (jogadores como J1, J2)", async () => {
    const { cliente, chamadas } = falso({ "ferramentas_replay/diagnostico": (p) => ({ partida: p.partida, texto: "2 de 10 sem voz.", linhas: ["J1: sem áudio", "J2: ok"] }) });
    com(cliente, <TelaDiagnostico />);
    const botao = screen.getByRole("button", { name: /Diagnosticar/ }) as HTMLButtonElement;
    fireEvent.change(screen.getByPlaceholderText("Número da partida"), { target: { value: "abc" } });
    expect(botao.disabled).toBe(true);
    fireEvent.change(screen.getByPlaceholderText("Número da partida"), { target: { value: "9000001" } });
    fireEvent.click(botao);
    expect(await screen.findByText("J1: sem áudio")).toBeTruthy();
    expect(chamadas).toEqual([["ferramentas_replay/diagnostico", { partida: "9000001" }]]);
    expect(cliente.agir).not.toHaveBeenCalled();
  });
});
