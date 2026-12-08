// @ts-nocheck: reaproveita a montagem de confirmar.test.tsx
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { trocar } from "./trocar";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaPunir from "../punir/TelaPunir";
import { ESPERA } from "../punir/Simulacao";
import { ARMAR } from "../punir/ConfirmarPunir";

// F5: confirmar garga.punir (app_unico/caminho_garga.py) e o andamento por conta. Servidor falso, dados inventados.

type P = Record<string, unknown>;
// no alerta os botões dizem 'Enviar alerta'
const CONFIRMAR = /^Enviar alerta a /;
const catalogo = {
  modalidades: [{ id: "alerta", nome: "Alerta", explicacao: "x", tipo: "garga.punir" }],
  niveis: [{ valor: "1", rotulo: "1" }], nivel_ban: "ban", nivel_padrao: "1", motivos: [],
  alertas: [{ chave: "padrao", nome: "Alerta padrão", assunto: "Assunto", texto: "Texto" }], admin_id: "123", max_contas: 12,
};
const contas = [{ letra: "A", papel: "jogador", entrada: "100001", acao: "Enviar a mensagem" },
  { letra: "B", papel: "jogador", entrada: "100002", acao: "Enviar a mensagem" }];
const textos = { assunto: "Assunto" };
const casoDe = (n: number) => "c_" + String(n).repeat(24);
const rascunho = (n: number, extra: P = {}) => ({ caso: casoDe(n), tipo: "garga.punir", modalidade: "alerta", decisao: "aplicar",
  letras: ["A", "B"], contas, textos, avisos: [], validade_s: 1800, ...extra });
const linhas = contas.map((c) => ({ ...c, id: c.entrada, nick: `Falso ${c.letra}`, banido: false }));
const resumo = (caso: string, extra: P = {}) => ({ modalidade: "alerta", nome: "Alerta", rascunho: caso, linhas, textos, avisos: [],
  admin_id: "123", ...extra });
const preparado = (p: P, extra: P = {}) => ({ token: "t-acao", expira_em: 1, resumo: resumo(p.caso as string, extra) });
const andando = (caso: string, estado: string, alvos: P[], alertas: P[] = []) => ({ estado, caso, mensagem: "", alvos, alertas });

type Opcoes = { tipo?: string; contas?: P[]; preparar?: (p: P) => unknown; confirmar?: () => unknown; andamento?: () => unknown };

function abrir(o: Opcoes = {}) {
  const chamadas: [string, P][] = [];
  let n = 0;
  const agir = vi.fn(async () => (o.confirmar ?? (() => ({ executada: true, estado: "feito" })))());
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, p: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (nome === "punir/catalogo") return catalogo;
      if (nome === "punir/rascunho") return rascunho(++n, { ...(o.contas ? { contas: o.contas } : {}), ...(o.tipo ? { tipo: o.tipo } : {}) });
      if (nome === "acao/preparar") return (o.preparar ?? preparado)(p);
      if (nome === "punir/andamento") return (o.andamento ?? (() => andando("", "parado", [])))();
      throw new ErroApi(404, "nao_encontrado");
    }),
    agir,
  } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}><TelaPunir /></ClienteContexto.Provider>);
  return { chamadas, agir, de: (x: string) => chamadas.filter(([r]) => r === x) };
}
const botao = (nome: string | RegExp) => screen.queryByRole("button", { name: nome }) as HTMLButtonElement | null;
async function atePreparar() {
  await screen.findByRole("tablist", { name: "Tipo de punição" });
  trocar(screen.getByLabelText("Tipo de alerta"), "padrao");
  fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100001 100002" } });
}
const confirmar = async () => {
  await screen.findByRole("button", { name: CONFIRMAR });
  fireEvent.click(botao(CONFIRMAR)!);
};

beforeEach(() => { localStorage.clear(); ESPERA.ms = 0; ARMAR.ms = 0; });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Alerta sem pré-conferência", () => {
  it("nada é lido nem enviado antes do clique; um clique envia uma vez; o duplo clique não vale", async () => {
    const f = abrir();
    await atePreparar();
    const b = (await screen.findByRole("button", { name: CONFIRMAR })) as HTMLButtonElement;
    await new Promise((r) => setTimeout(r, 30));
    expect(f.de("acao/preparar")).toEqual([]);
    expect(f.agir).not.toHaveBeenCalled();
    expect(b.disabled).toBe(false);
    fireEvent.click(b, { detail: 2 });
    expect(f.agir).not.toHaveBeenCalled();
    fireEvent.click(b);
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.de("acao/preparar").length).toBe(1);
    expect(f.agir.mock.calls.length).toBe(1);
  });
});
