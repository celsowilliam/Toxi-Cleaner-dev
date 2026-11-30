/// <reference types="vite/client" />
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { ErroApi, SemSessao, type ClienteApi } from "../api";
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
    window.location.hash = "#/config/logins";                    // parte de uma tela que não lê nada
    render(<App cliente={f.cliente} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "ações incertas" } });
    fireEvent.keyDown(campo, { key: "Enter" });
    expect(await screen.findByText("9100001")).toBeTruthy();
    expect(TELAS["punir/incertas"]).toBe(TelaIncertas);
    expect(window.location.hash).toBe("#/punir/incertas");
    expect(f.chamadas).toEqual([["/api/acoes_pendentes/lista", {}]]);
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

  it("os botões de resolver estão desligados, com o aviso, e clicar não pede nada", async () => {
    const f = falso();
    abrir(f.cliente);
    await screen.findByText("9100001");
    const botoes = screen.getAllByRole("button") as HTMLButtonElement[];
    expect(botoes.map((b) => b.textContent)).toEqual(["Foi aplicada", "Não foi aplicada", "Foi aplicada", "Não foi aplicada"]);
    for (const b of botoes) { expect(b.disabled).toBe(true); fireEvent.click(b); }
    expect(screen.getByText("Resolver ainda não está ligado; confira no site.")).toBeTruthy();
    expect(f.chamadas).toHaveLength(1);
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

  it("o código da tela não tem ação, clique, HTML cru, armazenamento nem endereço de fora", () => {
    const fontes = import.meta.glob("../punir/TelaIncertas.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    expect(Object.keys(fontes)).toHaveLength(1);
    for (const texto of Object.values(fontes)) {
      expect(texto).not.toMatch(/onClick|\.agir\b|\/api\/acao\/|innerHTML|dangerouslySetInnerHTML|\beval\(|localStorage|sessionStorage|indexedDB|https?:\/\/|\bfetch\(/i);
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
