import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaPunir from "../punir/TelaPunir";

afterEach(cleanup);

const catalogo = (admin = "123") => ({
  modalidades: [["smurf", "Smurf e punir a principal"], ["smurf_sem_punicao", "Smurf sem punir a principal"], ["inversao", "Inverter punição"], ["compartilhamento", "Compartilhamento de conta"], ["toxicidade", "Toxicidade"], ["alerta", "Alerta"]]
    .map(([id, nome]) => ({ id, nome, explicacao: `explica ${id}`, tipo: "x", campos: [], campos_do_par: [] })),
  niveis: [{ valor: "1", rotulo: "1 (leve)" }, { valor: "2", rotulo: "2" }], nivel_padrao: "2", nivel_ban: "ban", motivos: [], alertas: [], max_contas: 12,
  motivos_ban: [{ valor: "9", rotulo: "Smurf" }], motivo_ban_padrao: { smurf: "9", smurf_sem_punicao: "9", inversao: "9", toxicidade: "9" },
  admin_id: admin,
});

async function abrir(aba = "smurf", admin = "123") {
  const ler = vi.fn(async (rota: string) => (rota.endsWith("catalogo") ? catalogo(admin) : { invisivel: false }));
  const cliente = { ler, agir: vi.fn() } as unknown as ClienteApi;
  const { container } = render(<ClienteContexto.Provider value={cliente}><TelaPunir aba={aba} /></ClienteContexto.Provider>);
  await screen.findByRole("form", { name: "Pedido de punição" });
  return container;
}
const titulos = (c: HTMLElement) => [...c.querySelectorAll(".rec-papel > span")].map((h) => h.textContent);
const recolhido = (c: HTMLElement) => c.querySelector("details.punir-opcional") as HTMLDetailsElement;

describe("Punir > Smurf no molde limpo", () => {
  it("mostra as contas ligadas, o recibo e um botão; o opcional vem recolhido e a explicação fica no '?'", async () => {
    const c = await abrir();
    expect(titulos(c)).toEqual(["Conta principal", "Smurfs"]);
    expect(c.querySelectorAll("button[type=submit]")).toHaveLength(0);      // Enter não envia
    expect(c.querySelectorAll("aside button.primario:disabled")).toHaveLength(1);
    expect(recolhido(c).open).toBe(false);
    for (const n of ["Observação da principal", "Seu ID de admin"]) expect(recolhido(c).contains(screen.getByLabelText(n))).toBe(true);
    expect(recolhido(c).contains(screen.getByLabelText("Observação das smurfs"))).toBe(false);
    const ajuda = c.querySelector("details.ajuda") as HTMLDetailsElement;
    expect(ajuda.open).toBe(false);
    expect(ajuda.textContent).toContain("explica smurf");
    expect(ajuda.textContent).toContain("99999");
    expect(screen.queryByText(/Monte o pedido/)).toBeNull();
  });

  it("o risco fica à vista e acompanha a escolha", async () => {
    const c = await abrir();
    const risco = () => c.querySelector("form .semana-aviso")!;
    expect(recolhido(c).contains(risco())).toBe(false);
    expect(risco().textContent).toContain("ban permanente");
    expect(risco().textContent).toContain("recebe cartão: 2");
    fireEvent.click(screen.getByRole("checkbox", { name: /^Principal inativa/ }));
    expect(risco().textContent).toContain("vira alerta");
    fireEvent.click(screen.getByRole("radio", { name: "Inverter punição" }));
    expect(risco().textContent).toContain("DESBANIDA");
    fireEvent.click(screen.getByRole("radio", { name: "Smurf sem punir a principal" }));
    expect(risco().textContent).toContain("só recebe observação");
  });

  it("sem o ID de admin o opcional já vem aberto", async () => {
    expect(recolhido(await abrir("smurf", "")).open).toBe(true);
  });

  it.each<[string, string[], RegExp]>([
    ["compartilhamento", ["Contas que compartilharam"], /Cada conta recebe cartão: 2/],
    ["toxicidade", ["Jogadores e punição"], /Escolha a punição de cada jogador/],
    ["alerta", ["Jogadores que recebem"], /não dá para desfazer/],
  ])("%s no mesmo molde", async (aba, passos, risco) => {
    const c = await abrir(aba);
    expect(titulos(c)).toEqual(passos);
    expect(c.querySelectorAll("button[type=submit]")).toHaveLength(0);      // Enter não envia
    expect(c.querySelectorAll("aside button.primario:disabled")).toHaveLength(1);
    expect(recolhido(c).open).toBe(false);
    expect(recolhido(c).contains(screen.getByLabelText("Seu ID de admin"))).toBe(true);
    expect(c.querySelector("form .semana-aviso")!.textContent).toMatch(risco);
    expect((c.querySelector("details.ajuda") as HTMLDetailsElement).textContent).toContain(`explica ${aba}`);
  });

  it("toxicidade: o aviso conta quem leva ban e quem leva cartão", async () => {
    const c = await abrir("toxicidade");
    fireEvent.click(screen.getByRole("button", { name: "Adicionar jogador" }));
    fireEvent.click(screen.getByLabelText("Punição do jogador 1").querySelector('input[value="ban"]')!);
    fireEvent.click(screen.getByLabelText("Punição do jogador 2").querySelector('input[value="1"]')!);
    expect(c.querySelector("form .semana-aviso")!.textContent).toBe("1 jogador com ban permanente. 1 jogador com cartão.");
  });
});

describe("Punir: o recibo (desenho B)", () => {
  it("cada conta aparece com o seu destino, em etiquetas, e o link vai junto da observação", async () => {
    const c = await abrir();
    const linhas = () => [...c.querySelectorAll(".rec-linhas li")].map((l) => l.textContent);
    expect(linhas()).toEqual(["Preencha as contas."]);
    fireEvent.change(screen.getByLabelText("Conta principal (recebe o cartão)"), { target: { value: "100001" } });
    fireEvent.change(screen.getByLabelText("Smurfs (serão banidas)"), { target: { value: "100002 100003" } });
    expect(linhas()).toEqual(["100001Cartão 2", "100002Ban permanente", "100003Ban permanente"]);
    fireEvent.click(screen.getByRole("button", { name: "Tirar 100002" }));
    expect(linhas()).toEqual(["100001Cartão 2", "100003Ban permanente"]);
  });
});

