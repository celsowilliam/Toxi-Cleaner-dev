import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaGarga from "../config/TelaGarga";
import TelaRegistros from "../punir/TelaRegistros";

// Servidor falso no formato de app_unico/CONTRATO_PUNIR.md (registros e log). Só dados inventados.
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

const linha = (id: string, extra: P = {}) => ({ id, tipo: "Toxicidade", status: "Punida", data: "01/01/2026 10:00:00", nivel: "3 (30 dias)",
  prova: "https://exemplo.invalid/p", perfil: `https://beta.gamersclub.com.br/player/${id}`, ...extra });
const dados = (extra: P = {}) => ({
  incertas: [], admin_id: "123", placar: { smurfs: 3, principais: 1, corrigido: false }, planilhas: ["Alfa", "Beta"], planilha: "Beta", lido_em: "14:05",
  smurf: { total_links: 40, links: [linha("100001", { tipo: "Smurf", prova: "" })], sessao: [] },
  toxicidade: { total_links: 1, links: [linha("100002")], sessao: [linha("100002")],
    resumo: { punidos: 2, banidos: 1, alertas: 4, por_nivel: { "1": 1, "2": 1, "3": 0, "4": 0, "5": 0, ban: 1, sem: 0 } } },
  ...extra,
});

function abrir(el: JSX.Element, rotas: Rotas = {}) {
  const r: Rotas = { "punir/registros": () => dados(), "punir/log": () => ({ texto: "linha um\nlinha dois", existe: true }),
    "replay/abrir_perfil": () => ({ ok: true }), ...rotas };
  const chamadas: [string, P][] = [];
  const agir = vi.fn();
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, params]);
      return r[nome](params);
    }),
    agir,
  } as unknown as ClienteApi;
  const tela = render(<ClienteContexto.Provider value={cliente}>{el}</ClienteContexto.Provider>);
  return { chamadas, agir, ...tela };
}
const aba = (nome: string) => fireEvent.click(screen.getByRole("tab", { name: nome }));
const botao = (nome: string) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };
const escrever = vi.fn(async (_t: string) => {});

beforeEach(() => { localStorage.clear(); escrever.mockClear(); Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: escrever } }); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Punir > Registros (F1, F7)", () => {
  const CASO = "c_" + "a".repeat(24);
  const escrita = (p: P, foto: P, extra: P = {}) => ({ caso: CASO, tipo: p.acao === "placar" ? "garga.placar" : "garga.planilha",
    decisao: "aplicar", letras: ["A"], foto, ...extra });
  const rascunhos: Rotas = { "punir/rascunho_escrita": (p) => escrita(p, p.acao === "placar" ? { atual: 3, novo: p.smurfs }
    : { planilha: p.planilha, total: 3, ja_enviado: null }) };

  it("abrir só lê; corrigir e enviar mostram o que mudaria, com confirmar desligado", async () => {
    const f = abrir(<TelaRegistros />, rascunhos);
    const placar = await screen.findByRole("region", { name: "Smurf: Placar do dia" });
    expect([...placar.querySelectorAll(".kpi")].map((k) => k.textContent)).toEqual(["Smurfs banidas3", "Principais punidas1"]);
    expect(f.chamadas).toEqual([["punir/registros", {}]]);
    expect(botao("Atualizar com a nuvem").disabled).toBe(true);
    expect(botao("Corrigir número").disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Número certo de smurfs"), { target: { value: "5" } });
    fireEvent.click(botao("Corrigir número"));
    const s = await screen.findByRole("region", { name: "O que vai mudar" });
    expect(s.textContent).toContain("Smurfs de hoje: de 3 para 5.");
    expect(botao("Confirmar").disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Planilha"), { target: { value: "Alfa" } });
    expect(screen.queryByRole("region", { name: "O que vai mudar" })).toBeNull();      // mudou: a simulação anterior sai
    fireEvent.click(botao("Enviar"));
    expect((await screen.findByRole("region", { name: "O que vai mudar" })).textContent).toContain("enviar o total de 3. Ainda não foi enviado hoje.");
    expect(f.chamadas.slice(1)).toEqual([["punir/rascunho_escrita", { acao: "placar", admin_id: "123", smurfs: 5 }],
      ["punir/rascunho_escrita", { acao: "planilha", admin_id: "123", planilha: "Alfa" }]]);
    expect(f.agir).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
  });

  it.each(["", "-1", "1.5", "100001", "abc"])("número %j não é pedido", async (v) => {
    abrir(<TelaRegistros />, rascunhos);
    fireEvent.change(await screen.findByLabelText("Número certo de smurfs"), { target: { value: v } });
    expect(botao("Corrigir número").disabled).toBe(true);
  });

  it("sem ID de admin salvo, corrigir e enviar ficam desligados", async () => {
    abrir(<TelaRegistros />, { "punir/registros": () => dados({ admin_id: "", placar: null }) });
    fireEvent.change(await screen.findByLabelText("Número certo de smurfs"), { target: { value: "5" } });
    expect(botao("Corrigir número").disabled && botao("Enviar").disabled).toBe(true);
  });

  it.each<[string, (p: P) => unknown, RegExp]>([
    ["nada para enviar", erro(409, "nada_para_enviar"), /nada para enviar/],
    ["outra planilha", (p) => escrita(p, { planilha: "Outra", total: 3, ja_enviado: null }), /Erro de leitura/],
    ["outro tipo", (p) => escrita(p, { planilha: p.planilha, total: 3, ja_enviado: null }, { tipo: "garga.punir" }), /Erro de leitura/],
  ])("%s: erro, sem simulação", async (_n, resposta, frase) => {
    abrir(<TelaRegistros />, { "punir/rascunho_escrita": resposta });
    await screen.findByLabelText("Planilha");
    fireEvent.click(botao("Enviar"));
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByRole("region", { name: "O que vai mudar" })).toBeNull();
  });

  it("links e sessão por grupo; abre o perfil pelo app, copia o resto e não há link na tela", async () => {
    const f = abrir(<TelaRegistros />);
    await screen.findByRole("tab", { name: "Placar do dia" });
    aba("Sessão");
    expect(screen.getByText("Nada registrado desde que o app abriu.")).toBeTruthy();
    aba("Links");
    expect(screen.getByText("Mostrando os 1 mais novos de 40.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Copiar a prova/ })).toBeNull();
    aba("Toxicidade"); aba("Links");
    fireEvent.click(botao("Copiar a prova de 100002"));
    fireEvent.click(botao("Abrir o perfil de 100002"));
    await waitFor(() => expect(f.chamadas[f.chamadas.length - 1]).toEqual(["replay/abrir_perfil", { jogador: "100002" }]));
    expect(escrever.mock.calls.map((c) => c[0])).toEqual(["https://exemplo.invalid/p"]);
    expect(f.container.querySelector("a")).toBeNull();
  });

  it("resumo de toxicidade só com os níveis que tiveram punição", async () => {
    abrir(<TelaRegistros />);
    await screen.findByRole("tab", { name: "Placar do dia" });
    aba("Toxicidade");
    const t = screen.getByRole("table", { name: "Por nível" });
    expect(within(t).getAllByRole("row").slice(1).map((l) => l.textContent)).toEqual(["Cartão 11", "Cartão 21", "Ban1"]);
  });

  const incerta = { id: 9, tipo: "smurf.punir", modalidade: "smurf", dia: "30/11/2026", letras: ["A", "L"], desde: "30/11 14:05" };

  it("punição sem confirmação aparece com 'confira no site', sem botão de resolver", async () => {
    abrir(<TelaRegistros />, { "punir/registros": () => dados({ incertas: [incerta] }) });
    const s = await screen.findByRole("region", { name: "Punições sem confirmação" });
    expect(s.textContent).toContain("confira no site");
    expect(within(s).getAllByRole("row").slice(1).map((l) => l.textContent)).toEqual(["Smurf e punir a principal30/11/2026A, L30/11 14:05"]);
    expect(within(s).queryByRole("button")).toBeNull();
  });

  it("registro ilegível (null) avisa; nunca vira 'nenhuma incerta'", async () => {
    abrir(<TelaRegistros />, { "punir/registros": () => dados({ incertas: null }) });
    expect((await screen.findByRole("alert")).textContent).toMatch(/Não consegui ler o registro de ações.*Confira no site/);
    expect(screen.getByRole("region", { name: "Smurf: Placar do dia" })).toBeTruthy();
  });

  it.each<[string, unknown]>([["campo ausente", undefined], ["conta na letra", [{ ...incerta, letras: ["76561190000000001"] }]],
    ["dia estranho", [{ ...incerta, dia: "hoje" }]]])("incertas com %s é erro", async (_n, incertas) => {
    abrir(<TelaRegistros />, { "punir/registros": () => dados({ incertas }) });
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
  });

  it("sem ID de admin não mostra zero", async () => {
    abrir(<TelaRegistros />, { "punir/registros": () => dados({ placar: null }) });
    expect(await screen.findByText(/Sem ID de admin salvo/)).toBeTruthy();
    expect(document.querySelector(".kpi")).toBeNull();
  });

  it.each<[string, () => unknown, RegExp]>([
    ["503", erro(503, "nao_consegui_ler"), /Não consegui ler os registros/],
    ["sem o placar", () => dados({ placar: {} }), /Erro de leitura/],
    ["prova que não é link", () => dados({ smurf: { total_links: 1, links: [linha("1", { prova: "javascript:x" })], sessao: [] } }), /Erro de leitura/],
    ["sem a toxicidade", () => dados({ toxicidade: null }), /Erro de leitura/],
  ])("%s: erro, nunca zero nem lista vazia", async (_n, resposta, frase) => {
    abrir(<TelaRegistros />, { "punir/registros": resposta });
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(document.querySelector(".kpi")).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("Configurações > Garga (F8)", () => {
  it("mostra e copia o log; o que escreve está desligado", async () => {
    const f = abrir(<TelaGarga />);
    expect(await screen.findByText(/linha um/)).toBeTruthy();
    fireEvent.click(botao("Copiar o log"));
    expect(escrever.mock.calls[0][0]).toBe("linha um\nlinha dois");
    for (const n of ["Abrir a pasta dos logs", "Salvar o código"]) expect(botao(n).disabled).toBe(true);
    expect((screen.getByRole("checkbox", { name: "Modo fantasma ao abrir" }) as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByLabelText("Código da equipe") as HTMLInputElement).disabled).toBe(true);
    expect(f.chamadas).toEqual([["punir/log", { linhas: 200 }]]);
  });

  it.each<[string, () => unknown, RegExp]>([
    ["sem log", () => ({ texto: "", existe: false }), /Ainda não há log/],
    ["erro", erro(503, "nao_consegui_ler"), /Não consegui ler os registros/],
  ])("%s", async (_n, log, frase) => {
    abrir(<TelaGarga />, { "punir/log": log });
    expect(await screen.findByText(frase)).toBeTruthy();
  });
});
