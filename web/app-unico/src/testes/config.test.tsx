import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaToxi from "../config/TelaToxi";

// Servidor falso no formato de app_unico/secoes/config_toxi.
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

function abrir(rotas: Rotas = {}) {
  const r: Rotas = { ler: () => ({ rp_limite: 100, padrao: 100, teto: 10000 }), salvar: (p) => ({ rp_limite: p.rp_limite }), ...rotas };
  const chamadas: [string, P][] = [];
  const agir = vi.fn();
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/config_toxi/", "");
      chamadas.push([nome, params]);
      return r[nome](params);
    }),
    agir,
  } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}><TelaToxi /></ClienteContexto.Provider>);
  return { chamadas, agir, salvos: () => chamadas.filter(([n]) => n === "salvar").map(([, p]) => p) };
}
const campo = () => screen.getByLabelText("Pontos") as HTMLInputElement;
const salvar = () => screen.getByRole("button", { name: "Salvar" }) as HTMLButtonElement;
const mudar = (v: string) => fireEvent.change(campo(), { target: { value: v } });
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Configurações > ToxiCleaner: limite de pontos (F2)", () => {
  it("mostra o valor deste PC e salva o número digitado", async () => {
    const f = abrir({ ler: () => ({ rp_limite: 250, padrao: 100, teto: 10000 }) });
    await screen.findByText("Valendo agora: 250");
    expect(campo().value).toBe("250");
    expect(salvar().disabled).toBe(true);                       // nada mudou
    mudar(" 300 ");
    fireEvent.click(salvar());
    expect(await screen.findByText("Salvo neste PC.")).toBeTruthy();
    expect(screen.getByText("Valendo agora: 300")).toBeTruthy();
    expect(f.salvos()).toEqual([{ rp_limite: 300 }]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each(["", "0", "10001", "1.5", "-1", "abc", "1e3"])("%j não é salvo", async (v) => {
    const f = abrir();
    await screen.findByLabelText("Pontos");
    mudar(v);
    expect(salvar().disabled).toBe(true);
    fireEvent.submit(campo().closest("form")!);
    expect(f.salvos()).toEqual([]);
  });

  it("dois envios seguidos gravam uma vez só", async () => {
    const f = abrir({ salvar: () => new Promise(() => {}) });
    await screen.findByLabelText("Pontos");
    mudar("200");
    fireEvent.submit(campo().closest("form")!);
    fireEvent.submit(campo().closest("form")!);
    expect(f.salvos()).toHaveLength(1);
  });

  it.each<[string, (p: P) => unknown, RegExp]>([
    ["limite recusado", erro(400, "limite_invalido"), /de 1 a 10000/],
    ["não gravou", erro(503, "nao_consegui_gravar"), /valor anterior continua valendo/],
    ["resposta com outro número", () => ({ rp_limite: 100 }), /Erro de leitura/],
  ])("%s: nunca diz que salvou", async (_n, resposta, frase) => {
    abrir({ salvar: resposta });
    await screen.findByLabelText("Pontos");
    mudar("200");
    fireEvent.click(salvar());
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByText("Salvo neste PC.")).toBeNull();
    expect(screen.getByText("Valendo agora: 100")).toBeTruthy();
  });

  it.each<[string, () => unknown, RegExp]>([
    ["arquivo ilegível", erro(503, "nao_consegui_ler"), /Não consegui ler as preferências/],
    ["valor fora do teto", () => ({ rp_limite: 20000, padrao: 100, teto: 10000 }), /Erro de leitura/],
    ["sem o valor", () => ({ padrao: 100, teto: 10000 }), /Erro de leitura/],
  ])("%s: erro, sem campo para salvar por cima, e dá para tentar de novo", async (_n, ler, frase) => {
    const f = abrir({ ler });
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByLabelText("Pontos")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    await waitFor(() => expect(f.chamadas.filter(([n]) => n === "ler")).toHaveLength(2));
  });
});
