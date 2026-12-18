import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import AvisoAtualizacao from "../inicio/AvisoAtualizacao";

afterEach(cleanup);
const cli = (resp: unknown) => {
  const ler = vi.fn(async (rota: string) => (rota.endsWith("/atualizar") ? { automatico: true } : resp));
  return { cliente: { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir: vi.fn() } as unknown as ClienteApi, ler };
};

describe("atualização", () => {
  it("abre o popup com Atualizar e Fechar; fechar deixa o botão no menu", async () => {
    const { cliente } = cli({ nova: true, versao: "13", automatico: true });
    render(<AvisoAtualizacao cliente={cliente} />);
    expect(await screen.findByRole("dialog")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Fechar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Atualizar/ }));
    expect(screen.getByRole("dialog")).toBeTruthy();
  });
  it("Atualizar pede a instalação e mostra o download", async () => {
    const { cliente, ler } = cli({ nova: true, versao: "13", automatico: true });
    render(<AvisoAtualizacao cliente={cliente} />);
    await screen.findByRole("dialog");
    fireEvent.click(screen.getAllByRole("button", { name: /Atualizar/ })[1]);
    expect(await screen.findByText(/Baixando a versão 13/)).toBeTruthy();
    expect(ler).toHaveBeenCalledWith("/api/atualizacao/atualizar", {});
  });
  it("sem versão nova ou resposta estranha: nada na tela", async () => {
    for (const r of [{ nova: false }, { nova: true }, "lixo"]) {
      const { cliente, ler } = cli(r);
      const { container, unmount } = render(<AvisoAtualizacao cliente={cliente} />);
      await vi.waitFor(() => expect(ler).toHaveBeenCalled());
      expect(container.textContent).toBe("");
      unmount();
    }
  });
});
