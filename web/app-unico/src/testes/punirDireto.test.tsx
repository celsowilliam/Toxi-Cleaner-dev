import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import ConfirmarPunir, { ARMAR } from "../punir/ConfirmarPunir";
import type { Rascunho } from "../punir/dados";

// Punir toxicidade em um clique: sem leitura antes; o mesmo clique confere no site e grava. Dados inventados.

const r: Rascunho = {
  caso: "c_" + "d".repeat(24), tipo: "garga.punir", modalidade: "toxicidade", textos: { prova: "https://exemplo.invalid/p" }, avisos: [],
  contas: [{ letra: "A", papel: "jogador", entrada: "100002", acao: "Cartão 2 (10 dias)" }],
} as unknown as Rascunho;
const resumo = (id = "100002") => ({ rascunho: r.caso, modalidade: "toxicidade", nome: "Toxicidade", admin_id: "123", textos: r.textos,
  linhas: [{ letra: "A", papel: "jogador", entrada: "100002", acao: "Cartão 2 (10 dias)", id, nick: "Falso", banido: false }] });

function falso(preparar: () => unknown = () => ({ token: "t", expira_em: 1, resumo: resumo() })) {
  const agir = vi.fn(async () => ({ executada: true, estado: "feito" }));
  const ler = vi.fn(async (rota: string) => {
    if (rota === "/api/acao/preparar") return preparar();
    if (rota === "/api/punir/andamento") return { estado: "feito", caso: r.caso, mensagem: "", alvos: [], alertas: [] };
    return { ultimos: [], demos: [] };
  });
  const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir } as unknown as ClienteApi;
  const preparos = () => ler.mock.calls.filter(([n]) => n === "/api/acao/preparar").length;
  render(<ConfirmarPunir cliente={cliente} r={r} aoEnviar={() => {}} />);
  return { agir, preparos, botao: () => screen.getByRole("button", { name: /Punir ID 100002|Aplicando/ }) as HTMLButtonElement };
}

beforeEach(() => { ARMAR.ms = 0; });
afterEach(cleanup);

describe("Toxicidade em um clique", () => {
  it("botão liberado sem ler o site; um clique (ou dois) grava uma vez", async () => {
    const f = falso();
    expect(f.botao().disabled).toBe(false);
    expect(f.preparos()).toBe(0);
    const b = f.botao();
    fireEvent.click(b);
    fireEvent.click(b);
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
    expect(f.preparos()).toBe(1);
  });

  it("botão recém-aparecido não aceita clique", async () => {
    ARMAR.ms = 10_000;
    const f = falso();
    fireEvent.click(f.botao());
    expect(f.preparos()).toBe(0);
  });

  it.each<[string, () => unknown]>([
    ["o site abriu outra conta", () => ({ token: "t", expira_em: 1, resumo: resumo("999999") })],
    ["conta não lida", () => { throw new ErroApi(409, "conta_nao_lida"); }],
    ["mesma Steam", () => { throw new ErroApi(409, "mesma_steam"); }],
  ])("%s: não grava e diz por quê", async (_n, preparar) => {
    const f = falso(preparar);
    fireEvent.click(f.botao());
    expect((await screen.findByRole("alert")).textContent!.length).toBeGreaterThan(10);
    expect(f.agir).not.toHaveBeenCalled();
    expect(f.botao().disabled).toBe(false);
  });

  it("já recebeu ação há pouco: para sem gravar e só grava no segundo clique", async () => {
    const f = falso(() => ({ token: "t", expira_em: 1, resumo: resumo(), recente: "A conta A já recebeu uma ação agora há pouco." }));
    fireEvent.click(f.botao());
    expect((await screen.findByRole("note")).textContent).toContain("já recebeu");
    expect(f.agir).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /^Punir Falso/ }));
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
  });

  it("sair da tela durante a conferência não grava", async () => {
    let soltar!: () => void;
    const f = falso(() => new Promise((ok) => { soltar = () => ok({ token: "t", expira_em: 1, resumo: resumo() }); }));
    fireEvent.click(f.botao());
    await waitFor(() => expect(f.preparos()).toBe(1));
    cleanup();
    soltar();
    await new Promise((ok) => setTimeout(ok, 20));
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("a mesma conta digitada como link, já enviada, não grava de novo", async () => {
    const link = "https://gamersclub.com.br/player/100002";
    const outro = { ...r, caso: "c_" + "e".repeat(24), contas: [{ ...r.contas[0], entrada: link }] } as Rascunho;
    const agir = vi.fn(async () => ({ executada: true, estado: "feito" }));
    let atual = r;
    const ler = vi.fn(async (rota: string) => rota === "/api/acao/preparar"
      ? { token: "t", expira_em: 1, resumo: { ...resumo(), rascunho: atual.caso, linhas: [{ ...resumo().linhas[0], entrada: atual.contas[0].entrada }] } }
      : rota === "/api/punir/andamento" ? { estado: "feito", caso: atual.caso, mensagem: "", alvos: [], alertas: [] } : { ultimos: [], demos: [] });
    const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir } as unknown as ClienteApi;
    const um = render(<ConfirmarPunir cliente={cliente} r={r} aoEnviar={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Punir ID 100002/ }));
    await waitFor(() => expect(agir).toHaveBeenCalledTimes(1));
    um.unmount();
    atual = outro;
    render(<ConfirmarPunir cliente={cliente} r={outro} aoEnviar={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /^Punir ID https/ }));
    await waitFor(() => expect(ler.mock.calls.filter(([x]) => x === "/api/acao/preparar").length).toBe(2));
    await new Promise((ok) => setTimeout(ok, 20));
    expect(agir).toHaveBeenCalledTimes(1);
  });
});
