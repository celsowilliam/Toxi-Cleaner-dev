/// <reference types="vite/client" />
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TELAS } from "../Pagina";
import TelaScanner from "../smurf/TelaComparar";
import { INTERVALO_MS, validar } from "../ferramentas/scanner";

// Servidor falso no formato de app_unico/secoes/ferramentas_scanner/api.py. Só dados inventados.
type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;
const STEAM = "76561190000000001";

const est = (estado: string, extra: Record<string, unknown> = {}) =>
  ({ estado, codigo: "", feitos: 0, total: 2, contas: 0, mensagem: `mensagem de ${estado}`, ...extra });
const conta = (letra: string) => ({ letra, nick: `Nick${letra}`, steam_id: STEAM, gc_id: "7770001", login_steam: "loginfalso",
  criado_em: "01/01/2020", horas_cs: "10", verificado: true, assinante: "Não", ban: null, partidas_meses: [["Jan/26", 3]],
  contas_ligadas: 2, voz: { texto: "1 par", confirmados: 0 } });
const resumo = () => ({ batem: { windows: 1, hardware: 0, pc: 0, voz: 1 },
  ligadas: { grupo: 3, recentes: 2, lidas: 2, pendentes: 1, pendentes_recentes: 1, sugestao: 3, meses: 3 },
  vinculos: [{ a: "A", b: "B", windows: 1, hardware: 0, pcs: 0 }], texto: "texto do resumo" });
const matriz = (filtro: unknown) => filtro === "voz"
  ? { filtro, linhas: [{ parceiro: STEAM, rotulo: "parceiro-falso", no_scan: false, bate: true,
      pares: { A: { score: 0.9, status: "aguardando", hwid: true, ip: false, data: "01/01" } } }] }
  : { filtro, linhas: [{ tipo: "WINDOWS", rotulo: "Windows", valor: `valor-${filtro}`, curto: `CURTO-${filtro}`, bate: true,
      generica: false, contas: 2, celulas: { A: { primeiro: null, ultimo: "2026-01-02T03:04:05", detalhe: "" } } }] };

const padrao = (extra: Rotas = {}): Rotas => ({
  estado: () => est("parado", { mensagem: "" }), iniciar: () => ({ iniciado: true, contas_pedidas: 1 }), limpar: () => ({}),
  trazer_janela: () => ({ pedido: true }), contas: () => ({ contas: [conta("A"), conta("B")] }), maquinas: () => ({ contas: {} }), resumo,
  matriz: (p) => matriz(p.filtro), ...extra,
});
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };

function abrir(rotas: Rotas = padrao()) {
  const chamadas: [string, Record<string, unknown>][] = [];
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: Record<string, unknown> = {}) => {
      if (rota.startsWith("/api/smurf")) return { estado: "parado" };      // a leitura do par tem os testes dela (caso.test)
      const nome = rota.replace("/api/ferramentas_scanner/", "");
      chamadas.push([nome, params]);
      const f = rotas[nome];
      if (!f) throw new ErroApi(404, "nao_encontrado");
      return f(params);
    }) as ClienteApi["ler"],
    agir: vi.fn(async () => { throw new Error("nada de ação"); }) as ClienteApi["agir"],
  };
  const r = render(<ClienteContexto.Provider value={cliente}><TelaScanner /></ClienteContexto.Provider>);
  const nomes = () => chamadas.map((c) => c[0]);
  const quantas = (n: string) => nomes().filter((x) => x === n).length;
  return { ...r, cliente, chamadas, nomes, quantas };
}
const botao = (nome: string) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
const campo = () => screen.getByRole("textbox", { name: /Contas \(uma por linha/ });
const escrever = (t: string) => fireEvent.change(campo(), { target: { value: t } });
const passar = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const clicar = (nome: string) => act(async () => { fireEvent.click(botao(nome)); });
const parado = () => vi.waitFor(() => expect(botao("Comparar").disabled).toBe(false));

afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

describe("Scanner: entrada e rotas", () => {
  it("está no menu e não tem campo de login", async () => {
    expect(TELAS["smurf/comparar"]).toBe(TelaScanner);
    const { container } = abrir();
    await parado();
    expect(container.querySelector('input[type="password"], input[type="email"]')).toBeNull();
    expect((screen.getByRole("checkbox", { name: "Navegador invisível" }) as HTMLInputElement).checked).toBe(true);
  });

  it("valida como o servidor", () => {
    expect(validar(`  ${STEAM} \n\nhttps://exemplo.invalid/player/12345\n123456`, "40", true)).toEqual(
      { entradas: [STEAM, "https://exemplo.invalid/player/12345", "123456"], limite: 40, invisivel: true });
    expect(validar("123456", "0", false)).toMatchObject({ limite: 0, invisivel: false });
    expect(validar(Array(12).fill(STEAM).join("\n"), "0", true)).toMatchObject({ limite: 0 });
    for (const t of ["", " \n ", Array(13).fill(STEAM).join("\n")]) expect(validar(t, "0", true)).toContain("1 a 12");
    expect(validar(`${STEAM} ${"x".repeat(300)}`, "0", true)).toContain("300");
    for (const t of ["abc", "123", "123456789", "é123456"]) expect(validar(t, "0", true)).toContain("não achei");
    for (const l of ["41", "-1", "1.5", "", "a", "1e1"]) expect(validar(STEAM, l, true)).toContain("0 a 40");
  });

  it("entrada inválida não chama a rota; válida manda só entradas, limite e invisivel", async () => {
    const t = abrir();
    await parado();
    escrever("abc");
    await clicar("Comparar");
    expect(screen.getByRole("status", { name: "Aviso" }).textContent).toContain("Linha 1");
    expect(t.quantas("iniciar")).toBe(0);
    escrever(STEAM);
    await clicar("Comparar");
    expect(t.chamadas.find((c) => c[0] === "iniciar")![1]).toEqual({ entradas: [STEAM], limite: 1, invisivel: true });
  });

  it("400 do servidor vira frase legível", async () => {
    const t = abrir(padrao({ iniciar: erro(400, "limite_de_0_a_40") }));
    await parado();
    escrever(STEAM);
    await clicar("Comparar");
    expect(screen.getByRole("status", { name: "Aviso" }).textContent).toBe("O limite é um número inteiro de 0 a 40.");
    expect(t.quantas("iniciar")).toBe(1);
  });

  it("usa só as rotas do Scanner, nunca ação, e nada sugere punir", async () => {
    const t = abrir(padrao({ estado: () => est("pronto") }));
    await screen.findByText("texto do resumo");
    const permitidas = ["iniciar", "estado", "trazer_janela", "limpar", "contas", "matriz", "resumo", "maquinas"];
    expect(t.chamadas.every((c) => permitidas.includes(c[0]))).toBe(true);
    expect(t.cliente.agir).not.toHaveBeenCalled();
    expect(t.container.textContent).not.toMatch(/punir|banir|alertar|marcar/i);
  });
});

describe("Scanner: estado, login e travas", () => {
  for (const estado of ["lendo", "login"]) {
    it(`em ${estado}, Iniciar e Limpar ficam travados`, async () => {
      const t = abrir(padrao({ estado: () => est(estado) }));
      await screen.findByRole("status", { name: "Andamento" });
      expect(botao("Comparar").disabled).toBe(true);
      expect(botao("Limpar").disabled).toBe(true);
      escrever(STEAM);
      await act(async () => { fireEvent.submit(campo().closest("form")!); });
      expect(t.quantas("iniciar")).toBe(0);
    });
  }

  it("sem saber o estado, nada de Iniciar nem Limpar, e dá para perguntar de novo", async () => {
    let n = 0;
    abrir(padrao({ estado: () => { if (!n++) throw new Error("rede"); return est("parado"); } }));
    await screen.findByRole("alert");
    expect(botao("Comparar").disabled).toBe(true);
    expect(botao("Limpar").disabled).toBe(true);
    await clicar("Atualizar estado");
    await parado();
  });

  it("no login mostra só o aviso: a janela vem sozinha, sem botão", async () => {
    vi.useFakeTimers();
    let agora = "lendo";
    const t = abrir(padrao({ estado: () => est(agora) }));
    await passar();
    agora = "login";
    await passar(INTERVALO_MS);
    expect(screen.getByRole("status", { name: "Andamento" }).textContent).toBe("Aguardando login no navegador");
    expect(screen.queryByRole("button", { name: "Trazer janela" })).toBeNull();
    expect(t.quantas("trazer_janela")).toBe(0);
    agora = "lendo";
    await passar(INTERVALO_MS);
    expect(screen.getByRole("status", { name: "Andamento" }).textContent).not.toContain("Aguardando login");
  });

  for (const codigo of ["perfil_em_uso", "navegador_ocupado", "navegador_fechado"]) {
    it(`${codigo}: mostra a mensagem da rota, diz que o perfil pode estar ocupado e não reabre nada`, async () => {
      vi.useFakeTimers();
      const t = abrir(padrao({ estado: () => est("erro", { codigo, mensagem: `frase da rota ${codigo}` }) }));
      await passar();
      const alerta = screen.getByRole("alert");
      expect(alerta.textContent).toContain(`frase da rota ${codigo}`);
      expect(alerta.textContent).toContain("Outro programa pode estar com o PerfilGarga");
      await passar(INTERVALO_MS * 10);
      expect(t.nomes()).toEqual(["estado"]);
    });
  }

  it("outro erro não culpa o Clássico", async () => {
    abrir(padrao({ estado: () => est("erro", { codigo: "erro" }) }));
    expect((await screen.findByRole("alert")).textContent).not.toContain("Clássico");
  });

  it("409 varredura_em_andamento vira aviso, relê o estado e não repete o iniciar", async () => {
    vi.useFakeTimers();
    let n = 0;
    const t = abrir(padrao({ estado: () => est(n++ ? "lendo" : "parado"), iniciar: erro(409, "varredura_em_andamento") }));
    await passar();
    escrever(STEAM);
    await clicar("Comparar");
    await passar(INTERVALO_MS * 5);
    expect(screen.getByRole("status", { name: "Aviso" }).textContent).toContain("Já há uma varredura em andamento");
    expect(t.quantas("iniciar")).toBe(1);
    expect(botao("Comparar").disabled).toBe(true);
  });

  it("409 no Limpar também é só aviso", async () => {
    const t = abrir(padrao({ limpar: erro(409, "varredura_em_andamento") }));
    await parado();
    await clicar("Limpar");
    expect(screen.getByRole("status", { name: "Aviso" }).textContent).toContain("Já há uma varredura");
    expect(t.quantas("limpar")).toBe(1);
  });

  it("dois cliques no Iniciar mandam um pedido só", async () => {
    const t = abrir(padrao({ iniciar: () => new Promise(() => {}) }));
    await parado();
    escrever(STEAM);
    await clicar("Comparar");
    await clicar("Comparar");
    expect(t.quantas("iniciar")).toBe(1);
    expect(botao("Limpar").disabled).toBe(true);
  });

  for (const fim of ["pronto", "erro", "parado"]) {
    it(`pergunta a cada intervalo e para em ${fim}`, async () => {
      vi.useFakeTimers();
      let n = 0;
      const t = abrir(padrao({ estado: () => est(++n < 3 ? "lendo" : fim, { feitos: n }) }));
      await passar();
      expect(t.quantas("estado")).toBe(1);
      await passar(INTERVALO_MS - 1);
      expect(t.quantas("estado")).toBe(1);
      await passar(1);
      await passar(INTERVALO_MS * 10);
      expect(t.quantas("estado")).toBe(3);
    });
  }

  it("não faz pedidos em paralelo", async () => {
    vi.useFakeTimers();
    let n = 0;
    const t = abrir(padrao({ estado: () => (n++ ? new Promise(() => {}) : est("lendo")) }));
    await passar();
    await passar(INTERVALO_MS * 10);
    expect(t.quantas("estado")).toBe(2);
  });

  it("uma falha no meio não para as perguntas nem destrava", async () => {
    vi.useFakeTimers();
    let n = 0;
    const t = abrir(padrao({ estado: () => { if (++n === 2) throw new Error("rede"); return est("lendo"); } }));
    await passar();
    await passar(INTERVALO_MS);
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.getByRole("status", { name: "Andamento" }).textContent).toContain("mensagem de lendo");
    expect(botao("Comparar").disabled).toBe(true);
    await passar(INTERVALO_MS);
    expect(t.quantas("estado")).toBe(3);
  });

  it("ao sair da tela as perguntas param", async () => {
    vi.useFakeTimers();
    const t = abrir(padrao({ estado: () => est("lendo") }));
    await passar();
    t.unmount();
    await passar(INTERVALO_MS * 10);
    expect(t.quantas("estado")).toBe(1);
  });
});

describe("Scanner: resultados", () => {
  for (const estado of ["parado", "lendo", "login", "erro"]) {
    it(`em ${estado} não pede contas, matriz nem resumo`, async () => {
      const t = abrir(padrao({ estado: () => est(estado, { contas: 2 }) }));
      await vi.waitFor(() => expect(t.quantas("estado")).toBe(1));
      await act(async () => {});
      expect(t.nomes()).toEqual(["estado"]);
    });
  }

  it("pronto mostra contas, comparação e resumo", async () => {
    const t = abrir(padrao({ estado: () => est("pronto") }));
    expect(await screen.findAllByText("NickA")).toBeTruthy();
    expect(await screen.findByText("CURTO-windows")).toBeTruthy();
    expect(screen.getByText("02/01/2026")).toBeTruthy();
    expect(screen.getByText("texto do resumo")).toBeTruthy();
    expect(t.chamadas.find((c) => c[0] === "matriz")![1]).toEqual({ filtro: "windows", ordem: "acesso" });
  });

  it("o resultado vem na ordem: resumo, fichas e o que bate", async () => {
    abrir(padrao({ estado: () => est("pronto") }));
    await screen.findAllByText("NickA");
    const nomes = screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"));
    expect(nomes.slice(0, 5)).toEqual(["Conta na GC", "Partidas nos últimos 3 meses", "Partidas no tempo", "Hardware (EMAC)", "HWID"]);   // tela nova primeiro
    expect(nomes.slice(-3)).toEqual(["Resumo", "Contas", "Comparação"]);                                                          // comparação completa recolhida depois
  });

  it("contas ligadas só com uma conta, com limite de 1 a 40", async () => {
    const t = abrir();
    await parado();
    const ligadas = () => screen.getByRole("checkbox", { name: "Buscar também contas ligadas no EMAC" }) as HTMLInputElement;
    escrever(`${STEAM}
123456`);
    expect(ligadas().disabled).toBe(true);
    escrever(STEAM);
    fireEvent.click(ligadas());
    fireEvent.change(screen.getByRole("textbox", { name: /Limite/ }), { target: { value: "41" } });
    await clicar("Comparar");
    expect(t.quantas("iniciar")).toBe(0);
    fireEvent.change(screen.getByRole("textbox", { name: /Limite/ }), { target: { value: "40" } });
    await clicar("Comparar");
    expect(t.chamadas.find((c) => c[0] === "iniciar")![1]).toEqual({ entradas: [STEAM], limite: 40, invisivel: true });
  });

  it("filtros e ordem do contrato; voz não tem ordem", async () => {
    const t = abrir(padrao({ estado: () => est("pronto") }));
    await screen.findByText("CURTO-windows");
    const filtros = within(screen.getByRole("navigation", { name: "Filtro da comparação" })).getAllByRole("button");
    expect(filtros.map((b) => b.textContent)).toEqual(["Windows (1)", "Hardware (0)", "Nome do PC (0)", "Voz (1)"]);
    fireEvent.change(screen.getByRole("combobox", { name: "Ordem" }), { target: { value: "nome" } });
    await screen.findByText("CURTO-windows");
    for (const f of filtros.slice(1)) { fireEvent.click(f); await act(async () => {}); }
    expect(await screen.findByText("parceiro-falso")).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByText(/0\.900 · aguardando · mesmo HWID · 01\/01/)).toBeTruthy();
    expect(t.chamadas.filter((c) => c[0] === "matriz").map((c) => `${c[1].filtro}|${c[1].ordem}`)).toEqual(
      ["windows|acesso", "hardware|acesso", "windows|acesso", "windows|nome", "hardware|nome", "pc|nome", "voz|nome"]);
  });

  it("409 sem_resultado é vazio, não erro", async () => {
    abrir(padrao({ estado: () => est("pronto"), contas: erro(409, "sem_resultado"), resumo: erro(409, "sem_resultado") }));
    expect(await screen.findByText("Sem resultado.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("409 sem_resultado na comparação também é vazio", async () => {
    abrir(padrao({ estado: () => est("pronto"), matriz: erro(409, "sem_resultado") }));
    expect(await screen.findByText("Sem resultado.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("outro erro nos resultados é erro, não vazio", async () => {
    abrir(padrao({ estado: () => est("pronto"), contas: erro(409, "contas_demais") }));
    expect((await screen.findByRole("alert")).textContent).toContain("contas demais");
    expect(screen.queryByText("Sem resultado.")).toBeNull();
  });

  it("matriz de outro filtro é recusada", async () => {
    abrir(padrao({ estado: () => est("pronto"), matriz: () => matriz("hardware") }));
    expect((await screen.findByRole("alert")).textContent).toContain("não é a que a tela pediu");
    expect(screen.queryByText("CURTO-hardware")).toBeNull();
  });

  it("depois do Limpar o resultado some", async () => {
    let limpo = false;
    abrir(padrao({ estado: () => est(limpo ? "parado" : "pronto"), limpar: () => { limpo = true; return {}; } }));
    await screen.findAllByText("NickA");
    await clicar("Limpar");
    await parado();
    expect(screen.queryByText("NickA")).toBeNull();
  });

  it("dado de jogador não vai para console, armazenamento nem URL", async () => {
    const espioes = (["log", "info", "warn", "error", "debug"] as const).map((m) => vi.spyOn(console, m));
    const guardar = vi.spyOn(Storage.prototype, "setItem");
    const antes = window.location.href;
    let n = 0;
    abrir(padrao({ estado: () => est(n++ ? "pronto" : "parado") }));
    await parado();
    escrever(STEAM);
    await clicar("Comparar");
    await screen.findAllByText("NickA");
    for (const e of espioes) expect(JSON.stringify(e.mock.calls)).not.toMatch(/7656119|7770001|NickA/);
    expect(guardar).not.toHaveBeenCalled();
    expect(window.location.href).toBe(antes);
    expect(campo().getAttribute("spellcheck")).toBe("false");
    expect(campo().getAttribute("autocomplete")).toBe("off");
  });
});

describe("Scanner: copiar o resumo e o link do perfil", () => {
  it("copia o texto do resumo e o endereço do perfil, sem abrir site nenhum", async () => {
    const escrever = vi.fn(async (_t: string) => {});
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: escrever } });
    const abre = vi.spyOn(window, "open");
    const t = abrir(padrao({ estado: () => est("pronto") }));
    fireEvent.click(await screen.findByRole("button", { name: "Copiar resumo" }));
    fireEvent.click(screen.getByRole("button", { name: "Copiar o link do perfil da conta A" }));
    expect(escrever.mock.calls.map((c) => c[0])).toEqual(["texto do resumo", "https://gamersclub.com.br/player/7770001"]);
    expect(t.container.querySelector("a")).toBeNull();
    expect(abre).not.toHaveBeenCalled();
  });

  it("se a cópia falhar, não diz Copiado e mostra o texto", async () => {
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: async () => { throw new Error("negado"); } } });
    abrir(padrao({ estado: () => est("pronto") }));
    fireEvent.click(await screen.findByRole("button", { name: "Copiar resumo" }));
    expect((await screen.findByRole("textbox", { name: /Não consegui copiar/ }) as HTMLTextAreaElement).value).toBe("texto do resumo");
    expect(screen.queryByRole("button", { name: "Copiado" })).toBeNull();
  });
});
