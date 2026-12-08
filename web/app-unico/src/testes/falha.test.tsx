import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { aoFalhar, criarCliente } from "../api";
import { FalhaCentral } from "../FalhaCentral";

afterEach(cleanup);
const resposta = (status: number, corpo: object) => new Response(JSON.stringify(corpo), { status, headers: { "content-type": "application/json" } });
const cliente = (busca: () => Promise<Response>) => criarCliente({ fetch: busca as unknown as typeof fetch, armazenamento: null,
  local: { hash: "", pathname: "/", search: "" } });
const causa = { o_que: "O site demorou demais", por_que: "GC lenta", fazer: "tente de novo" };

describe("aviso central de falha", () => {
  it("mostra onde, o que, por quê, se gravou e o que fazer", async () => {
    render(<FalhaCentral />);
    await act(() => cliente(async () => resposta(503, { erro: "x", falha: causa })).ler("/api/replay/quadro").catch(() => {}));
    const t = screen.getByRole("region", { name: "O que deu errado" }).textContent;
    for (const parte of ["Onde: App, ao ler os dados", "O site demorou demais", "GC lenta", "nada foi gravado", "tente de novo"]) expect(t).toContain(parte);
  });

  it("é um cartão com detalhes recolhidos, diz de onde vem a fila e fecha", async () => {
    render(<FalhaCentral />);
    await act(() => cliente(async () => resposta(200, { falha: { ...causa, gravou: false } })).ler("/api/replay/estado"));
    const cartao = screen.getByRole("region", { name: "O que deu errado" });
    expect(cartao.className).toBe("falha-cartao");
    expect(cartao.querySelector("details")!.open).toBe(false);
    expect(cartao.textContent).toContain("Fila do Replay GC");
    await act(async () => screen.getByRole("button", { name: "Fechar aviso" }).click());
    expect(screen.queryByRole("region", { name: "O que deu errado" })).toBeNull();
  });

  it("numa ação, nunca jura que não gravou", async () => {
    render(<FalhaCentral />);
    await act(() => cliente(async () => { throw new TypeError("rede"); }).agir("/api/devolver_rp/enviar", {}, "t").catch(() => {}));
    const t = screen.getByRole("region", { name: "O que deu errado" }).textContent;
    expect(t).toContain("Não sei: confira no site");
    expect(t).toContain("ao enviar");
  });

  it("recusa prevista (4xx) não abre o aviso", async () => {
    render(<FalhaCentral />);
    const ouvir = vi.fn();
    await act(() => cliente(async () => resposta(409, { erro: "ja_rodando" })).ler("/api/limpar_toxi/estado").catch(ouvir));
    expect(ouvir).toHaveBeenCalled();
    expect(screen.queryByRole("region", { name: "O que deu errado" })).toBeNull();
  });
});

describe("falha de tarefa em segundo plano (resposta 200)", () => {
  it("avisa uma vez só, e de novo se a tarefa falhar outra vez", async () => {
    const ouvir = vi.fn();
    let corpo: object = { estado: "erro", falha: { ...causa, gravou: false } };
    const c = cliente(async () => resposta(200, corpo));
    const parar = aoFalhar(ouvir);
    await c.ler("/api/smurf/par_estado"); await c.ler("/api/smurf/par_estado");
    expect(ouvir).toHaveBeenCalledTimes(1);
    expect(ouvir.mock.calls[0][0].gravou).toBe(false);
    const falha = corpo;
    corpo = { estado: "lendo" }; await c.ler("/api/smurf/par_estado");
    corpo = falha; await c.ler("/api/smurf/par_estado");
    expect(ouvir).toHaveBeenCalledTimes(2);
    parar();
  });

  it("escrita incerta nunca diz que não gravou", async () => {
    render(<FalhaCentral />);
    await act(() => cliente(async () => resposta(200, { falha: { ...causa, gravou: null } })).ler("/api/punir/andamento"));
    expect(screen.getByRole("region", { name: "O que deu errado" }).textContent).toContain("Não sei: confira no site");
  });
});

describe("na dúvida, não sei se gravou", () => {
  it.each(["/api/config_garga/salvar", "/api/config_garga/equipe_conectar", "/api/replay/veredito", "/api/replay/final",
    "/api/limpar_toxi/estado"])("%s em 5xx ou queda", async (rota) => {
    const ouvir = vi.fn();
    const parar = aoFalhar(ouvir);
    await cliente(async () => resposta(500, { erro: "x", falha: causa })).ler(rota).catch(() => {});
    await cliente(async () => { throw new TypeError("rede"); }).ler(rota).catch(() => {});
    expect(ouvir.mock.calls.map((c) => c[0].gravou)).toEqual([null, null]);
    parar();
  });
});
