import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import ParaChecar from "../toxi/ParaChecar";

afterEach(cleanup);
const cli = (itens: unknown) => {
  const ler = vi.fn(async (rota: string) => (rota.endsWith("racismo_lista") ? { itens } : {}));
  return { c: { ler } as unknown as ClienteApi, ler };
};

describe("Racismo sem link para checar", () => {
  it("mostra só os não checados, baixa e marca", async () => {
    const { c, ler } = cli([{ numero: "188200", partida: "28442655", reportado: "747026", checado: false, baixada: false }, { numero: "188201", partida: "", reportado: "", checado: true, baixada: false }]);
    render(<ParaChecar cliente={c} />);
    expect(await screen.findByText("Report 188200")).toBeTruthy();
    expect(screen.queryByText("Report 188201")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Baixar partida" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_baixar", { numero: "188200" }));
    fireEvent.click(screen.getByRole("button", { name: "Ler chat" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_chat", { numero: "188200" }));
    fireEvent.click(screen.getByRole("button", { name: "Já chequei" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_marcar", { numero: "188200", checado: true }));
  });

  it("baixar sozinho só com a opção ligada, uma vez por report", async () => {
    localStorage.clear();
    const item = [{ numero: "188200", partida: "28442655", reportado: "747026", checado: false, baixada: false }];
    const off = cli(item);
    render(<ParaChecar cliente={off.c} />);
    await screen.findByText("Report 188200");
    await new Promise((r) => setTimeout(r, 20));
    expect(off.ler.mock.calls.some(([r]) => String(r).endsWith("racismo_baixar"))).toBe(false);
    cleanup();
    localStorage.setItem("toxi.racismo_auto", "1");
    const on = cli(item);
    render(<ParaChecar cliente={on.c} />);
    await waitFor(() => expect(on.ler.mock.calls.filter(([r]) => String(r).endsWith("racismo_baixar"))).toHaveLength(1));
    await new Promise((r) => setTimeout(r, 30));
    expect(on.ler.mock.calls.filter(([r]) => String(r).endsWith("racismo_baixar"))).toHaveLength(1);
    localStorage.clear();
  });

  it("resposta estranha ou lista vazia não mostra nada", async () => {
    for (const itens of [[], [{ numero: "abc", partida: "1", reportado: "", checado: false, baixada: false }]]) {
      const { c, ler } = cli(itens);
      const { container, unmount } = render(<ParaChecar cliente={c} />);
      await waitFor(() => expect(ler).toHaveBeenCalled());
      await new Promise((r) => setTimeout(r, 10));
      expect(container.textContent).toBe("");
      unmount();
    }
  });
});
