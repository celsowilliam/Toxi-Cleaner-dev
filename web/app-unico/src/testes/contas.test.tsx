import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { ContaDoTrabalho, TelaAcessos } from "../config/Contas";

afterEach(cleanup);

const estado = (extra = {}) => ({ configurado: true, entrando: false, email: "", erro: "", liberado: false, dono: false, principal: false, bloqueio: false, ...extra });
const pessoa = (email: string, extra = {}) => ({ email, dono: false, principal: false, ativo: true, entrou: false, funcoes: [], ...extra });

function abrir(el: JSX.Element, rotas: Record<string, () => unknown>) {
  const chamadas: [string, unknown][] = [];
  const cliente = { ler: vi.fn(async (r: string, p: unknown) => { const nome = r.replace("/api/conta/", ""); chamadas.push([nome, p]); return rotas[nome](); }), agir: vi.fn() } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}>{el}</ClienteContexto.Provider>);
  return chamadas;
}

describe("Conta do trabalho e Acessos", () => {
  it("entrar pede o login; nada de campo de senha na tela", async () => {
    const chamadas = abrir(<ContaDoTrabalho />, { estado: () => estado(), entrar: () => ({ entrando: true }) });
    fireEvent.click(await screen.findByRole("button", { name: "Entrar com Google" }));
    await waitFor(() => expect(chamadas.map(([n]) => n)).toContain("entrar"));
    expect(document.querySelector("input")).toBeNull();
    expect(screen.getByText(/nada é bloqueado/)).toBeTruthy();
  });

  it("quem não é dono não pede a lista", async () => {
    const chamadas = abrir(<TelaAcessos />, { estado: () => estado({ email: "bia@gamersclub.com.br" }) });
    expect(await screen.findByText("Só o dono vê os acessos.")).toBeTruthy();
    expect(chamadas.map(([n]) => n)).toEqual(["estado"]);
  });

  it("dono vê quem falta, liga função e o limite aparece em frase", async () => {
    const chamadas = abrir(<TelaAcessos />, {
      estado: () => estado({ dono: true, principal: true }), membros: () => ({ membros: [pessoa("bia@gamersclub.com.br")] }),
      permissao: () => { throw new ErroApi(409, "limite_de_tres"); },
    });
    expect(await screen.findByText("Falta")).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "Replay GC: bia@gamersclub.com.br" }));
    expect(await screen.findByText(/já está com 3 pessoas/)).toBeTruthy();
    expect(chamadas).toContainEqual(["permissao", { email: "bia@gamersclub.com.br", funcao: "replay_gc", ligada: true }]);
  });

  it("dono delegado não mexe em outro dono nem dá o poder", async () => {
    abrir(<TelaAcessos />, { estado: () => estado({ dono: true }), membros: () => ({ membros: [pessoa("z@gamersclub.com.br", { dono: true, principal: true }), pessoa("bia@gamersclub.com.br")] }) });
    await screen.findByText("z@gamersclub.com.br");
    const caixa = (n: string) => screen.getByRole("checkbox", { name: n }) as HTMLInputElement;
    expect(caixa("Punir: z@gamersclub.com.br").disabled).toBe(true);
    expect(caixa("Dono: bia@gamersclub.com.br").disabled).toBe(true);
    expect(caixa("Punir: bia@gamersclub.com.br").disabled).toBe(false);
  });
});
