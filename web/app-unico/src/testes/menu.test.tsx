import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import App, { lerRota } from "../App";
import { SECOES } from "../secoes";

const ORDEM = ["Início", "Reports", "Partida", "Smurf", "Punir", "Histórico", "Ferramentas", "Configurações", "Clássico"];

beforeEach(() => { window.location.hash = ""; });
afterEach(cleanup);

describe("menu do app único", () => {
  it("tem as 9 seções, nesta ordem", () => {
    render(<App />);
    const menu = screen.getByRole("complementary", { name: "Menu" });
    const itens = within(menu).getAllByRole("link").map((a) => a.textContent);
    expect(itens).toEqual(ORDEM);
    expect(SECOES.map((s) => s.titulo)).toEqual(ORDEM);
  });

  it("clicar numa seção abre a página dela e marca o item atual", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("link", { name: "Smurf" }));
    expect(screen.getByRole("heading", { level: 1, name: "Smurf" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Smurf" }).getAttribute("aria-current")).toBe("page");
    expect(window.location.hash).toBe("#/smurf");
  });

  it("cada seção tem título, o que vai ali e o passo da migração (lista + detalhe)", () => {
    render(<App />);
    for (const s of SECOES) {
      fireEvent.click(screen.getByRole("link", { name: s.titulo }));
      expect(screen.getByRole("heading", { level: 1, name: s.titulo })).toBeTruthy();
      const lista = screen.getByRole("navigation", { name: `Telas de ${s.titulo}` });
      expect(within(lista).getAllByRole("button")).toHaveLength(s.subs.length);
      expect(screen.getByRole("heading", { level: 2, name: s.subs[0].titulo })).toBeTruthy();
      expect(screen.getAllByText(s.subs[0].passo).length).toBeGreaterThan(0);
    }
  });

  it("escolher uma tela na lista mostra o detalhe dela", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("link", { name: "Reports" }));
    fireEvent.click(screen.getByRole("button", { name: /Semana/ }));
    expect(screen.getByRole("heading", { level: 2, name: "Semana" })).toBeTruthy();
    expect(window.location.hash).toBe("#/reports/semana");
  });

  it("rota desconhecida ou com dado estranho cai no Início", () => {
    expect(lerRota("#/smurf/pares")).toEqual({ secao: "smurf", sub: "pares" });
    for (const h of ["", "#/naoexiste", "#/smurf/76561198000000001", "#k=abc", "#/smurf/../x"]) {
      expect(lerRota(h).secao).toBe("inicio");
    }
  });

  it("a página do Punir não tem botão de ação real no passo 0", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("link", { name: "Punir" }));
    expect(screen.queryByRole("button", { name: /punir|banir|confirmar|aplicar/i })).toBeNull();
  });
});
