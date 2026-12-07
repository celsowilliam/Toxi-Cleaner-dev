/// <reference types="vite/client" />
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { AcaoIndisponivel, ErroApi, SemSessao, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TELAS } from "../Pagina";
import TelaIncertas from "../punir/TelaIncertas";

// Servidor falso no formato de app_unico/secoes/acoes_pendentes. Só dados inventados.
const p1 = { id: 1, tipo: "toxi.punir", numero: "9100001", letras: ["A", "C"], desde: "28/11 14:05" };
const p2 = { id: 2, tipo: "smurf.punir", numero: "", letras: [] as string[], desde: "29/11 09:00" };

function falso(resposta: () => unknown = () => ({ pendentes: [p1, p2] })) {
  const chamadas: [string, unknown][] = [];
  const agir = vi.fn(async () => { throw new Error("nada de ação"); });
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: unknown) => { chamadas.push([rota, params]); return resposta(); }) as ClienteApi["ler"],
    agir: agir as unknown as ClienteApi["agir"],
  };
  return { cliente, chamadas, agir };
}
const abrir = (c: ClienteApi) => render(<ClienteContexto.Provider value={c}><TelaIncertas /></ClienteContexto.Provider>);

beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Punir > Ações incertas", () => {
  it("Ctrl+K leva à tela, que só lê a lista", async () => {
    const f = falso();
    window.location.hash = "#/toxi/rp/jogador";            // a tela de partida só lê o estado do RP
    render(<App cliente={f.cliente} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "ações incertas" } });
    fireEvent.keyDown(campo, { key: "Enter" });
    expect(await screen.findByText("9100001")).toBeTruthy();
    expect(TELAS["punir/incertas"]).toBe(TelaIncertas);
    expect(window.location.hash).toBe("#/punir/incertas");
    expect(f.chamadas.filter(([r]) => !String(r).includes("devolver_rp"))).toEqual([["/api/acoes_pendentes/lista", {}]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("mostra report, letras, tipo e hora, nunca o id, e nunca em branco", async () => {
    abrir(falso().cliente);
    await screen.findByText("9100001");
    const linhas = screen.getAllByRole("row").slice(1).map((l) => [...l.querySelectorAll("td")].slice(0, 4).map((c) => c.textContent));
    expect(linhas).toEqual([
      ["9100001", "A, C", "Punir (Toxi)", "28/11 14:05"],
      ["Sem número", "Não registradas", "Punir (Smurf)", "29/11 09:00"],
    ]);
  });

  it("a letra R aparece como Denunciante, junto das letras e sozinha", async () => {
    abrir(falso(() => ({ pendentes: [{ ...p1, letras: ["A", "R"] }, { ...p2, letras: ["R"] }] })).cliente);
    await screen.findByText("9100001");
    expect(screen.getAllByRole("row").slice(1).map((l) => l.querySelectorAll("td")[1].textContent))
      .toEqual(["A, Denunciante", "Denunciante"]);
  });

  type Opcoes = { preparar?: (p: Record<string, unknown>) => unknown; confirmar?: () => unknown };
  function resolvendo(o: Opcoes = {}) {
    const chamadas: [string, Record<string, unknown>][] = [];
    const pendentes = [{ id: 7, tipo: "toxi.punir", numero: "9100001", letras: ["A"], desde: "30/11 10:00" }];
    const agir = vi.fn(async () => (o.confirmar ?? (() => ({ executada: true, estado: "feito" })))());
    const cliente = {
      abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir,
      ler: vi.fn(async (rota: string, p: Record<string, unknown> = {}) => {
        chamadas.push([rota, p]);
        if (rota === "/api/acoes_pendentes/lista") return { pendentes };
        return (o.preparar ?? (() => ({ token: "t", expira_em: 1, resumo: { id: p.id, decisao: p.decisao } })))(p);
      }),
    } as unknown as ClienteApi;
    abrir(cliente);
    return { chamadas, agir, de: (r: string) => chamadas.filter(([x]) => x === r).map(([, p]) => p) };
  }
  const resolver = async (rotulo = "Foi aplicada") => fireEvent.click(await screen.findByRole("button", { name: `${rotulo}: 9100001, 30/11 10:00` }));
  const marcar = async () => fireEvent.click(await screen.findByRole("checkbox", { name: "Entendo que não pode ser desfeita" }));
  const botaoConfirmar = () => screen.queryByRole("button", { name: "Confirmar" }) as HTMLButtonElement | null;

  it.each<[string, string, string]>([["Foi aplicada", "aplicada", "feito"], ["Não foi aplicada", "nao_aplicada", "falhou"]])(
    "%s: prepara, só confirma depois de marcar e relê a lista", async (rotulo, decisao, estado) => {
      const f = resolvendo({ confirmar: () => ({ executada: true, estado }) });
      await resolver(rotulo);
      await screen.findByRole("group", { name: "Confirmar a resolução" });
      expect(f.de("/api/acao/preparar")).toEqual([{ tipo: "registro.resolver", id: 7, decisao }]);
      expect(botaoConfirmar()!.disabled).toBe(true);
      fireEvent.click(botaoConfirmar()!);
      expect(f.agir).not.toHaveBeenCalled();
      await marcar();
      fireEvent.click(botaoConfirmar()!);
      expect(await screen.findByText(`Resolvida como "${rotulo}".`)).toBeTruthy();
      expect(f.agir.mock.calls).toEqual([["/api/acao/confirmar",
        { tipo: "registro.resolver", id: 7, decisao, confirmacao: "Entendo que não pode ser desfeita" }, "t"]]);
      await waitFor(() => expect(f.de("/api/acoes_pendentes/lista")).toHaveLength(2));
    });

  it.each<[string, (p: Record<string, unknown>) => unknown, RegExp]>([
    ["outro id", (p) => ({ token: "t", expira_em: 1, resumo: { id: 9, decisao: p.decisao } }), /Erro de leitura/],
    ["outra decisão", (p) => ({ token: "t", expira_em: 1, resumo: { id: p.id, decisao: "nao_aplicada" } }), /Erro de leitura/],
    ["já resolvida", () => { throw new ErroApi(409, "nao_esta_incerta"); }, /já não está incerta/],
    ["501", () => { throw new AcaoIndisponivel(); }, /indisponível neste PC: nada mudou/],
  ])("preparar com %s: nada a confirmar", async (_n, preparar, frase) => {
    const f = resolvendo({ preparar });
    await resolver();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(botaoConfirmar()).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("confirmação sem o estado esperado não é dada como resolvida", async () => {
    resolvendo({ confirmar: () => ({ executada: true, estado: "falhou" }) });
    await resolver();
    await marcar();
    fireEvent.click(botaoConfirmar()!);
    expect((await screen.findByRole("alert")).textContent).toMatch(/confira a lista antes de repetir/);
    expect(screen.queryByText(/Resolvida como/)).toBeNull();
  });

  it("Cancelar desfaz sem confirmar", async () => {
    const f = resolvendo();
    await resolver();
    fireEvent.click(await screen.findByRole("button", { name: "Cancelar" }));
    expect(botaoConfirmar()).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("vazio é dito em uma linha, sem botão", async () => {
    abrir(falso(() => ({ pendentes: [] })).cliente);
    expect(await screen.findByText("Nenhuma ação incerta.")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it.each([
    [() => { throw new ErroApi(503, "registro_indisponivel"); }, /Não consegui ler o registro/],
    [() => { throw new ErroApi(503, "outro"); }, /Não consegui ler o registro/],
    [() => { throw new ErroApi(500, "erro_interno"); }, /Erro de leitura/],
    [() => { throw new SemSessao(); }, /A sessão terminou/],
    [() => { throw new TypeError("rede"); }, /Não consegui falar com o app/],
  ])("erro é erro, nunca lista vazia", async (resposta, frase) => {
    abrir(falso(resposta).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByText("Nenhuma ação incerta.")).toBeNull();
  });

  const com = (extra: object) => ({ pendentes: [{ ...p1, ...extra }] });
  it.each([
    ["sem a lista", {}],
    ["lista que não é lista", { pendentes: null }],
    ["campo a mais na resposta", { pendentes: [p1], nick: "Jogador Falso" }],
    ["nick no item", com({ nick: "Jogador Falso" })],
    ["steam no item", com({ steam: "76561198000000001" })],
    ["campo a menos", { pendentes: [{ id: 1, tipo: "toxi.punir", numero: "9100001", letras: ["A"] }] }],
    ["campo trocado", { pendentes: [{ id: 1, tipo: "toxi.punir", numero: "9100001", letras: ["A"], nick: "Jogador Falso" }] }],
    ["id que não é inteiro", com({ id: "76561198000000001" })],
    ["tipo desconhecido", com({ tipo: "Jogador Falso" })],
    ["tipo herdado de objeto", com({ tipo: "toString" })],
    ["steam no número", com({ numero: "76561198000000001" })],
    ["nome no número", com({ numero: "Jogador Falso" })],
    ["nome nas letras", com({ letras: ["Jogador Falso"] })],
    ["letra repetida", com({ letras: ["A", "A"] })],
    ["R repetida", com({ letras: ["R", "R"] })],
    ["R fora de ordem", com({ letras: ["R", "A"] })],
    ["letra entre F e R", com({ letras: ["G"] })],
    ["letra depois de R", com({ letras: ["S"] })],
    ["letras que não são lista", com({ letras: "AB" })],
    ["hora estranha", com({ desde: "Jogador Falso" })],
    ["id repetido", { pendentes: [p1, p1] }],
  ])("resposta estranha é erro: %s", async (_nome, resposta) => {
    abrir(falso(() => resposta).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("table")).toBeNull();
    expect(document.body.textContent).not.toMatch(/Jogador Falso|7656119/);
  });

  it("nada vai para o localStorage", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    abrir(falso().cliente);
    await screen.findByText("9100001");
    expect(grava).not.toHaveBeenCalled();
  });

  it("o código da tela não tem HTML cru, armazenamento nem endereço de fora", () => {
    const fontes = import.meta.glob("../punir/TelaIncertas.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    expect(Object.keys(fontes)).toHaveLength(1);
    for (const texto of Object.values(fontes)) {
      expect(texto).not.toMatch(/innerHTML|dangerouslySetInnerHTML|\beval\(|localStorage|sessionStorage|indexedDB|\bfetch\(|https?:\/\//);
    }
  });
});

describe("Ações incertas: tipos novos do registro", () => {
  const abrirCom = (p: Record<string, unknown>) => {
    const cliente = {
      abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir: vi.fn(),
      ler: vi.fn(async () => ({ pendentes: [{ id: 1, tipo: "garga.punir", numero: "", letras: ["A"], desde: "30/11 14:05", ...p }] })),
    } as unknown as ClienteApi;
    render(<ClienteContexto.Provider value={cliente}><TelaIncertas /></ClienteContexto.Provider>);
  };

  it.each<[string, string]>([["garga.placar", "Corrigir número do placar"], ["garga.planilha", "Enviar para a planilha"],
    ["emac.marcar", "Marcar Sim/Não no EMAC"], ["replay.planilha", "Gravar na planilha (Replay)"], ["replay.drive", "Enviar ao Drive (Replay)"],
    ["replay.apagar", "Apagar arquivos (Replay)"]])("%s tem rótulo", async (tipo, rotulo) => {
    abrirCom({ tipo });
    expect(await screen.findByText(rotulo)).toBeTruthy();
  });

  it("punição do Garga com letra além de F não derruba a lista", async () => {
    abrirCom({ letras: ["A", "L"] });
    expect(await screen.findByText("A, L")).toBeTruthy();
  });

  it.each<[string, Record<string, unknown>]>([["Toxi com letra G", { tipo: "toxi.punir", letras: ["G"] }],
    ["Garga com letra M", { letras: ["M"] }], ["tipo desconhecido", { tipo: "outro.tipo" }]])("%s é erro", async (_n, p) => {
    abrirCom(p);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
  });
});
