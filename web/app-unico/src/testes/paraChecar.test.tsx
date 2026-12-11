import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import ParaChecar from "../toxi/ParaChecar";

afterEach(() => { cleanup(); localStorage.clear(); });
const CHAT = { estado: "lido", mensagens: [{ hora: "12:01", nome: "A", texto: "frase do reportado", reportado: true },
  { hora: "12:02", nome: "B", texto: "frase de outro", reportado: false }] };
const cli = (itens: unknown, chat: unknown = CHAT) => {
  const ler = vi.fn(async (rota: string) => (rota.endsWith("racismo_lista") ? { itens } : rota.endsWith("chat_partida") ? chat : {}));
  return { c: { ler } as unknown as ClienteApi, ler };
};
const item = { numero: "188200", partida: "28442655", reportado: "747026", checado: false, baixada: false };
const chamou = (ler: ReturnType<typeof cli>["ler"], fim: string) => ler.mock.calls.filter(([r]) => String(r).endsWith(fim)).length;

describe("Racismo sem link para checar", () => {
  it("mostra só os não checados, baixa e marca", async () => {
    const { c, ler } = cli([item, { ...item, numero: "188201", partida: "", reportado: "", checado: true }]);
    render(<ParaChecar cliente={c} />);
    expect(await screen.findByText("Report 188200")).toBeTruthy();
    expect(screen.queryByText("Report 188201")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Baixar partida" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_baixar", { numero: "188200" }));
    fireEvent.click(screen.getByRole("button", { name: "Já chequei" }));
    await waitFor(() => expect(ler).toHaveBeenCalledWith("/api/replay/racismo_marcar", { numero: "188200", checado: true }));
  });

  it("Ver chat mostra o que o reportado escreveu dentro do card e dá para ver o chat todo", async () => {
    const { c } = cli([item]);
    render(<ParaChecar cliente={c} />);
    await screen.findByText("Report 188200");
    fireEvent.click(screen.getByRole("button", { name: "Ver chat" }));
    const chat = await screen.findByRole("region", { name: "Chat do report 188200" });
    expect(chat.textContent).toContain("frase do reportado");
    expect(chat.textContent).not.toContain("frase de outro");
    fireEvent.click(screen.getByRole("button", { name: "Ver o chat todo" }));
    expect(chat.textContent).toContain("frase de outro");
  });

  it("chat ainda não lido: pede a leitura; resposta estranha vira aviso", async () => {
    const a = cli([item], { estado: "nada" });
    render(<ParaChecar cliente={a.c} />);
    await screen.findByText("Report 188200");
    fireEvent.click(screen.getByRole("button", { name: "Ver chat" }));
    await waitFor(() => expect(chamou(a.ler, "racismo_chat")).toBe(1));
    expect(screen.getByText("Lendo o chat…")).toBeTruthy();
    cleanup();
    const b = cli([item], { qualquer: "coisa" });
    render(<ParaChecar cliente={b.c} />);
    await screen.findByText("Report 188200");
    fireEvent.click(screen.getByRole("button", { name: "Ver chat" }));
    expect(await screen.findByText("Não consegui ler o chat desta partida.")).toBeTruthy();
    expect(chamou(b.ler, "racismo_chat")).toBe(0);
  });

  it("interruptor: desligado por padrão não baixa; ligado baixa e lê o chat uma vez por report", async () => {
    const off = cli([item]);
    render(<ParaChecar cliente={off.c} />);
    const chave = await screen.findByRole("switch");
    expect(chave.getAttribute("aria-checked")).toBe("false");
    await new Promise((r) => setTimeout(r, 20));
    expect(chamou(off.ler, "racismo_baixar")).toBe(0);
    fireEvent.click(chave);
    await waitFor(() => expect(chamou(off.ler, "racismo_baixar")).toBe(1));
    expect(localStorage.getItem("toxi.racismo_auto")).toBe("1");
    await new Promise((r) => setTimeout(r, 30));
    expect(chamou(off.ler, "racismo_baixar")).toBe(1);
    expect(await screen.findByRole("region", { name: "Chat do report 188200" })).toBeTruthy();
  });

  it("resposta estranha ou lista vazia não mostra nada", async () => {
    for (const itens of [[], [{ ...item, numero: "abc" }]]) {
      const { c, ler } = cli(itens);
      const { container, unmount } = render(<ParaChecar cliente={c} />);
      await waitFor(() => expect(ler).toHaveBeenCalled());
      await new Promise((r) => setTimeout(r, 10));
      expect(container.textContent).toBe("");
      unmount();
    }
  });
});
