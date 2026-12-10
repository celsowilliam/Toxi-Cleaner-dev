import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import Ficha from "../smurf/Ficha";
import type { FotoPar } from "../smurf/dados";

afterEach(cleanup);

const peca = (valor: string, ultimo: string, generico = false) => ({ valor, generico, primeiro: "01/01/2026", ultimo });
const foto: FotoPar = {
  estado: "pronto",
  contas: {
    A: { steam: "1", emac: { nick: "Falso A", hardware: { MOTHERBOARD: [peca("PLACA-X", "05/12/2026 10:00"), peca("Default string", "01/12/2026", true)] } } },
    B: { steam: "2", emac: { nick: "Falso B", hardware: { MOTHERBOARD: [peca("placa-x", "08/12/2026 21:30"), peca("Default string", "02/12/2026", true)] } } },
  },
};

describe("Comparar contas: HWID com o último login", () => {
  it("mostra a data do último login em cada peça e marca só o que não é genérico como em comum", () => {
    render(<Ficha foto={foto} />);
    expect(screen.getByText("último login: 05/12/2026 10:00")).toBeTruthy();
    expect(screen.getByText("último login: 08/12/2026 21:30")).toBeTruthy();
    expect(screen.getAllByText("em comum").length).toBe(2);                 // PLACA-X nas duas contas; o genérico não conta
    expect(screen.getAllByText("(genérico)").length).toBe(2);
  });

  it("peça sem data diz que não tem data; conta sem leitura diz que não consegui ler", () => {
    render(<Ficha foto={{ estado: "pronto", contas: { A: { steam: "1", emac: { hardware: { GPU: [{ valor: "G1", generico: false }] } } }, B: { steam: "2" } } } as FotoPar} />);
    expect(screen.getByText("último login: sem data")).toBeTruthy();
    expect(screen.getAllByText("Não consegui ler").length).toBeGreaterThan(0);
  });

  it("e-mail igual nas duas contas fica marcado em comum; e-mail diferente não", () => {
    const base = (a: string, b: string) => ({ estado: "pronto", contas: { A: { steam: "1", emac: { email: a } }, B: { steam: "2", emac: { email: b } } } }) as FotoPar;
    const { unmount } = render(<Ficha foto={base("x@y.com", "X@Y.com")} />);
    expect(screen.getAllByText("em comum").length).toBe(2);
    unmount();
    render(<Ficha foto={base("x@y.com", "z@y.com")} />);
    expect(screen.queryByText("em comum")).toBeNull();
  });
});
