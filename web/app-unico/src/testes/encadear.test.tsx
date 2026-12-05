import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AguardandoLogin from "../AguardandoLogin";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import Preparando from "../partida/Preparando";
import TelaVoz from "../replay/TelaVoz";

// "Abrir" encadeia as leituras (replay/LEIAME, "Abrir sem segunda etapa") e o aviso de login (LEIAME do app).
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

function falso(rotas: Rotas) {
  const chamadas: [string, P][] = [];
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir: vi.fn(),
    ler: vi.fn(async (rota: string, p: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (!rotas[nome]) throw new ErroApi(404, "nao_encontrado");
      return rotas[nome](p);
    }),
  } as unknown as ClienteApi;
  const de = (n: string) => chamadas.filter(([r]) => r === n).map(([, p]) => p);
  return { cliente, chamadas, de };
}
const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);
const motor = (extra: P = {}) => ({ ok: true, pausada: false, atual: null, fila: [], feitas: [], prontas: {}, ...extra });
const andando = (aviso: string | null = null) => ({ id: "9000001", tipo: "partida", etapa: "demo", pct: 40, pronto: false, fim: false, erro: null, aviso });

afterEach(() => { cleanup(); vi.restoreAllMocks(); document.body.className = ""; });

describe("Aguardando login no navegador", () => {
  it("aparece enquanto o app espera o login, esconde os Lendo... e some depois", async () => {
    let aguardando = true;
    const f = falso({ "nucleo/login": () => ({ aguardando }) });
    const tela = render(<AguardandoLogin cliente={f.cliente} intervaloMs={5} />);
    expect(await screen.findByRole("status")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("Aguardando login no navegador");
    await waitFor(() => expect(document.body.classList.contains("aguardando-login")).toBe(true));
    aguardando = false;
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
    expect(document.body.classList.contains("aguardando-login")).toBe(false);
    tela.unmount();
    const n = f.chamadas.length;
    await new Promise((r) => setTimeout(r, 30));
    expect(f.chamadas.length).toBe(n);
  });

  it.each<[string, () => unknown]>([["resposta estranha", () => ({ aguardando: "sim" })], ["erro", () => { throw new ErroApi(500, "x"); }]])(
    "%s: não mostra o aviso", async (_n, resposta) => {
      const f = falso({ "nucleo/login": resposta });
      render(<AguardandoLogin cliente={f.cliente} intervaloMs={5} />);
      await waitFor(() => expect(f.chamadas.length).toBeGreaterThan(1));
      expect(screen.queryByRole("status")).toBeNull();
    });
});

describe("Abrir a partida prepara chat e replay sozinho", () => {
  it("pede uma vez, acompanha, mostra o login e relê a aba quando fica pronto", async () => {
    let voz = 0, chat = 0;
    const pronto = vi.fn();
    const f = falso({
      "replay/preparar_tudo": () => ({ ok: true, chat: "lendo", voz: "gerando" }),
      "replay/chat_partida": () => (++chat < 2 ? { ok: true, estado: "lendo", msg: "Faça o login" } : { ok: true, estado: "erro", msg: "" }),
      "replay/estado": () => (++voz < 3 ? motor({ atual: andando() }) : motor()),
    });
    com(f.cliente, <Preparando cliente={f.cliente} partida="9000001" aoPronto={pronto} intervaloMs={20} />);
    expect(await screen.findByText("Aguardando login no navegador")).toBeTruthy();
    await waitFor(() => expect(pronto).toHaveBeenCalledTimes(1));
    expect((await screen.findByRole("alert")).textContent).toBe("Não consegui preparar o chat.");
    expect(f.de("replay/preparar_tudo")).toEqual([{ partida: "9000001", o_que: ["chat", "voz"] }]);
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    await waitFor(() => expect(f.de("replay/preparar_tudo")[1]).toEqual({ partida: "9000001", o_que: ["chat", "voz"], de_novo: true }));
  });

  it("tudo já pronto: um pedido, nada na tela e a aba não é relida", async () => {
    const pronto = vi.fn();
    const f = falso({ "replay/preparar_tudo": () => ({ ok: true, chat: "lido", voz: "pronta" }) });
    com(f.cliente, <Preparando cliente={f.cliente} partida="9000001" aoPronto={pronto} />);
    await waitFor(() => expect(f.chamadas).toHaveLength(1));
    await new Promise((r) => setTimeout(r, 20));
    expect(pronto).not.toHaveBeenCalled();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it.each<[string, () => unknown]>([["sem os campos", () => ({ ok: true })], ["recusa", () => { throw new ErroApi(409, "replay_desatualizado"); }]])(
    "%s: erro com Tentar de novo", async (_n, resposta) => {
      const f = falso({ "replay/preparar_tudo": resposta });
      com(f.cliente, <Preparando cliente={f.cliente} partida="9000001" aoPronto={() => {}} />);
      expect((await screen.findByRole("alert")).textContent).toBeTruthy();
      expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeTruthy();
    });
});

describe("Voz: abrir gera e mostra sozinho", () => {
  const jogadores = [{ ref: "abcdefabcdef", nome: "NickFalso", id_gc: "7000001", tem_audio: false, frases: [] }];
  const base: Rotas = { "replay/vozes": () => ({ ok: true, vozes: [] }),
    "replay/voz_partida": (p) => ({ ok: true, partida: p.partida, jogadores }) };
  const abrirVoz = () => {
    fireEvent.change(screen.getByLabelText("Partida"), { target: { value: "9000001" } });
    fireEvent.click(screen.getByRole("button", { name: "Abrir" }));
  };

  it("gerando: mostra o andamento, o login, e os jogadores quando sai da fila", async () => {
    let n = 0, liberar = false;
    const f = falso({ ...base, "replay/preparar_tudo": () => ({ ok: true, voz: "gerando" }),
      "replay/estado": () => (liberar ? motor() : motor({ atual: andando(++n > 1 ? "Faça o login no navegador" : null) })) });
    com(f.cliente, <TelaVoz intervaloMs={20} />);
    abrirVoz();
    expect(await screen.findByText("Aguardando login no navegador")).toBeTruthy();
    expect(f.de("replay/voz_partida")).toEqual([]);
    liberar = true;
    expect(await screen.findByRole("option", { name: /NickFalso/ })).toBeTruthy();
    expect(f.de("replay/preparar_tudo")).toEqual([{ partida: "9000001", o_que: ["voz"] }]);
  });

  it.each<[string, RegExp]>([["erro", /Não consegui gerar a voz/], ["parada", /foi parada/]])("%s: Tentar de novo com de_novo", async (voz, frase) => {
    const f = falso({ ...base, "replay/preparar_tudo": (p) => ({ ok: true, voz: p.de_novo ? "pronta" : voz }) });
    com(f.cliente, <TelaVoz />);
    abrirVoz();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("option", { name: /NickFalso/ })).toBeTruthy();
  });

  it("demo limpa: não gera sozinha, só no pedido", async () => {
    const f = falso({ ...base, "replay/preparar_tudo": () => ({ ok: true, voz: "limpa" }), "replay/gerar": () => ({ ok: true }) });
    com(f.cliente, <TelaVoz />);
    abrirVoz();
    expect(await screen.findByText("A demo desta partida foi limpa.")).toBeTruthy();
    expect(f.de("replay/gerar")).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Gerar de novo" }));
    await waitFor(() => expect(f.de("replay/gerar")).toEqual([{ partidas: ["9000001"] }]));
  });
});
