import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TELAS } from "../Pagina";
import { INTERVALO_MS } from "../partida/dados";
import TelaPartidas from "../partida/TelaPartidas";

// Servidor falso no formato do contrato de app_unico/secoes/partida_dados. Só dados inventados.
type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;

const imp = (extra: Record<string, unknown> = {}) => ({ ok: true, situacao: "concluida", erro: null, tipos: {}, avisos: [],
  tem_dados: true, ultima_importacao: "2026-01-02 10:00:00", ...extra });
const item = (id: string, extra: Record<string, unknown> = {}) =>
  ({ id, data: "02/01/2026", mapa: "de_inferno", tem_resumo: false, vereditos: 1, ...extra });
const veredito = (partida: string, texto = "texto do veredito") =>
  ({ semana: "S1", jogador: "7770001", partida, decisao: "Cartão 1", texto, prova: "https://exemplo.invalid/prova", quando: "01/01" });
const detalhe = (id: string, extra: Record<string, unknown> = {}) => ({
  ok: true, vereditos: [veredito(id)],
  rascunhos: [{ partida: id, jogador: "7770002", texto: "texto do rascunho", prova: "", nome: "NickInventado", gc: "7770002" }],
  quadro: [{ tipo: "partida", ident: id, pessoa: "StaffUm", fonte: "local", estado: "gerada", semana: "S1", quando: "01/01",
    analisados: '["7770001","7770003"]', vereditos: '{"7770001":{"decisao":"Cartão 1"}}' }],
  ...extra,
});

function abrir(rotas: Rotas) {
  const chamadas: string[] = [];
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: Record<string, unknown> = {}) => {
      const nome = rota.replace("/api/partida_dados/", "");
      chamadas.push(nome);
      const f = rotas[nome];
      if (!f) throw new ErroApi(404, "nao_encontrado");
      return f(params);
    }) as ClienteApi["ler"],
    agir: vi.fn(async () => { throw new Error("nada de ação"); }) as ClienteApi["agir"],
  };
  const r = render(<ClienteContexto.Provider value={cliente}><TelaPartidas /></ClienteContexto.Provider>);
  return { ...r, chamadas, cliente };
}

const padrao = (extra: Rotas = {}): Rotas => ({
  importacao: () => imp(), lista: () => ({ ok: true, partidas: [item("9000002"), item("9000001", { data: null, mapa: null })] }),
  partida: (p) => detalhe(String(p.partida)), ...extra,
});
const abrirPartida = async (id = "9000002") => fireEvent.click(await screen.findByRole("option", { name: new RegExp(id) }));
const aberta = () => screen.getByRole("article", { name: "Partida aberta" });

afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("Partida: lista e detalhe", () => {
  it("está registrada no menu", () => {
    expect(TELAS["partida/replay"]).toBe(TelaPartidas);
  });

  it("a lista não mostra nick nem ID de jogador e não lê o detalhe antes do clique", async () => {
    const { container, chamadas } = abrir(padrao());
    expect(await screen.findAllByRole("option")).toHaveLength(2);
    expect(screen.getByRole("option", { name: /9000001/ }).textContent).toContain("sem data · Mapa não informado");
    expect(container.textContent).not.toMatch(/7770|NickInventado|StaffUm/);
    expect(chamadas).not.toContain("partida");
  });

  it("detalhe com vereditos, rascunhos e quadro; link só como texto; nenhuma ação", async () => {
    const { container, cliente } = abrir(padrao());
    await abrirPartida();
    expect(await screen.findByText("texto do veredito")).toBeTruthy();
    expect(screen.getByText("texto do rascunho")).toBeTruthy();
    expect(screen.getByText("NickInventado")).toBeTruthy();
    expect(screen.getByText("https://exemplo.invalid/prova")).toBeTruthy();
    expect(container.querySelector("a")).toBeNull();
    const linha = within(screen.getByRole("table")).getByText("StaffUm").closest("tr")!;
    expect(linha.textContent).toContain("Cartão 1: 1");
    expect(linha.querySelector(".num")!.textContent).toBe("2");
    expect(linha.textContent).not.toContain("7770");
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("quadro ilegível diz que não leu, nunca zero", async () => {
    const q = { ...detalhe("9000002").quadro[0], analisados: "{", vereditos: "x" };
    abrir(padrao({ partida: () => detalhe("9000002", { quadro: [q] }) }));
    await abrirPartida();
    expect(await screen.findAllByText("não li")).toHaveLength(2);
  });

  for (const [nome, extra] of [
    ["veredito", { vereditos: [veredito("9999999", "alheio")] }],
    ["rascunho", { rascunhos: [{ ...detalhe("9999999").rascunhos[0] }] }],
    ["quadro", { quadro: [{ ...detalhe("9999999").quadro[0] }] }],
  ] as const) {
    it(`recusa ${nome} de outra partida`, async () => {
      const { container } = abrir(padrao({ partida: () => detalhe("9000002", extra) }));
      await abrirPartida();
      expect((await screen.findByRole("alert")).textContent).toContain("não é a que a tela pediu");
      expect(container.textContent).not.toMatch(/alheio|texto do|StaffUm/);
    });
  }

  it("trocar de partida não mostra o detalhe da anterior, nem se a resposta dela atrasar", async () => {
    let soltar!: (v: unknown) => void;
    abrir(padrao({ partida: (p) => p.partida === "9000002" ? new Promise((r) => { soltar = r; })
      : detalhe("9000001", { vereditos: [veredito("9000001", "da segunda")] }) }));
    await abrirPartida("9000002");
    await abrirPartida("9000001");
    expect(await screen.findByText("da segunda")).toBeTruthy();
    await act(async () => { soltar(detalhe("9000002")); });
    expect(aberta().textContent).not.toContain("texto do veredito");
  });

  it("ok: false é erro, não lista vazia", async () => {
    abrir(padrao({ lista: () => ({ ok: false, erro: "DatabaseError" }) }));
    expect((await screen.findByRole("alert")).textContent).toContain("Erro de leitura");
    expect(screen.queryByText("Nenhuma partida importada.")).toBeNull();
  });

  it("lista fora do formato é erro", async () => {
    abrir(padrao({ lista: () => ({ ok: true, partidas: [item("abc")] }) }));
    expect((await screen.findByRole("alert")).textContent).toContain("não é a que a tela pediu");
  });

  it("erro no detalhe aparece como erro", async () => {
    abrir(padrao({ partida: () => ({ ok: false, erro: "partida_invalida" }) }));
    await abrirPartida();
    expect((await screen.findByRole("alert")).textContent).toContain("partida inválida");
    expect(screen.queryByText("Sem veredito.")).toBeNull();
  });
});

describe("Partida: importação", () => {
  it("avisa quando há pulados, mesmo concluída", async () => {
    abrir(padrao({ importacao: () => imp({ tipos: { vereditos: { novos: 1, pulados: { em_uso: 1 } },
      copias_cifradas: { arquivos: 2, lidos: 0 } }, avisos: ["origem_ausente"] }) }));
    expect((await screen.findByRole("alert")).textContent).toContain("vereditos: 1 (em uso)");
    expect(screen.getByText("Não achei a pasta do Replay GC neste PC.")).toBeTruthy();
  });

  it("sem pulados não há aviso", async () => {
    abrir(padrao({ importacao: () => imp({ tipos: { vereditos: { novos: 1, pulados: {} } } }) }));
    await screen.findAllByRole("option");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("pulados malformado é erro, e a lista continua", async () => {
    abrir(padrao({ importacao: () => imp({ tipos: { vereditos: { pulados: "muitos" } } }) }));
    expect((await screen.findByRole("alert")).textContent).toContain("Estado da importação");
    expect(await screen.findAllByRole("option")).toHaveLength(2);
  });

  it("falha mostra o código", async () => {
    abrir(padrao({ importacao: () => imp({ situacao: "falhou", erro: "PermissionError" }) }));
    expect((await screen.findByRole("alert")).textContent).toContain("PermissionError");
  });

  const passar = (vezes = 1) => act(async () => { await vi.advanceTimersByTimeAsync(INTERVALO_MS * vezes); });

  it("enquanto importa, pergunta de novo (mesmo após uma falha), relê a lista no fim e para", async () => {
    vi.useFakeTimers();
    let n = 0;
    let pronto = false;
    const { chamadas } = abrir(padrao({
      importacao: () => {
        n += 1;
        if (n === 2) throw new Error("rede");
        pronto = n >= 3;
        return imp({ situacao: pronto ? "concluida" : "importando", ultima_importacao: pronto ? "2026-01-02 10:00:00" : null });
      },
      lista: () => ({ ok: true, partidas: pronto ? [item("9000002")] : [] }),
    }));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByText("Ainda sem partidas: a importação está em andamento.")).toBeTruthy();
    await passar();
    expect(screen.getByRole("alert").textContent).toContain("Estado da importação");
    await passar();
    expect(screen.getAllByRole("option")).toHaveLength(1);
    expect(screen.queryByRole("alert")).toBeNull();
    await passar(5);
    expect(chamadas.filter((c) => c === "importacao")).toHaveLength(3);
    expect(chamadas.filter((c) => c === "lista")).toHaveLength(2);
  });

  it("sair da tela para as perguntas", async () => {
    vi.useFakeTimers();
    const { chamadas, unmount } = abrir(padrao({ importacao: () => imp({ situacao: "importando" }) }));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    unmount();
    await passar(5);
    expect(chamadas.filter((c) => c === "importacao")).toHaveLength(1);
  });

  it("a lista só é pedida depois do estado", async () => {
    let soltar!: (v: unknown) => void;
    const { chamadas } = abrir(padrao({ importacao: () => new Promise((r) => { soltar = r; }) }));
    expect(chamadas).toEqual(["importacao"]);
    await act(async () => { soltar(imp()); });
    expect(chamadas).toEqual(["importacao", "lista"]);
  });
});
