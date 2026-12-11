import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import AvisoAtualizacao from "../inicio/AvisoAtualizacao";

afterEach(cleanup);
const cli = (resp: unknown) => {
  const ler = vi.fn(async () => resp);
  return { cliente: { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, ler, agir: vi.fn() } as unknown as ClienteApi, ler };
};

describe("aviso de versão nova", () => {
  it("mostra a versão e o botão Baixar abre o link pelo app", async () => {
    const { cliente, ler } = cli({ nova: true, atual: "1.9", versao: "2.0", novidades: ["Coisa nova"] });
    render(<AvisoAtualizacao cliente={cliente} />);
    expect(await screen.findByText(/Versão 2\.0 disponível/)).toBeTruthy();
    expect(screen.getByText("Coisa nova")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Baixar/ }));
    expect(ler).toHaveBeenCalledWith("/api/atualizacao/abrir_download", {});
  });
  it("sem versão nova ou resposta estranha: nada na tela", async () => {
    for (const r of [{ nova: false, atual: "1.9" }, { nova: true }, "lixo"]) {
      const { cliente, ler } = cli(r);
      const { container, unmount } = render(<AvisoAtualizacao cliente={cliente} />);
      await vi.waitFor(() => expect(ler).toHaveBeenCalled());
      expect(container.textContent).toBe("");
      unmount();
    }
  });
  it("Agora não esconde o aviso", async () => {
    const { cliente } = cli({ nova: true, atual: "1.9", versao: "2.0", novidades: [] });
    render(<AvisoAtualizacao cliente={cliente} />);
    fireEvent.click(await screen.findByRole("button", { name: "Agora não" }));
    expect(screen.queryByRole("region", { name: "Versão nova disponível" })).toBeNull();
  });
});
