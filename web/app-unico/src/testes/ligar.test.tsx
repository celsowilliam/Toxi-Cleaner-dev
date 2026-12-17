import { ARMAR } from "../punir/ConfirmarPunir";
import { trocar } from "./trocar";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import PunirDali from "../replay/PunirDali";
import Previa, { DESLIGADO, type Pedido } from "../replay/Previa";
import TelaRegistros from "../punir/TelaRegistros";
import { ESCRITA_DESLIGADA } from "../punir/Escrita";
import type { Jogador, Vereditos } from "../reports/dados";

// Preparar e Confirmar das escritas (garga.placar, garga.planilha) e do Replay (replay.*). Servidor falso, dados inventados.
type P = Record<string, unknown>;
const casoDe = (n: number) => "c_" + String(n).repeat(24);
const CONF = "Entendo que não pode ser desfeita";

type Opcoes = { preparar?: (p: P, foto: P) => unknown; confirmar?: () => unknown; andamento?: (p: P) => unknown };
const foto = { semana: "Semana 16", jogadores: 7 };

function replayFalso(o: Opcoes = {}) {
  const chamadas: [string, P][] = [];
  let n = 0;
  const agir = vi.fn(async () => (o.confirmar ?? (() => ({ executada: true, estado: "feito" })))());
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir,
    ler: vi.fn(async (rota: string, p: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (nome === "replay/rascunho") return { ok: true, caso: casoDe(++n), tipo: "replay.planilha", decisao: "executar", letras: ["A"], foto };
      if (nome === "acao/preparar") {
        const igual = { token: "t-acao", expira_em: 1, resumo: { acao: "planilha", rascunho: p.caso, ...foto, chave: "k", conta: "1600" } };
        return o.preparar ? o.preparar(p, igual.resumo) : igual;
      }
      if (nome === "replay/andamento") return (o.andamento ?? (() => ({ ok: true, estado: "nada", mensagem: "", link: "" })))(p);
      if (nome === "replay/abrir_drive") return { ok: true };
      throw new ErroApi(404, "nao_encontrado");
    }),
  } as unknown as ClienteApi;
  const pedido: Pedido = { acao: "planilha", semana: "Semana 16" };
  render(<ClienteContexto.Provider value={cliente}><Previa pedido={pedido} rotulo="Ver" /></ClienteContexto.Provider>);
  return { chamadas, agir, de: (x: string) => chamadas.filter(([r]) => r === x).map(([, p]) => p) };
}
const botao = (nome: string | RegExp) => screen.queryByRole("button", { name: nome }) as HTMLButtonElement | null;
async function atePreparar() {
  fireEvent.click(botao("Ver")!);
}
async function confirmar() {
  fireEvent.click(await screen.findByRole("button", { name: /^Gravar / }));
}
const corpo = { tipo: "replay.planilha", caso: casoDe(1), decisao: "executar", letras: ["A"] };

beforeEach(() => { ARMAR.ms = 0; });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Confirmar das escritas do Replay", () => {
  it("preparar e confirmar com o mesmo corpo, o texto e o token; grava uma vez", async () => {
    const f = replayFalso();
    await atePreparar();
    await screen.findByRole("group", { name: "Conferência" });
    expect(f.de("acao/preparar")).toEqual([corpo]);
    await confirmar();
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir.mock.calls).toEqual([["/api/acao/confirmar", { ...corpo, confirmacao: CONF }, "t-acao"]]);
    expect(botao("Preparar")).toBeNull();
    expect(botao(/^Gravar /)).toBeNull();
  });

  it("chave desligada neste PC (501): a tela diz e não há o que confirmar", async () => {
    const f = replayFalso({ preparar: () => { throw new AcaoIndisponivel(); } });
    await atePreparar();
    expect(await screen.findByText(DESLIGADO)).toBeTruthy();
    expect(botao("Preparar")).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  const resumo = (r: P) => ({ token: "t", expira_em: 1, resumo: r });
  it.each<[string, (p: P, r: P) => unknown, RegExp]>([
    ["número diferente da prévia", (_p, r) => resumo({ ...r, jogadores: 8 }), /diferente da prévia/],
    ["outro rascunho", (_p, r) => resumo({ ...r, rascunho: casoDe(9) }), /Erro de leitura/],
    ["outra ação", (_p, r) => resumo({ ...r, acao: "apagar_semana" }), /Erro de leitura/],
    ["bloqueado", (_p, r) => ({ ...resumo(r), bloqueado: true }), /Erro de leitura/],
    ["recusa do app", () => { throw new ErroApi(409, "replay_desatualizado"); }, /Atualize o Replay GC/],
  ])("preparar com %s: nada a confirmar", async (_n, preparar, frase) => {
    const f = replayFalso({ preparar });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(botao(/^Gravar /)).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("recusa antes de gravar libera preparar de novo", async () => {
    replayFalso({ confirmar: () => { throw new ErroApi(409, "semana_na_fila"); } });
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/está na fila/);
    expect(botao("Conferir de novo")).toBeTruthy();
  });

  it.each<[string, () => unknown]>([
    ["502", () => { throw new ErroApi(502, "resultado_incerto"); }],
    ["queda da conexão", () => { throw new Error("rede"); }],
    ["registro incerto", () => ({ executada: false, estado: "incerto", hora: "10:00" })],
  ])("incerta (%s): fica visível e uma prévia nova não libera repetir", async (_n, resposta) => {
    const f = replayFalso({ confirmar: resposta });
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("alert")).textContent).toBe("Resultado incerto: confira no site, não repita.");
    fireEvent.click(botao("Ver")!);
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(botao("Preparar")).toBeNull();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it("acompanha o andamento enquanto roda e abre o link pelo app, sem mandar endereço", async () => {
    let soltar!: (v: unknown) => void;
    let vez = 0;
    const f = replayFalso({ confirmar: () => new Promise((r) => { soltar = r; }), andamento: () => (++vez === 1
      ? { ok: true, estado: "executando", mensagem: "Gravando", link: "" }
      : { ok: true, estado: "feito", mensagem: "Enviado", link: "https://drive.google.com/file/d/falso0000000/view" }) });
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("region", { name: "Andamento" })).textContent).toContain("Executando: Gravando");
    expect(botao("Preparar")).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: "Abrir no Drive" }, { timeout: 4000 }));
    expect(f.de("replay/abrir_drive")).toEqual([{ caso: casoDe(1) }]);
    expect(f.de("replay/andamento")[0]).toEqual({ caso: casoDe(1) });
    await act(async () => { soltar({ executada: true, estado: "feito" }); });
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir).toHaveBeenCalledTimes(1);
  }, 10000);
});

describe("Confirmar das escritas do Garga", () => {
  const registrosLidos = { incertas: [], admin_id: "123", placar: { smurfs: 3, principais: 1, corrigido: false }, planilhas: ["Alfa"],
    planilha: "Alfa", lido_em: "14:05", smurf: { total_links: 0, links: [], sessao: [] },
    toxicidade: { total_links: 0, links: [], sessao: [], resumo: { punidos: 0, banidos: 0, alertas: 0, por_nivel: {} } } };

  function garga(preparar?: () => unknown) {
    const chamadas: [string, P][] = [];
    const agir = vi.fn(async () => ({ executada: true, estado: "feito" }));
    let n = 0;
    const cliente = {
      abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir,
      ler: vi.fn(async (rota: string, p: P = {}) => {
        const nome = rota.replace("/api/", "");
        chamadas.push([nome, p]);
        if (nome === "punir/registros") return registrosLidos;
        if (nome === "punir/rascunho_escrita") {
          return { caso: casoDe(++n), tipo: "garga.placar", decisao: "aplicar", letras: ["A"], foto: { atual: 3, novo: p.smurfs } };
        }
        if (nome === "acao/preparar") {
          if (preparar) return preparar();
          return { token: "t", expira_em: 1, resumo: { acao: "placar", rascunho: p.caso, atual: 3, novo: 5, conta: "123", chave: "k" } };
        }
        if (nome === "punir/andamento") return { estado: "feito", caso: casoDe(1), mensagem: "Placar corrigido", alvos: [], alertas: [] };
        throw new ErroApi(404, "nao_encontrado");
      }),
    } as unknown as ClienteApi;
    render(<ClienteContexto.Provider value={cliente}><TelaRegistros /></ClienteContexto.Provider>);
    return { chamadas, agir };
  }
  async function corrigir() {
    fireEvent.change(await screen.findByLabelText("Número certo de smurfs"), { target: { value: "5" } });
    fireEvent.click(botao("Corrigir número")!);
  }

  it("Corrigir número: mesmo caminho, com o andamento do app", async () => {
    const f = garga();
    await corrigir();
    await confirmar();
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir.mock.calls[0]).toEqual(["/api/acao/confirmar",
      { tipo: "garga.placar", caso: casoDe(1), decisao: "aplicar", letras: ["A"], confirmacao: CONF }, "t"]);
    const a = within(await screen.findByRole("region", { name: "Andamento" }));
    expect(a.getByText("Concluído: Placar corrigido")).toBeTruthy();
  });

  it("501: diz que a chave está desligada", async () => {
    const f = garga(() => { throw new AcaoIndisponivel(); });
    await corrigir();
    expect(await screen.findByText(ESCRITA_DESLIGADA)).toBeTruthy();
    expect(f.agir).not.toHaveBeenCalled();
  });
});

describe("Punir a partir da semana, em um clique", () => {
  it("o botão aparece com o ID e a conferência vem no clique", async () => {
    const jogador = { id_gc: "111", nick: "Falso", banido: false,
      partidas: [{ id: "9000001", reports: [{ por: "R", id_reporter: "501", motivo: "x", round: "1", hora: "10:00" }] }] } as unknown as Jogador;
    const vereditos = { semana: "Semana 16", finais: [], rascunhos: [],
      vereditos: [{ id_gc: "111", partida: "9000001", decisao: "x", texto: "frase", provas: ["https://exemplo.invalid/p"], quando: "01/01" }] } as unknown as Vereditos;
    const cliente = {
      abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir: vi.fn(),
      ler: vi.fn(async (rota: string) => rota.endsWith("punir/nick") ? { entrada: "111", id: "111", nick: "Falso" } : rota.endsWith("catalogo")
        ? { modalidades: [], niveis: [{ valor: "1", rotulo: "1" }], nivel_ban: "ban", nivel_padrao: "1", motivos: [{ valor: "23", rotulo: "Voz" }],
            alertas: [], admin_id: "7", max_contas: 12 }
        : { caso: casoDe(1), tipo: "garga.punir", modalidade: "toxicidade", decisao: "aplicar", letras: ["A"],
            contas: [{ letra: "A", papel: "jogador", entrada: "111", acao: "Cartão 1" }], textos: {}, avisos: [] }),
    } as unknown as ClienteApi;
    render(<ClienteContexto.Provider value={cliente}><PunirDali jogador={jogador} vereditos={vereditos} /></ClienteContexto.Provider>);
    fireEvent.click(botao("Punir este jogador")!);
    fireEvent.change(await screen.findByLabelText("Punição"), { target: { value: "1" } });
    trocar(screen.getByLabelText("Motivo"), "23");
    fireEvent.click(botao("Aplicar punição")!);
    const b = await screen.findByRole("button", { name: /Punir ID 111/ }, { timeout: 3000 }) as HTMLButtonElement;
    await new Promise((ok) => setTimeout(ok, 700));                              // o botão recém-aparecido não aceita clique
    fireEvent.click(b);
    expect(await screen.findByRole("alert")).toBeTruthy();                       // leitura que não confere: nada é gravado
    expect(cliente.agir).not.toHaveBeenCalled();
  });
});
