import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import Previa, { DESLIGADO, LimparDemos, type Pedido } from "../replay/Previa";

// Servidor falso no formato do LEIAME de app_unico/secoes/replay ("Planilha, Drive e excluir"). Só dados inventados.
type P = Record<string, unknown>;
const CASO = "c_" + "a".repeat(24);
const REF = "abcdefabcdef";
const resposta = (tipo: string, foto: P, extra: P = {}) => ({ ok: true, caso: CASO, tipo, decisao: "executar", letras: ["A"], foto, ...extra });

function abrir(el: JSX.Element, rascunho: (p: P) => unknown) {
  const chamadas: [string, P][] = [];
  const agir = vi.fn();
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => { chamadas.push([rota, params]); return rascunho(params); }),
    agir,
  } as unknown as ClienteApi;
  const tela = render(<ClienteContexto.Provider value={cliente}>{el}</ClienteContexto.Provider>);
  return { chamadas, agir, ...tela };
}
const botao = (nome: string) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const CASOS: [string, Pedido, string, P, RegExp][] = [
  ["planilha", { acao: "planilha", semana: "Semana 16" }, "replay.planilha", { semana: "Semana 16", jogadores: 7 }, /Gravar a Semana 16 na planilha dos reports: 7 jogadores/],
  ["prova ao Drive", { acao: "drive_prova", partida: "9000001", ref: REF }, "replay.drive", { partida: "9000001", nome: "Zeca", pasta: "Provas Replay GC" }, /prova de Zeca \(partida 9000001\)/],
  ["comparação ao Drive", { acao: "drive_smurf", comparacao: "smurf_aaaaaaaa" }, "replay.drive", { comparacao: "smurf_aaaaaaaa", perfis: 2, audios: 3, pasta: "Provas Replay GC" }, /3 áudios de 2 perfis/],
  ["excluir comparação", { acao: "apagar_smurf", comparacao: "smurf_aaaaaaaa" }, "replay.apagar", { comparacao: "smurf_aaaaaaaa", quando: "01/01", perfis: 2, audios: 3 }, /Excluir a comparação de 01\/01/],
  ["excluir áudio", { acao: "apagar_voz", item: "voz_aaaaaaaa" }, "replay.apagar", { item: "voz_aaaaaaaa", nome: "audio", quando: "01/01", demo: false }, /Excluir o áudio audio/],
  ["limpar a semana", { acao: "apagar_semana", semana: "Semana 16", com_sem_veredito: false, com_soltas: false }, "replay.apagar",
    { semana: "Semana 16", jogador: "", com_sem_veredito: false, com_soltas: false, soltas: 0, mb: 500, partidas: [{ id: "9000001", decidida: true, demo_mb: 400, replay_mb: 100 }] }, /1 partidas, 500 MB/],
];

describe("Replay: planilha, Drive e excluir só mostram a prévia", () => {
  it.each(CASOS)("%s: manda o pedido do contrato, mostra a prévia e deixa Confirmar desligado", async (_n, pedido, tipo, foto, texto) => {
    const f = abrir(<Previa pedido={pedido} rotulo="Ver" />, () => resposta(tipo, foto));
    expect(f.chamadas).toEqual([]);
    fireEvent.click(botao("Ver"));
    const r = await screen.findByRole("region", { name: "Prévia: Ver" });
    expect(r.textContent).toMatch(texto);
    expect(r.textContent).toContain("Prévia: nada foi feito.");
    expect(r.textContent).toContain(DESLIGADO);
    const confirmar = within(r).getByRole("button", { name: "Confirmar" }) as HTMLButtonElement;
    expect(confirmar.disabled).toBe(true);
    fireEvent.click(confirmar);
    expect(f.chamadas).toEqual([["/api/replay/rascunho", pedido]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each<[string, P]>([
    ["outro tipo", resposta("replay.apagar", { semana: "Semana 16", jogadores: 7 })],
    ["outra semana", resposta("replay.planilha", { semana: "Semana 17", jogadores: 7 })],
    ["sem a contagem", resposta("replay.planilha", { semana: "Semana 16" })],
    ["caso estranho", resposta("replay.planilha", { semana: "Semana 16", jogadores: 7 }, { caso: "9000001" })],
    ["sem ok", resposta("replay.planilha", { semana: "Semana 16", jogadores: 7 }, { ok: false })],
  ])("%s: erro, sem prévia", async (_n, r) => {
    abrir(<Previa pedido={{ acao: "planilha", semana: "Semana 16" }} rotulo="Ver" />, () => r);
    fireEvent.click(botao("Ver"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("region")).toBeNull();
  });

  it.each<[string, RegExp]>([["semana_ja_gravada", /já foi gravada/], ["replay_desatualizado", /Atualize o Replay GC/],
    ["drive_fechado", /Google Drive/], ["replay_fechado", /O Replay GC está fechado/], ["nada_para_apagar", /nada para apagar/]])(
    "erro %s em português", async (codigo, frase) => {
      abrir(<Previa pedido={{ acao: "planilha", semana: "Semana 16" }} rotulo="Ver" />, () => { throw new ErroApi(409, codigo); });
      fireEvent.click(botao("Ver"));
      expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    });

  it("limpar: opções mudadas apagam a prévia; do jogador não oferece demos soltas", async () => {
    const f = abrir(<LimparDemos semana="Semana 16" />, (p) => resposta("replay.apagar", { semana: p.semana, jogador: "", com_sem_veredito: p.com_sem_veredito,
      com_soltas: p.com_soltas, soltas: 0, mb: 10, partidas: [] }));
    fireEvent.click(botao("Limpar as demos da semana"));
    await screen.findByRole("region");
    fireEvent.click(screen.getByRole("checkbox", { name: "Incluir sem veredito" }));
    expect(screen.queryByRole("region")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Incluir demos soltas" }));
    fireEvent.click(botao("Limpar as demos da semana"));
    await screen.findByRole("region");
    expect(f.chamadas.map(([, p]) => [p.com_sem_veredito, p.com_soltas])).toEqual([[false, false], [true, true]]);
    cleanup();
    const j = abrir(<LimparDemos semana="Semana 16" jogador="111" />, (p) => resposta("replay.apagar", { semana: p.semana, jogador: p.jogador,
      com_sem_veredito: false, com_soltas: false, soltas: 0, mb: 10, partidas: [] }));
    expect(screen.queryByRole("checkbox", { name: "Incluir demos soltas" })).toBeNull();
    fireEvent.click(botao("Limpar as demos deste jogador"));
    expect((await screen.findByRole("region")).textContent).toContain("só o jogador 111");
    await waitFor(() => expect(j.chamadas[0][1]).toEqual({ acao: "apagar_semana", semana: "Semana 16", jogador: "111", com_sem_veredito: false, com_soltas: false }));
  });
});
