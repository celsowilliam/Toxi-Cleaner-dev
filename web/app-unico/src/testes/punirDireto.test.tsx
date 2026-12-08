import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import ConfirmarPunir, { ARMAR, NickEsperado } from "../punir/ConfirmarPunir";
import type { Rascunho } from "../punir/dados";
import { ESPERA_NICK, useNicks } from "../punir/nicks";

// Punir toxicidade em um clique: sem leitura antes; o mesmo clique confere no site e grava. Dados inventados.

const r: Rascunho = {
  caso: "c_" + "d".repeat(24), tipo: "garga.punir", modalidade: "toxicidade", textos: { prova: "https://exemplo.invalid/p" }, avisos: [],
  contas: [{ letra: "A", papel: "jogador", entrada: "100002", acao: "Cartão 2 (10 dias)" }],
} as unknown as Rascunho;
const resumo = (id = "100002") => ({ rascunho: r.caso, modalidade: "toxicidade", nome: "Toxicidade", admin_id: "123", textos: r.textos,
  linhas: [{ letra: "A", papel: "jogador", entrada: "100002", acao: "Cartão 2 (10 dias)", id, nick: "Falso", banido: false }] });

function falso(preparar: () => unknown = () => ({ token: "t", expira_em: 1, resumo: resumo() }), nick: () => unknown = lido) {
  const agir = vi.fn(async () => ({ executada: true, estado: "feito" }));
  const ler = vi.fn(async (rota: string) => {
    if (rota === "/api/punir/nick") return nick();
    if (rota === "/api/acao/preparar") return preparar();
    if (rota === "/api/punir/andamento") return { estado: "feito", caso: r.caso, mensagem: "", alvos: [], alertas: [] };
    return { ultimos: [], demos: [] };
  });
  const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir } as unknown as ClienteApi;
  const preparos = () => ler.mock.calls.filter(([n]) => n === "/api/acao/preparar").length;
  render(<ConfirmarPunir cliente={cliente} r={r} aoEnviar={() => {}} />);
  return { agir, preparos, botao: () => screen.getByRole("button", { name: /Punir (ID 100002|Falso)|Aplicando/ }) as HTMLButtonElement,
    pronto: () => liberado(/Punir Falso/) };
}

beforeEach(() => { ARMAR.ms = 0; ESPERA_NICK.ms = 0; });
const lido = () => ({ entrada: "100002", id: "100002", nick: "Falso" });
const liberado = async (nome: RegExp) => {
  const b = await screen.findByRole("button", { name: nome }) as HTMLButtonElement;
  await waitFor(() => expect(b.disabled).toBe(false));
  return b;
};
afterEach(cleanup);

describe("Toxicidade em um clique", () => {
  it("o botão só libera com o nick; um clique (ou dois) grava uma vez", async () => {
    const f = falso();
    expect(f.botao().disabled).toBe(true);
    expect(screen.queryByText(/Conferindo/)).toBeNull();
    const b = await f.pronto();
    expect(f.preparos()).toBe(0);
    fireEvent.click(b);
    fireEvent.click(b);
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
    expect(f.preparos()).toBe(1);
  });

  it("botão recém-aparecido não aceita clique", async () => {
    ARMAR.ms = 10_000;
    const f = falso();
    fireEvent.click(await f.pronto());
    expect(f.preparos()).toBe(0);
  });

  it.each<[string, () => unknown]>([
    ["o site abriu outra conta", () => ({ token: "t", expira_em: 1, resumo: resumo("999999") })],
    ["conta não lida", () => { throw new ErroApi(409, "conta_nao_lida"); }],
    ["mesma Steam", () => { throw new ErroApi(409, "mesma_steam"); }],
  ])("%s: não grava e diz por quê", async (_n, preparar) => {
    const f = falso(preparar);
    fireEvent.click(await f.pronto());
    expect((await screen.findByRole("alert")).textContent!.length).toBeGreaterThan(10);
    expect(f.agir).not.toHaveBeenCalled();
    expect(f.botao().disabled).toBe(false);
  });

  it("já recebeu ação há pouco: para sem gravar e só grava no segundo clique", async () => {
    const f = falso(() => ({ token: "t", expira_em: 1, resumo: resumo(), recente: "A conta A já recebeu uma ação agora há pouco." }));
    fireEvent.click(await f.pronto());
    expect((await screen.findByRole("note")).textContent).toContain("já recebeu");
    expect(f.agir).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /^Punir Falso/ }));
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
  });

  it("sair da tela durante a conferência não grava", async () => {
    let soltar!: () => void;
    const f = falso(() => new Promise((ok) => { soltar = () => ok({ token: "t", expira_em: 1, resumo: resumo() }); }));
    fireEvent.click(await f.pronto());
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
    const ler = vi.fn(async (rota: string) => rota === "/api/punir/nick" ? { entrada: atual.contas[0].entrada, id: "100002", nick: "Falso" }
      : rota === "/api/acao/preparar"
      ? { token: "t", expira_em: 1, resumo: { ...resumo(), rascunho: atual.caso, linhas: [{ ...resumo().linhas[0], entrada: atual.contas[0].entrada }] } }
      : rota === "/api/punir/andamento" ? { estado: "feito", caso: atual.caso, mensagem: "", alvos: [], alertas: [] } : { ultimos: [], demos: [] });
    const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir } as unknown as ClienteApi;
    const um = render(<ConfirmarPunir cliente={cliente} r={r} aoEnviar={() => {}} />);
    fireEvent.click(await liberado(/Punir Falso/));
    await waitFor(() => expect(agir).toHaveBeenCalledTimes(1));
    um.unmount();
    atual = outro;
    render(<ConfirmarPunir cliente={cliente} r={outro} aoEnviar={() => {}} />);
    fireEvent.click(await liberado(/Punir Falso/));
    await waitFor(() => expect(ler.mock.calls.filter(([x]) => x === "/api/acao/preparar").length).toBe(2));
    await new Promise((ok) => setTimeout(ok, 20));
    expect(agir).toHaveBeenCalledTimes(1);
  });

  it("nick que não foi lido: o botão libera só com o ID e o envio grava", async () => {
    const f = falso(undefined, () => { throw new ErroApi(503, "leitura_indisponivel"); });
    expect((await screen.findByRole("note")).textContent).toContain("Não consegui ler o nick");
    fireEvent.click(await liberado(/Punir ID 100002/));
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
  });

  it("outra conta no envio (nick diferente do mostrado): não grava", async () => {
    const f = falso(() => ({ token: "t", expira_em: 1, resumo: { ...resumo(), linhas: [{ ...resumo().linhas[0], nick: "Outro" }] } }));
    fireEvent.click(await f.pronto());
    expect((await screen.findByRole("alert")).textContent).toContain("não é a do nick mostrado");
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("mudou o ID: o nick do anterior não aparece no novo", async () => {
    const cliente = { ler: vi.fn(async (_r: string, p: { conta: string }) => ({ entrada: p.conta, id: p.conta, nick: `n${p.conta}` })) } as unknown as ClienteApi;
    const Ver = ({ conta }: { conta: string }) => <p>{useNicks(cliente, [conta]).de(conta).nick ?? "-"}</p>;
    const t = render(<Ver conta="111" />);
    await screen.findByText("n111");
    t.rerender(<Ver conta="222" />);
    expect(screen.queryByText("n111")).toBeNull();
    await screen.findByText("n222");
  });

  it.each([["Falso", 1], ["Outro Nick", 0]])("pelo report (nick esperado %s): não lê o nick ao abrir e só grava se bater", async (nome, vezes) => {
    const agir = vi.fn(async () => ({ executada: true, estado: "feito" }));
    const ler = vi.fn(async (rota: string) => rota === "/api/acao/preparar" ? { token: "t", expira_em: 1, resumo: resumo() }
      : rota === "/api/punir/andamento" ? { estado: "feito", caso: r.caso, mensagem: "", alvos: [], alertas: [] } : { ultimos: [], demos: [] });
    const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir } as unknown as ClienteApi;
    render(<NickEsperado.Provider value={{ "100002": nome as string }}><ConfirmarPunir cliente={cliente} r={r} aoEnviar={() => {}} /></NickEsperado.Provider>);
    await new Promise((ok) => setTimeout(ok, 20));
    expect(ler).not.toHaveBeenCalled();
    fireEvent.click(await liberado(new RegExp(`Punir ${nome}`)));
    if (vezes) await waitFor(() => expect(agir).toHaveBeenCalledTimes(1));
    else {
      expect((await screen.findByRole("status")).textContent).toContain("Nick mudou: Outro Nick agora é Falso (ID 100002)");
      expect(agir).not.toHaveBeenCalled();
      fireEvent.click(await liberado(/Aplicar mesmo assim em Falso/));
      await waitFor(() => expect(agir).toHaveBeenCalledTimes(1));
    }
  });

  it("o nick lido mudou de novo entre os cliques: pede de novo; ID diferente continua recusado", async () => {
    let lido = { nick: "Um", id: "100002" };
    const agir = vi.fn(async () => ({ executada: true, estado: "feito" }));
    const ler = vi.fn(async () => ({ token: "t", expira_em: 1, resumo: { ...resumo(), linhas: [{ ...resumo().linhas[0], ...lido }] } }));
    const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir } as unknown as ClienteApi;
    render(<NickEsperado.Provider value={{ "100002": "Antigo" }}><ConfirmarPunir cliente={cliente} r={r} aoEnviar={() => {}} /></NickEsperado.Provider>);
    fireEvent.click(await liberado(/Punir Antigo/));
    await liberado(/mesmo assim em Um/);
    lido = { nick: "Dois", id: "100002" };
    fireEvent.click(await liberado(/mesmo assim em Um/));
    await liberado(/mesmo assim em Dois/);
    lido = { nick: "Dois", id: "999999" };
    fireEvent.click(await liberado(/mesmo assim em Dois/));
    await screen.findByRole("alert");
    expect(agir).not.toHaveBeenCalled();
  });
});
