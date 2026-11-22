import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { buscarTelas } from "../Busca";
import { SECOES } from "../secoes";

beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const abrir = () => fireEvent.keyDown(window, { key: "k", ctrlKey: true });

describe("Ctrl+K só navega", () => {
  it("abre com Ctrl+K, acha pelo nome antigo e Enter leva para a tela", () => {
    render(<App />);
    abrir();
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "limpar toxi" } });
    const opcoes = screen.getAllByRole("option");
    expect(opcoes[0].textContent).toContain("Toxicidade do dia");
    fireEvent.keyDown(campo, { key: "Enter" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.location.hash).toBe("#/reports/toxicidade");
    expect(screen.getByRole("heading", { level: 2, name: "Toxicidade do dia" })).toBeTruthy();
  });

  it("setas escolhem e Esc fecha sem ir a lugar nenhum", () => {
    render(<App />);
    abrir();
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "smurf" } });
    fireEvent.keyDown(campo, { key: "ArrowDown" });
    expect(screen.getAllByRole("option")[1].getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(campo, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.location.hash).toBe("");
  });

  it("não grava histórico: reabrir começa vazio e nada vai para o localStorage nem para a API", () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    const rede = vi.spyOn(globalThis, "fetch").mockImplementation(() => Promise.reject(new Error("sem rede")));
    render(<App />);
    abrir();
    fireEvent.change(screen.getByRole("textbox", { name: "Ir para uma tela" }), { target: { value: "semana" } });
    fireEvent.keyDown(screen.getByRole("textbox", { name: "Ir para uma tela" }), { key: "Escape" });
    abrir();
    expect((screen.getByRole("textbox", { name: "Ir para uma tela" }) as HTMLInputElement).value).toBe("");
    expect(grava).not.toHaveBeenCalled();
    expect(rede).not.toHaveBeenCalled();
  });

  it("Steam, ID de caso ou e-mail não viram busca nem resultado", () => {
    render(<App />);
    abrir();
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    for (const v of ["76561198000000001", "187312", "x@exemplo.test", "STEAM_1:0:1000001"]) {
      fireEvent.change(campo, { target: { value: v } });
      expect(screen.queryAllByRole("option")).toHaveLength(0);
      expect(screen.getByText(/A busca só abre telas/)).toBeTruthy();
      fireEvent.keyDown(campo, { key: "Enter" });
      expect(window.location.hash).toBe("");
    }
    expect(buscarTelas("76561198000000001")).toEqual([]);
  });

  it("os resultados são só telas do menu, sem acento importar", () => {
    const ids = new Set(SECOES.flatMap((s) => s.subs.map((x) => `${s.id}/${x.id}`)));
    for (const r of buscarTelas("")) expect(ids.has(`${r.secao.id}/${r.sub.id}`)).toBe(true);
    expect(buscarTelas("historico").some((r) => r.secao.id === "historico")).toBe(true);
    expect(buscarTelas("painel de smurf")[0].sub.titulo).toBe("Pares do EMAC");
  });
});
