import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaPares from "../smurf/TelaPares";
import { periodoValido } from "../smurf/dados";

// Servidor falso no formato do Garga (app_unico/secoes/smurf/api.py). Steam são falsos (7656119800000000x).
const A = "76561198000000001", B = "76561198000000002", C = "76561198000000003", D = "76561198000000004";

function conta(nick: string, extra: Record<string, unknown> = {}) {
  return { steam: "", emac: { nick, gc_id: "9000001", level: 12, tipo_conta: "Free" }, admin: { banido: false }, falhas: [], lido_em: "10:00:00", ...extra };
}

type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;

function falso(rotas: Partial<Rotas> = {}) {
  const chamadas: [string, Record<string, unknown>][] = [];
  let parAberto: Record<string, unknown> | null = null;
  const base: Rotas = {
    pares_estado: () => ({ estado: "pronto", mensagem: "2 pares no intervalo.", pares: [{ id: 1, steam_a: A, steam_b: B }, { id: 2, steam_a: C, steam_b: D }], vistos: [C, D] }),
    pares_buscar: () => ({ ok: true, iniciado: true }),
    par_abrir: (p) => { parAberto = p; return { ok: true, iniciado: true }; },
    par_estado: () => (parAberto
      ? { estado: "pronto", id: parAberto.id, steams: [parAberto.steam_a, parAberto.steam_b],
          contas: { A: conta("Principal"), B: conta("Smurf", { admin: null, falhas: ["admin"] }) } }
      : { estado: "parado", contas: {} }),
    conta_faixa: () => ({ estado: "pronto", pares: [{ a: "A", b: "B", faixa: "conta", forca: "forte", porque: "Mesmo HWID não genérico.",
      sinais: [{ id: "hwid", rotulo: "HWID", estado: "sim", forca: "forte", porque: "SYSTEM UUID igual." },
               { id: "email", rotulo: "E-mail", estado: "nao_consegui_ler", forca: "nenhum", porque: "O app não lê e-mail." }] }] }),
    jogo_ler: () => ({ ok: true, iniciado: true }),
    jogo_estado: () => ({ estado: "pronto" }),
    jogo_faixa: () => ({ estado: "pronto", pares: [{ a: "A", b: "B", faixa: "jogo", forca: "medio", porque: "Nunca jogaram juntos em 4 meses.",
      sinais: [{ id: "jogaram_juntos", rotulo: "Jogaram juntos", estado: "nao", forca: "nenhum", porque: "" }] }] }),
    voz_faixa: () => ({ estado: "nao_consegui_ler", porque: "Voz chega no passo 2", pares: [] }),
    cancelar: () => ({ ok: true }),
  };
  const todas = { ...base, ...rotas } as Rotas;
  const cliente: ClienteApi = {
    abrirSessao: async () => true,
    temSessao: () => true,
    ler: vi.fn(async (rota: string, params: Record<string, unknown> = {}) => {
      const nome = rota.replace("/api/smurf/", "");
      chamadas.push([nome, params]);
      if (!todas[nome]) throw new ErroApi(404, "nao_encontrado");
      return todas[nome](params);
    }) as ClienteApi["ler"],
    agir: vi.fn(async () => { throw new Error("nenhuma ação nesta tela"); }) as ClienteApi["agir"],
    sair: () => {},
  };
  return { cliente, chamadas };
}

function montar(c: ClienteApi) {
  return render(<ClienteContexto.Provider value={c}><TelaPares intervaloMs={5} /></ClienteContexto.Provider>);
}

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Smurf > Pares (só leitura)", () => {
  it("lista os pares do EMAC e marca os vistos", async () => {
    const { cliente } = falso();
    montar(cliente);
    const lista = await screen.findByRole("listbox", { name: "Pares do EMAC" });
    await waitFor(() => expect(within(lista).getAllByRole("option")).toHaveLength(2));
    const [p1, p2] = within(lista).getAllByRole("option");
    expect(p1.className).not.toContain("visto");
    expect(p2.className).toContain("visto");
  });

  it("abrir um par lê as contas e mostra as 3 faixas com força e porquê", async () => {
    const { cliente, chamadas } = falso();
    montar(cliente);
    fireEvent.click(await screen.findByRole("option", { name: new RegExp(A) }));
    await screen.findByText("Mesmo HWID não genérico.");
    expect(chamadas.find(([n]) => n === "par_abrir")?.[1]).toEqual({ id: 1, steam_a: A, steam_b: B });
    expect(chamadas.find(([n]) => n === "jogo_ler")?.[1]).toEqual({ steams: [A, B] });
    const conta = screen.getByLabelText("Faixa Conta");
    expect(within(conta).getAllByText("Forte").length).toBeGreaterThan(0);
    expect(within(conta).getByText("Não consegui ler")).toBeTruthy();            // e-mail: nunca em branco
    await screen.findByText("Nunca jogaram juntos em 4 meses.");
    expect(within(screen.getByLabelText("Faixa Jogo")).getByText("Médio")).toBeTruthy();
    const voz = screen.getByLabelText("Faixa Voz");
    expect(within(voz).getByText("Não consegui ler")).toBeTruthy();
    expect(within(voz).getByText("Voz chega no passo 2")).toBeTruthy();
  });

  it("bloco não lido aparece como 'Não consegui ler', não em branco", async () => {
    const { cliente } = falso();
    montar(cliente);
    fireEvent.click(await screen.findByRole("option", { name: new RegExp(A) }));
    const b = await screen.findByLabelText("Conta B");
    expect(within(b).getByText("Ban: não consegui ler")).toBeTruthy();
    expect(within(b).getByText(/Não consegui ler: Admin GC/)).toBeTruthy();
  });

  it("sem a marca do par, Punir fica desligado; sem Sim/Não, e nenhuma ação é chamada", async () => {
    const { cliente, chamadas } = falso();
    montar(cliente);
    fireEvent.click(await screen.findByRole("option", { name: new RegExp(A) }));
    await screen.findByText("Mesmo HWID não genérico.");
    const punir = screen.getByRole("button", { name: /Punir/ }) as HTMLButtonElement;
    expect(punir.disabled).toBe(true);
    expect(screen.getByText("Releia o par para punir por aqui.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^(Sim|Não)$/ })).toBeNull();
    expect(cliente.agir).not.toHaveBeenCalled();
    expect(chamadas.some(([n]) => /punir|marcar/.test(n))).toBe(false);
  });

  it("nunca mostra a ficha de outro par (outra leitura assumiu)", async () => {
    const { cliente } = falso({
      par_estado: () => ({ estado: "pronto", id: 2, steams: [C, D], contas: { A: conta("Outro") } }),
    });
    montar(cliente);
    fireEvent.click(await screen.findByRole("option", { name: new RegExp(A) }));
    await new Promise((r) => setTimeout(r, 60));
    expect(screen.queryByText("Outro")).toBeNull();
    expect(screen.getByText(/Lendo as contas/)).toBeTruthy();
  });

  it("faixa que falha ou ainda não existe diz que não leu", async () => {
    const { cliente } = falso({ conta_faixa: undefined, jogo_faixa: () => { throw new Error("rede"); } });
    montar(cliente);
    fireEvent.click(await screen.findByRole("option", { name: new RegExp(A) }));
    await waitFor(() => expect(within(screen.getByLabelText("Faixa Conta")).getByText("Não consegui ler")).toBeTruthy());
    await waitFor(() => expect(within(screen.getByLabelText("Faixa Jogo")).getByText("Não consegui ler")).toBeTruthy());
  });

  it("buscar manda o período e os filtros; período invertido nem sai", async () => {
    const { cliente, chamadas } = falso();
    montar(cliente);
    await screen.findByRole("listbox", { name: "Pares do EMAC" });
    fireEvent.click(screen.getByRole("button", { name: /Buscar pares/ }));
    await waitFor(() => expect(chamadas.some(([n]) => n === "pares_buscar")).toBe(true));
    const p = chamadas.find(([n]) => n === "pares_buscar")![1];
    expect(Object.keys(p).sort()).toEqual(["ate", "desde", "hwid", "ip"]);
    expect(periodoValido("2026-11-20T10:00", "2026-11-19T10:00")).not.toBe("");
    expect(periodoValido("2026-11-19T10:00", "2026-11-20T10:00")).toBe("");
  });

  it("nada de Steam ou ficha vai para o localStorage", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    const { cliente } = falso();
    montar(cliente);
    fireEvent.click(await screen.findByRole("option", { name: new RegExp(A) }));
    await screen.findByText("Mesmo HWID não genérico.");
    expect(grava).not.toHaveBeenCalled();
  });
});
