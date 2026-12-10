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
    const { c, ler } = cli([{ numero: "188200", partida: "28442655", checado: false, baixada: false }, { numero: "188201", partida: "", checado: true, baixada: false }]);
    render(<ParaChecar cliente={c} />);
    expect(await screen.findByText("Report 188200")).toBeTruthy();
    expect(screen.queryByText("Report 188201")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Baixar partida" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_baixar", { numero: "188200" }));
    fireEvent.click(screen.getByRole("button", { name: "Já chequei" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_marcar", { numero: "188200", checado: true }));
  });

  it("resposta estranha ou lista vazia não mostra nada", async () => {
    for (const itens of [[], [{ numero: "abc", partida: "1", checado: false, baixada: false }]]) {
      const { c, ler } = cli(itens);
      const { container, unmount } = render(<ParaChecar cliente={c} />);
      await waitFor(() => expect(ler).toHaveBeenCalled());
      await new Promise((r) => setTimeout(r, 10));
      expect(container.textContent).toBe("");
      unmount();
    }
  });
});
