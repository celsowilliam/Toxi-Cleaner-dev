import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TelaArquivos, TelaDemos, TelaDiagnostico } from "../ferramentas/Telas";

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

describe("Ferramentas > Arquivos antigos", () => {
  it("mostra a prévia, só apaga depois de confirmar, e hoje diz que nada foi apagado", async () => {
    const { cliente, chamadas } = falso({ "ferramentas_replay/antigos_previa": previaAntigos });
    com(cliente, <TelaArquivos />);
    expect(await screen.findByText("Demo demo 1")).toBeTruthy();
    expect(screen.getByText(/#9000009/)).toBeTruthy();                    // sem resumo: fica
    fireEvent.click(screen.getByRole("checkbox", { name: "Partida 9000001" }));    // desmarca a partida
    fireEvent.click(screen.getByRole("button", { name: /Apagar 1 item \(200 MB\)/ }));
    const apagar = screen.getByRole("button", { name: /^Apagar$/ }) as HTMLButtonElement;
    expect(apagar.disabled).toBe(true);                                    // sem "Entendo..." não apaga
    expect(chamadas.some(([n]) => n === "acao/preparar")).toBe(false);
    fireEvent.click(screen.getByRole("checkbox", { name: "Entendo que não dá para desfazer" }));
    fireEvent.click(apagar);
    expect(await screen.findByText(/Nada foi apagado/)).toBeTruthy();
    expect(chamadas.find(([n]) => n === "acao/preparar")?.[1]).toEqual(
      { secao: "ferramentas_replay", rota: "antigos_apagar", params: { demos: ["d1"], partidas: [], previa_id: "pv1" } });
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("com o token de ação, manda só os ids escolhidos e o mesmo previa_id; prévia velha é recusada", async () => {
    const agiu: unknown[] = [];
    const { cliente } = falso({ "ferramentas_replay/antigos_previa": previaAntigos },
      (rota, p, t) => { agiu.push([rota, p, t]); throw new ErroApi(409, "previa_mudou"); });
    com(cliente, <TelaArquivos />);
    fireEvent.click(await screen.findByRole("button", { name: /Apagar 2 itens/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Entendo que não dá para desfazer" }));
    fireEvent.click(screen.getByRole("button", { name: /^Apagar$/ }));
    expect(await screen.findByText(/mudaram desde a prévia/)).toBeTruthy();
    expect(agiu).toEqual([["/api/ferramentas_replay/antigos_apagar", { demos: ["d1"], partidas: ["9000001"], previa_id: "pv1" }, "tok-acao"]]);
  });

  it("Replay clássico ilegível bloqueia o apagar", async () => {
    const { cliente } = falso({ "ferramentas_replay/antigos_previa": () => ({ ...previaAntigos(), replay_classico: "ilegivel" }) });
    com(cliente, <TelaArquivos />);
    expect(await screen.findByText(/apagar fica bloqueado/)).toBeTruthy();
    expect((screen.getByRole("button", { name: /Apagar 2 itens/ }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("Ferramentas > Demos da semana", () => {
  const previa = (p: Record<string, unknown>) => ({ replay_classico: "fechado", semana: p.semana, previa_id: `pv-${p.com_sem_veredito}-${p.com_soltas}`,
    mb_total: 500, partidas: [{ id: "9000001", decidida: true, ocupada: false, demo_mb: 400, replay_mb: 100, apagara: true },
                              { id: "9000002", decidida: false, ocupada: false, demo_mb: 300, replay_mb: 50, apagara: Boolean(p.com_sem_veredito) }],
    bloqueadas_sem_resumo: [], sem_veredito: 1, ocupadas: 0, mb_decididas: 500, mb_sem_veredito: 350, soltas: 2, mb_soltas: 80,
    com_sem_veredito: p.com_sem_veredito, com_soltas: p.com_soltas });

  it("escolher a semana na lista já mostra a prévia; mostra a demo e baixa as que faltam pelo Replay", async () => {
    const { cliente, chamadas } = falso({ "ferramentas_replay/semana_previa": previa,
      "reports_semana/semanas": () => ({ ok: true, semanas: [{ nome: "Semana 98", situacao: null, jogadores: 1, partidas: 2, reports: 3, sem_veredito: 1, ignorados: 0 }] }),
      "replay/mostrar_demo": () => ({ ok: true }), "replay/preparar": () => ({ ok: true, novas: 1, buscar_links: 0 }) });
    com(cliente, <TelaDemos />);
    fireEvent.click(await screen.findByRole("option", { name: "Semana 98 · 2" }));
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar a demo da partida 9000001" }));
    fireEvent.click(screen.getByRole("button", { name: "Baixar as demos que faltam" }));
    expect(await screen.findByText("1 partida entrou na fila.")).toBeTruthy();
    expect(screen.getByText(/abrir o navegador dele/)).toBeTruthy();
    expect(chamadas.filter(([n]) => n !== "reports_semana/semanas")).toEqual([
      ["ferramentas_replay/semana_previa", { semana: "Semana 98", com_sem_veredito: false, com_soltas: false }],
      ["replay/mostrar_demo", { partida: "9000001" }], ["replay/preparar", { semana: "Semana 98" }]]);
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("trocar uma opção refaz a prévia; o limpar manda as opções e o previa_id da prévia mostrada", async () => {
    const { cliente, chamadas } = falso({ "ferramentas_replay/semana_previa": previa });
    com(cliente, <TelaDemos />);
    fireEvent.change(screen.getByPlaceholderText("Semana 98"), { target: { value: "Semana 98" } });
    fireEvent.click(screen.getByRole("button", { name: /Ver prévia/ }));
    await screen.findByText("#9000002");
    fireEvent.click(screen.getByRole("checkbox", { name: "Incluir sem veredito" }));
    await waitFor(() => expect(chamadas.filter(([n]) => n === "ferramentas_replay/semana_previa")).toHaveLength(2));
    expect(chamadas[chamadas.length - 1][1]).toEqual({ semana: "Semana 98", com_sem_veredito: true, com_soltas: false });
    fireEvent.click(await screen.findByRole("button", { name: /Limpar Semana 98/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Entendo que não dá para desfazer" }));
    fireEvent.click(screen.getByRole("button", { name: /^Apagar$/ }));
    expect(await screen.findByText(/Nada foi apagado/)).toBeTruthy();
    expect(chamadas.find(([n]) => n === "acao/preparar")?.[1]).toEqual({ secao: "ferramentas_replay", rota: "semana_limpar",
      params: { semana: "Semana 98", com_sem_veredito: true, com_soltas: false, previa_id: "pv-true-false" } });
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
