/// <reference types="vite/client" />
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TELAS } from "../Pagina";
import { INTERVALO_MS, textoAviso } from "../partida/dados";
import { ORIGEM_PAGINAS, urlDaPagina } from "../partida/paginas";
import fonteTela from "../partida/TelaPartidas.tsx?raw";
import fontePaginas from "../partida/paginas.ts?raw";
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
      if (rota === "/api/replay/preparar_tudo") return { ok: true, chat: "lido", voz: "pronta" };           // idem: encadear.test
      if (rota === "/api/replay/estado") return { ok: true, pausada: false, atual: null, fila: [], feitas: [], prontas: {} };      // a fila do Replay tem teste próprio (replay.test)
      const nome = rota === "/api/partida/lista" ? "replay_lista" : rota.replace(/^\/api\/partida(_dados)?\//, "");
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
  partida: (p) => detalhe(String(p.partida)), replay_lista: () => ({ partidas: [], erro_vereditos: null }), ...extra,
});
const abrirPartida = async (id = "9000002") => fireEvent.click(await screen.findByRole("option", { name: new RegExp(id) }));
const aberta = () => screen.getByRole("article", { name: "Partida aberta" });

afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("Partida: lista e detalhe", () => {
  it("está registrada no menu", () => {
    expect(TELAS["replay/partida"]).toBe(TelaPartidas);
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
    expect(screen.queryByRole("option")).toBeNull();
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
    expect(screen.getByText("Nenhuma partida no Replay deste PC.")).toBeTruthy();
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
    expect(chamadas).toEqual(["replay_lista", "importacao"]);      // a do Replay não espera a importação
    await act(async () => { soltar(imp()); });
    expect(chamadas).toEqual(["replay_lista", "importacao", "lista"]);
  });
});

// ------------------------------------------------------------------ passo 7: as páginas antigas no iframe
const ID = "9000002";
const TOKEN = "A".repeat(43);
const replay = (extra: Record<string, unknown> = {}) => ({ id: ID, mapa: "de_inferno", pronta: true, limpa: false,
  tem: { replay: true, voz: true, chat: true }, conferir: false, demo: { data: "2026-01-02", dias: 1, vencida: false },
  veredito: { vereditos: [], pendentes: 0, desfocar: false }, ...extra });
const arquivo: Record<string, string> = { voz: "voz.html", chat: `chat.html#id=${ID}` };
const url = (aba: string, token = TOKEN) => `${ORIGEM_PAGINAS}/p/${token}/${arquivo[aba] ?? "index.html"}`;
const aberto = (aba: string, extra: Record<string, unknown> = {}, p: Record<string, unknown> = {}) => ({ url: url(aba),
  origem: ORIGEM_PAGINAS, aba, ocioso_s: 900, maximo_s: 7200, partida: replay(p), erro_vereditos: null, ...extra });
const comReplay = (p: Record<string, unknown> = {}, extra: Rotas = {}): Rotas => padrao({
  importacao: () => imp({ situacao: "nunca", tem_dados: false, ultima_importacao: null }),
  lista: () => ({ ok: true, partidas: [] }),
  replay_lista: () => ({ partidas: [replay(p)], erro_vereditos: null }),
  abrir: (q) => aberto(String(q.aba), {}, p), ...extra,
});
const quadro = () => document.querySelector("iframe");
const esperarQuadro = () => vi.waitFor(() => { expect(quadro()).not.toBeNull(); return quadro()!; });
const aba = (nome: string) => within(screen.getByRole("navigation", { name: "Abas da partida" })).getByRole("button", { name: nome });
const pedidos = (c: ClienteApi) => vi.mocked(c.ler).mock.calls.filter((x) => x[0] === "/api/partida/abrir").map((x) => x[1]);

describe("Partida: páginas no iframe", () => {
  it("lista com a importação desligada e só chama abrir depois do clique", async () => {
    const { cliente } = abrir(comReplay());
    expect(await screen.findByRole("option", { name: /9000002/ })).toBeTruthy();
    expect(pedidos(cliente)).toEqual([]);
    expect(quadro()).toBeNull();
  });

  it("iframe com o sandbox e o allow do contrato, sem popups; seis abas e nenhuma de dados importados", async () => {
    const { cliente } = abrir(comReplay());
    await abrirPartida();
    const f = await esperarQuadro();
    expect(f.getAttribute("src")).toBe(url("replay"));
    expect(f.getAttribute("sandbox")).toBe("allow-scripts allow-same-origin");
    expect(f.getAttribute("allow")).toBe("autoplay; clipboard-write");
    const nomes = within(screen.getByRole("navigation", { name: "Abas da partida" })).getAllByRole("button").map((x) => x.textContent);
    expect(nomes).toEqual(["Replay", "Voz", "Chat", "Log", "Alertas", "Provas"]);
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("chama abrir a cada troca de aba (também na volta) e troca o iframe", async () => {
    let n = 0;
    const { cliente } = abrir(comReplay({}, { abrir: (q) => aberto(String(q.aba), { url: url(String(q.aba), String(++n).repeat(43)) }) }));
    await abrirPartida();
    const primeiro = await esperarQuadro();
    for (const [nome, id] of [["Voz", "voz"], ["Chat", "chat"], ["Log", "log"], ["Alertas", "alertas"], ["Provas", "provas"],
      ["Replay", "replay"]]) {
      fireEvent.click(aba(nome));
      const esperado = url(id, String(n).repeat(43));
      await vi.waitFor(() => expect(quadro()?.getAttribute("src")).toBe(esperado));
    }
    expect(pedidos(cliente).map((p) => p!.aba)).toEqual(["replay", "voz", "chat", "log", "alertas", "provas", "replay"]);
    expect(quadro()).not.toBe(primeiro);
    fireEvent.click(aba("Replay"));                                   // aba atual: não recarrega o que está tocando
    expect(pedidos(cliente)).toHaveLength(7);
    fireEvent.click(screen.getByRole("button", { name: "Abrir de novo" }));
    await vi.waitFor(() => expect(pedidos(cliente)).toHaveLength(8));
  });

  it("enquanto a aba nova não chega, o iframe da anterior sai; resposta atrasada é descartada", async () => {
    let soltar!: (v: unknown) => void;
    abrir(comReplay({}, { abrir: (q) => q.aba === "voz" ? new Promise((r) => { soltar = r; }) : aberto(String(q.aba)) }));
    await abrirPartida();
    await esperarQuadro();
    fireEvent.click(aba("Voz"));
    expect(quadro()).toBeNull();
    fireEvent.click(aba("Chat"));
    await vi.waitFor(() => expect(quadro()?.getAttribute("src")).toBe(url("chat")));
    await act(async () => { soltar(aberto("voz")); });
    expect(quadro()?.getAttribute("src")).toBe(url("chat"));
  });

  for (const [nome, extra] of [
    ["de outra origem", { url: `http://127.0.0.1:8771/p/${TOKEN}/index.html` }],
    ["com a origem só no começo", { url: `${ORIGEM_PAGINAS}.exemplo.invalid/p/${TOKEN}/index.html` }],
    ["com usuário no endereço", { url: `${ORIGEM_PAGINAS}@exemplo.invalid/p/${TOKEN}/index.html` }],
    ["javascript:", { url: "javascript:alert(1)" }],
    ["sem token no formato", { url: `${ORIGEM_PAGINAS}/p/${"../".padEnd(43, "a")}/index.html` }],
    ["relativa (a origem do app)", { url: `/p/${TOKEN}/index.html` }],
    ["com a página de outra aba", { url: url("voz") }],
    ["fora do caminho /p/", { url: `${ORIGEM_PAGINAS}/p/${TOKEN}/../api/estado` }],
    ["com a origem declarada errada", { origem: "http://127.0.0.1:8771" }],
    ["de outra aba", { aba: "voz" }],
    ["de outra partida", { partida: replay({ id: "9000009" }) }],
    ["sem o veredito", { partida: { ...replay(), veredito: undefined } }],
    ["sem o conferir", { partida: { ...replay(), conferir: undefined } }],
  ] as const) {
    it(`resposta ${nome} não vai para o iframe`, async () => {
      abrir(comReplay({}, { abrir: () => aberto("replay", extra) }));
      await abrirPartida();
      expect((await screen.findByRole("alert")).textContent).toContain("não é a que a tela pediu");
      expect(quadro()).toBeNull();
    });
  }

  it("no chat o #id tem de ser o da partida", () => {
    expect(urlDaPagina(url("chat"), ID, "chat")).toBe(true);
    expect(urlDaPagina(`${ORIGEM_PAGINAS}/p/${TOKEN}/chat.html#id=9000009`, ID, "chat")).toBe(false);
  });

  it("o app não ouve postMessage", async () => {
    const ouvir = vi.spyOn(window, "addEventListener");
    abrir(comReplay());
    await abrirPartida();
    await esperarQuadro();
    expect(ouvir.mock.calls.map((c) => c[0])).not.toContain("message");
    expect(fonteTela + fontePaginas).not.toMatch(/onmessage|["']message["']/);
    ouvir.mockRestore();
  });

  it("partida julgada: desfocada e inerte, veredito por cima, até clicar em Assistir", async () => {
    const julgada = { veredito: { vereditos: [{ decisao: "Ban", tom: "grave" }], pendentes: 0, desfocar: true } };
    abrir(comReplay(julgada));
    await abrirPartida();
    const caixa = await screen.findByRole("group", { name: "Veredito salvo" });
    expect(within(caixa).getByText("Ban").className).toContain("ban");
    const capa = quadro()!.parentElement!;
    expect(capa.className).toContain("julgada");
    expect(capa.hasAttribute("inert")).toBe(true);
    const antes = quadro();
    fireEvent.click(within(caixa).getByRole("button", { name: "Assistir" }));
    expect(screen.queryByRole("group", { name: "Veredito salvo" })).toBeNull();
    expect(capa.className).not.toContain("julgada");
    expect(capa.hasAttribute("inert")).toBe(false);
    expect(quadro()).toBe(antes);
  });

  it("o desfoque vale pela resposta do abrir, não pela lista antiga", async () => {
    abrir(comReplay({}, { abrir: () => aberto("replay", {}, { veredito: { vereditos: [{ decisao: "Alerta", tom: "alerta" }],
      pendentes: 0, desfocar: true } }) }));
    await abrirPartida();
    await screen.findByRole("group", { name: "Veredito salvo" });
    expect(quadro()!.parentElement!.hasAttribute("inert")).toBe(true);
  });

  it("o CSS desfoca como o Clássico", async () => {
    // @ts-expect-error o projeto não traz os tipos do Node; no Vitest o módulo existe
    const css = (await import("node:fs")).readFileSync("src/estilo/app.css", "utf-8");
    expect(css).toMatch(/\.palco-pagina\.julgada \{[^}]*blur\(6px\)[^}]*opacity: \.05/);
  });

  it("veredito ilegível diz que não leu, na lista e no detalhe", async () => {
    abrir(comReplay({ veredito: null }, {
      replay_lista: () => ({ partidas: [replay({ veredito: null })], erro_vereditos: "em_uso" }),
      abrir: () => aberto("replay", { erro_vereditos: "em_uso" }, { veredito: null }),
    }));
    expect((await screen.findByRole("option", { name: /9000002/ })).textContent).toContain("veredito: não deu para ler");
    expect(screen.getByRole("alert").textContent).toContain("em_uso");
    await abrirPartida();
    await esperarQuadro();
    expect(aberta().textContent).toContain("não sei se esta partida já foi julgada");
    expect(document.body.textContent).not.toMatch(/sem veredito/i);
  });

  it("etiqueta Conferir ID e demo, demo e aviso de 7 dias", async () => {
    abrir(comReplay({ conferir: true, demo: { data: "2026-01-02", dias: 9, vencida: true } }));
    expect((await screen.findByRole("option", { name: /9000002/ })).textContent).toContain("Conferir ID e demo");
    await abrirPartida();
    await esperarQuadro();
    expect(aberta().textContent).toContain("Conferir ID e demo");
    expect(aberta().textContent).toContain("Demo de 2026-01-02");
    expect(aberta().textContent).toContain("Passou dos 7 dias");
  });

  it("info ilegível não passa como conferida; demo no prazo ou sem data não avisa", async () => {
    abrir(comReplay({ conferir: null, demo: { data: null, dias: null, vencida: null } }));
    await abrirPartida();
    await esperarQuadro();
    expect(aberta().textContent).toContain("Não li o info");
    expect(aberta().textContent).not.toContain("Passou dos 7 dias");
  });

  for (const [codigo, frase] of [["sem_replay", "não tem replay salvo"], ["porta_ocupada", "porta 8773"],
    ["replay_limpo", "foi limpo"], ["sem_chat", "não tem chat salvo"]]) {
    it(`erro ${codigo} aparece em português, sem iframe, e dá para tentar de novo`, async () => {
      let n = 0;
      abrir(comReplay({}, { abrir: () => { if (!n++) throw new ErroApi(404, codigo); return aberto("replay"); } }));
      await abrirPartida();
      expect((await screen.findByRole("alert")).textContent).toContain(frase);
      expect(quadro()).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
      await esperarQuadro();
    });
  }

  it("só chat salvo abre direto no chat", async () => {
    const { cliente } = abrir(comReplay({ pronta: false, tem: { replay: false, voz: false, chat: true } }));
    await abrirPartida();
    await esperarQuadro();
    expect(pedidos(cliente)).toEqual([{ partida: ID, aba: "chat" }]);
  });

  it("partida também importada: uma linha só e a aba Dados importados, sem iframe nela", async () => {
    const { cliente } = abrir(comReplay({}, { lista: () => ({ ok: true, partidas: [item(ID)] }), importacao: () => imp() }));
    await screen.findByRole("option", { name: /9000002/ });
    expect(screen.getAllByRole("option")).toHaveLength(1);
    await abrirPartida();
    await esperarQuadro();
    await vi.waitFor(() => aba("Dados importados"));
    fireEvent.click(aba("Dados importados"));
    expect(await screen.findByText("texto do veredito")).toBeTruthy();
    expect(quadro()).toBeNull();
    expect(pedidos(cliente)).toHaveLength(1);
  });

  it("o fim da importação não recarrega o iframe aberto", async () => {
    vi.useFakeTimers();
    let n = 0;
    const { cliente } = abrir(comReplay({}, {
      importacao: () => imp({ situacao: ++n < 2 ? "importando" : "concluida", ultima_importacao: n < 2 ? null : "2026-01-02 10:00:00" }),
    }));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { fireEvent.click(screen.getByRole("option", { name: /9000002/ })); });
    const antes = quadro();
    expect(antes).not.toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(INTERVALO_MS * 3); });
    expect(quadro()).toBe(antes);
    expect(pedidos(cliente)).toHaveLength(1);
  });

  it("lista do Replay com erro é erro, não lista vazia", async () => {
    abrir(comReplay({}, { replay_lista: () => { throw new ErroApi(502, "dados_ilegiveis"); } }));
    expect((await screen.findByRole("alert")).textContent).toContain("Não consegui ler os dados do Replay");
    expect(screen.queryByText("Nenhuma partida no Replay deste PC.")).toBeNull();
  });
});

// ------------------------------------------------------------------ retenção: partida que saiu dos dados importados
describe("Partida: fora dos dados importados", () => {
  const fora = (motivo: unknown) => () => ({ ok: true, vereditos: [], rascunhos: [], quadro: [], fora: motivo });
  // como no servidor: a partida fora some da lista importada, mas continua na do Replay enquanto a pasta existir
  const abrirFora = async (motivo: unknown) => {
    const t = abrir(comReplay({}, { importacao: () => imp(), partida: fora(motivo) }));
    await abrirPartida();
    await vi.waitFor(() => aba("Dados importados"));
    fireEvent.click(aba("Dados importados"));
    return t;
  };

  for (const [motivo, frase] of [["apagada", "apagada no Replay"], ["expirada", "mais de 40 dias"]]) {
    it(`${motivo}: diz por que saiu e nunca "Sem veredito"`, async () => {
      await abrirFora(motivo);
      await vi.waitFor(() => expect(aberta().textContent).toContain(`Fora dos dados importados (${frase}); veja o Histórico.`));
      expect(aberta().textContent).not.toMatch(/Sem veredito|Sem rascunho|Ninguém no quadro/);
    });
  }

  for (const motivo of ["outro", "", null, 1]) {
    it(`fora desconhecido (${JSON.stringify(motivo)}) é erro`, async () => {
      await abrirFora(motivo);
      expect((await screen.findByRole("alert")).textContent).toContain("não é a que a tela pediu");
      expect(aberta().textContent).not.toMatch(/Sem veredito|Fora dos dados/);
    });
  }
});

describe("Partida: avisos da retenção", () => {
  it("cada motivo diz que nada foi apagado e por quê, sem mostrar o código", () => {
    const motivos = ["origem_ausente", "pasta_dados_ausente", "planilha_ausente", "arquivo_sumiu", "leitura_pulada",
      "pasta_vazia", "teto"];
    const frases = motivos.map((m) => textoAviso(`nada_apagado_${m}`));
    for (const f of frases) {
      expect(f).toMatch(/^Nada foi apagado dos dados importados: /);
      expect(f).not.toMatch(/_|motivo /);
    }
    expect(new Set(frases).size).toBe(motivos.length);
    expect(textoAviso("nada_apagado_novo_motivo")).toBe("Nada foi apagado dos dados importados: motivo novo_motivo.");
  });

  it("wal_nao_truncado tem texto próprio e não afirma que nada foi apagado", async () => {
    abrir(padrao({ importacao: () => imp({ avisos: ["wal_nao_truncado", "nada_apagado_teto"] }) }));
    expect(await screen.findByText(/arquivo temporário não foi esvaziado/)).toBeTruthy();
    expect(screen.getByText(/partidas demais sumiram/)).toBeTruthy();
    expect(textoAviso("wal_nao_truncado")).not.toMatch(/Nada foi apagado|wal_/);
  });
});
