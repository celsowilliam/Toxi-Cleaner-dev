import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import Lote from "../toxi/Lote";

// Limpar em lote (B4/F2): app_unico/secoes/limpar_lote. Servidor falso, dados inventados.
type P = Record<string, unknown>;
const linha = (n: number, extra: P = {}) => ({ caso: "c_" + String(n).repeat(22), numero: `910000${n}`, letras: ["A", "B"], ...extra });
const plano = (p: P, extra: P = {}) => {
  const fila = [linha(1), linha(2), linha(3)].slice(0, (p.quantidade_maxima as number) ?? 3);
  return { quantidade_maxima: p.quantidade_maxima, total: 3, nao_consegui_ler: 1, fila, ...extra };
};

function abrir(resposta: (p: P) => unknown = plano) {
  const ler = vi.fn(async (_rota: string, p: P = {}) => resposta(p));
  const agir = vi.fn();
  render(<Lote cliente={{ ler, agir } as unknown as ClienteApi} />);
  return { ler, agir };
}
const campo = () => screen.getByLabelText("Quantidade máxima") as HTMLInputElement;
const botao = (n: string) => screen.getByRole("button", { name: n }) as HTMLButtonElement;
const mudar = (v: string) => fireEvent.change(campo(), { target: { value: v } });

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Limpar em lote", () => {
  it("abrir não lê nada; Limpar fica desligado antes e depois de ver a fila", async () => {
    const f = abrir();
    expect(f.ler).not.toHaveBeenCalled();
    expect(botao("Limpar").disabled).toBe(true);
    fireEvent.click(botao("Ver a fila"));
    const r = await screen.findByRole("region", { name: "Fila do lote" });
    expect(within(r).getAllByRole("listitem").map((i) => i.textContent)).toEqual(["#9100001 · A, B", "#9100002 · A, B", "#9100003 · A, B"]);
    expect(r.textContent).toContain("1 fora da fila");
    expect(botao("Limpar").disabled).toBe(true);
    fireEvent.click(botao("Limpar"));
    expect(f.ler.mock.calls).toEqual([["/api/limpar_lote/planejar", { quantidade_maxima: null }]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("a quantidade vai como número; mudar o campo apaga a fila mostrada", async () => {
    const f = abrir();
    mudar("2");
    fireEvent.click(botao("Ver a fila"));
    expect((await screen.findByRole("region", { name: "Fila do lote" })).textContent).toContain("2 de 3");
    expect(f.ler.mock.calls[0][1]).toEqual({ quantidade_maxima: 2 });
    mudar("1");
    expect(screen.queryByRole("region", { name: "Fila do lote" })).toBeNull();
  });

  it.each(["0", "1001", "-1", "1.5", "abc"])("quantidade %j nunca vira 'todos'", (v) => {
    const f = abrir();
    mudar(v);
    expect(botao("Ver a fila").disabled).toBe(true);
    fireEvent.submit(campo().closest("form")!);
    expect(f.ler).not.toHaveBeenCalled();
  });

  it.each<[string, (p: P) => unknown]>([
    ["maior que o pedido", (p) => plano(p, { fila: [linha(1), linha(2)] })],
    ["de outra quantidade", (p) => plano(p, { quantidade_maxima: null })],
    ["com campo a mais", (p) => plano(p, { fila: [linha(1, { nick: "Falso" })] })],
    ["com caso estranho", (p) => plano(p, { fila: [linha(1, { caso: "9100001" })] })],
  ])("fila %s é erro, sem lista", async (_n, resposta) => {
    abrir(resposta);
    mudar("1");
    fireEvent.click(botao("Ver a fila"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("region", { name: "Fila do lote" })).toBeNull();
  });

  it("erro do app aparece", async () => {
    abrir(() => { throw new ErroApi(503, "nao_consegui_ler"); });
    fireEvent.click(botao("Ver a fila"));
    expect((await screen.findByRole("alert")).textContent).toBe("Não consegui ler a fila.");
  });
});
