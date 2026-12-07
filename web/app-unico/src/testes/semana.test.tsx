import { cleanup, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import Pagina, { TELAS } from "../Pagina";
import { acharSecao, acharSub } from "../secoes";
import { mapaTela, roundTela, textoReport, tomDaDecisao, useLeituraDaChave, type Partida } from "../reports/dados";
import TelaSemana from "../reports/TelaSemana";

// Servidor falso no formato do LEIAME de app_unico/secoes/reports_semana. Só dados inventados.
type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;

function falso(rotas: Rotas) {
  const chamadas: [string, Record<string, unknown>][] = [];
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: Record<string, unknown> = {}) => {
      if (rota === "/api/replay/estado") return { ok: true, pausada: false, atual: null, fila: [], feitas: [], prontas: {} };      // a fila do Replay tem teste próprio (replay.test)
      if (rota === "/api/toxicidade_dia/fila") return { casos: [] };      // os válidos do site têm teste próprio (toxi.test)
      const nome = rota.replace("/api/reports_semana/", "");
      chamadas.push([nome, params]);
      const f = rotas[nome];
      if (!f) throw new ErroApi(404, "nao_encontrado");
      return f(params);
    }) as ClienteApi["ler"],
    agir: vi.fn(async () => { throw new Error("nada de ação"); }) as ClienteApi["agir"],
  };
  return { cliente, chamadas };
}

const abrirTela = (c: ClienteApi) => render(<ClienteContexto.Provider value={c}><TelaSemana /></ClienteContexto.Provider>);
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };

const partida = (extra: Partial<Partida> = {}): Partida => ({
  id: "9000001", mapa: "de_mirage", lobby: "28000000", reporters: 2, tem_demo_link: true, demo_no_pc: false, replay_pronto: false,
  limpa: false, sem_log: false, mapa_replay: "", conferencia: [], info_ilegivel: false, tem_veredito: true, decisao: "Cartão 1",
  reports: [
    { por: "ReporterUm", id_reporter: "222", motivo: "TOXICIDADE", round: "4", hora: "22/10 15:12" },
    { por: "ReporterUm", id_reporter: "222", motivo: "TOXICIDADE", round: "x", hora: "22/10 15:13" },
    { por: "ReporterDois", id_reporter: "555", motivo: "ANTIJOGO", round: "0", hora: "22/10 15:20" },
  ], ...extra,
});
const jogador = (id: string, nick: string, partidas: Partida[], extra: object = {}) => ({
  id_gc: id, nick, num: "1", banido: false, finalizado: false, decisao_final: "", total: 3, reporters: 2, toxi: 2, anti: 1,
  sem_veredito: 0, partidas, ...extra,
});
const semana = (nome: string, extra: object = {}) => ({ nome, situacao: null, jogadores: 1, partidas: 1, reports: 3, sem_veredito: 0, ignorados: 0, ...extra });
const veredito = { id_gc: "111", partida: "9000001", decisao: "Cartão 1", texto: "xingou", provas: ["https://prova.exemplo.test/a"], quando: "26/11/2026 14:00" };

function rotas(extra: Rotas = {}, ps: Partida[] = [partida()]): Rotas {
  return {
    semanas: () => ({ ok: true, semanas: [semana("Semana 97"), semana("Semana 98", { situacao: "extraida", ignorados: 3 })] }),
    linhas: (p) => ({ ok: true, semana: p.semana, jogadores: [jogador("111", p.semana === "Semana 98" ? "NickNovo" : "NickVelho", ps)] }),
    vereditos: (p) => ({ ok: true, semana: p.semana, vereditos: [veredito], rascunhos: [], finais: [] }),
    ...extra,
  };
}

async function abrirJogador() {
  fireEvent.click(await screen.findByRole("option", { name: /Nº 1/ }));
  return screen.getByRole("article", { name: "Jogador aberto" });
}

const escrever = vi.fn(async (_t: string) => {});
beforeEach(() => { localStorage.clear(); escrever.mockClear(); Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: escrever } }); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Replay GC > Semana: o que aparece", () => {
  it("é a tela de replay/semana, abre na última semana da planilha e diz em uma linha o que fica fora", async () => {
    expect(TELAS["replay/semana"]).toBe(TelaSemana);
    const { cliente, chamadas } = falso(rotas());
    const ler = cliente.ler;                                   // Replay fechado para a página: cai na tela do app
    cliente.ler = ((r: string, p?: object) => r === "/api/replay/estado" ? Promise.reject(new ErroApi(502, "nao_e_o_replay")) : ler(r, p as never)) as ClienteApi["ler"];
    const s = acharSecao("replay");
    render(<ClienteContexto.Provider value={cliente}><Pagina secao={s} sub={acharSub(s, "semana")} aoEscolher={() => {}} /></ClienteContexto.Provider>);
    expect(await screen.findByText("Falta gravar na planilha")).toBeTruthy();
    expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("Semana 98");
    expect(screen.queryByText(/Replay clássico/)).toBeNull();
    expect(screen.getByText(/3 de cheat e smurf fora/)).toBeTruthy();
    // "Falta gravar" só depende de `semanas`; linhas e vereditos são pedidos num efeito depois desse desenho
    await screen.findByRole("option", { name: /Nº 1/ });
    expect(chamadas.map((c) => c[0]).sort()).toEqual(["linhas", "semanas", "vereditos"]);
  });

  it("não há link nem ação, e abrir a tela não escreve nada", async () => {
    const { cliente } = falso(rotas({}, [partida({ limpa: true })]));
    const { container } = abrirTela(cliente);
    await abrirJogador();
    await screen.findByRole("button", { name: "Copiar report" });
    const nomes = screen.getAllByRole("button").map((b) => b.textContent);
    expect(nomes.sort()).toEqual(["Abrir a planilha", "Abrir perfil na GC", "Atualizar", "Atualizar a fila", "Baixar as demos da semana", "Baixar as demos deste jogador",
      "Copiar report", "Extrair", "Finalizar jogador", "Gravar na planilha", "Limpar as demos da semana", "Limpar as demos deste jogador", "Mudar veredito", "Ver resumo",
      "Nome no quadro do time", "Punir este jogador"].sort());
    expect(container.querySelector("a, iframe")).toBeNull();
    expect(screen.getByRole("article", { name: "Jogador aberto" }).querySelector("form, textarea, input:not([type=checkbox])")).toBeNull();
    expect((cliente.ler as ReturnType<typeof vi.fn>).mock.calls.map(([r]) => r).filter((r) => /replay\/(?!estado)/.test(r))).toEqual([]);
    expect(cliente.agir).not.toHaveBeenCalled();
  });

  it("nick e ID só aparecem no jogador aberto", async () => {
    abrirTela(falso(rotas()).cliente);
    await screen.findByRole("option", { name: /Nº 1/ });
    expect(screen.queryByText(/NickNovo/)).toBeNull();
    expect(screen.queryByText("111")).toBeNull();
    const d = await abrirJogador();
    expect(within(d).getByRole("heading", { name: "NickNovo" })).toBeTruthy();
    expect(within(d).getByText("111")).toBeTruthy();
  });

  it("dado do report é texto: sem HTML injetado e sem link, mesmo em prova http ou javascript:", async () => {
    const mau = "<img src=x onerror=alert(1)>";
    const { cliente } = falso(rotas({
      linhas: (p) => ({ ok: true, semana: p.semana, jogadores: [jogador("111", mau, [partida({ conferencia: [mau] })])] }),
      vereditos: (p) => ({ ok: true, semana: p.semana, finais: [],
        vereditos: [{ ...veredito, texto: "<a href='http://mau.test'>clique</a>", provas: ["javascript:alert(1)", "http://mau.test/x"] }],
        rascunhos: [{ partida: "9000001", id_gc: "333", nome: mau, texto: mau, provas: [] }] }),
    }));
    const { container } = abrirTela(cliente);
    await abrirJogador();
    expect(await screen.findByText("http://mau.test/x")).toBeTruthy();
    expect(screen.getByRole("heading", { name: mau })).toBeTruthy();
    expect(container.querySelector("img, a, script, [href]")).toBeNull();
  });

  it("monta o Copiar report como o clássico, com os reporters sem repetir", async () => {
    abrirTela(falso(rotas()).cliente);
    await abrirJogador();
    fireEvent.click(await screen.findByRole("button", { name: "Copiar report" }));
    await screen.findByRole("button", { name: "Copiado" });
    expect(escrever).toHaveBeenCalledWith("https://prova.exemplo.test/a - xingou - Partida 9000001 - Reportado por 222, 555");
    expect(textoReport(partida(), { ...veredito, provas: [], texto: "" })).toBe("Cartão 1 - Partida 9000001 - Reportado por 222, 555");
  });

  it("se a cópia falhar, não diz Copiado e mostra o texto", async () => {
    escrever.mockRejectedValueOnce(new Error("negado"));
    abrirTela(falso(rotas()).cliente);
    await abrirJogador();
    fireEvent.click(await screen.findByRole("button", { name: "Copiar report" }));
    const caixa = await screen.findByRole("textbox", { name: /Não consegui copiar/ });
    expect((caixa as HTMLTextAreaElement).value).toContain("Partida 9000001");
    expect(screen.queryByRole("button", { name: "Copiado" })).toBeNull();
  });

  it("mostra round + 1, mapa do replay quando a planilha não tem, avisos e quem mais jogou", async () => {
    const { cliente } = falso(rotas({
      vereditos: (p) => ({ ok: true, semana: p.semana, vereditos: [], finais: [], rascunhos: [
        { partida: "9000001", id_gc: "111", nome: "NickNovo", texto: "frase pronta", provas: [] },
        { partida: "9000001", id_gc: "333", nome: "Colega", texto: "também xingou", provas: [] },
        { partida: "9000999", id_gc: "444", nome: "DeOutraPartida", texto: "não", provas: [] }] }),
    }, [partida({ tem_veredito: false, decisao: "", mapa: "(sem mapa)", mapa_replay: "de_nuke", conferencia: ["Mapa diferente."], sem_log: true })]));
    abrirTela(cliente);
    const d = await abrirJogador();
    expect(await within(d).findByText("Também nesta partida")).toBeTruthy();
    expect(within(d).getByText("Colega")).toBeTruthy();
    expect(within(d).queryByText("DeOutraPartida")).toBeNull();
    expect(within(d).getByText("frase pronta")).toBeTruthy();
    expect(within(d).getByText("Sem veredito")).toBeTruthy();
    expect(within(d).getByText(/Nuke · reportado 3 vezes/)).toBeTruthy();
    expect(within(d).getByText("Conferir ID e demo:")).toBeTruthy();
    expect(within(d).getByText("Sem log do admin.")).toBeTruthy();
    const rounds = within(d).getAllByRole("row").slice(1).map((r) => r.children[3].textContent);
    expect(rounds).toEqual(["5", "x", "1"]);
    expect(roundTela("")).toBe("?");
    expect(mapaTela({ mapa: "(sem mapa)", mapa_replay: "" })).toBe("Mapa não informado");
    expect(["Nada", "Alerta", "Cartão 2", "Cartão 3", "Ban"].map(tomDaDecisao)).toEqual(["nada", "alerta", "cartao", "forte", "ban"]);
  });
});

describe("Replay GC > Semana: erro nunca vira vazio nem dado velho", () => {
  const vazio = /não tem nenhuma semana|Nenhum report|Escolha um jogador/;

  it.each([
    [404, "sem_planilha", /Nenhuma planilha neste PC/],
    [503, "planilha_ilegivel", /sendo gravada ou está com defeito/],
    [503, "dados_ilegiveis", /Erro de leitura\. Tente de novo/],
    [503, "replay_ausente", /Não achei o Replay GC/],
  ])("semanas %i %s é erro", async (status, codigo, frase) => {
    abrirTela(falso(rotas({ semanas: erro(status, codigo) })).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByText(vazio)).toBeNull();
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("resposta 200 sem o formato esperado é erro (nas três leituras)", async () => {
    for (const ruim of [{ semanas: () => ({}) }, { linhas: () => ({}) }, { linhas: (p: Record<string, unknown>) => ({ ok: true, semana: p.semana }) }] as unknown as Rotas[]) {
      abrirTela(falso(rotas(ruim)).cliente);
      expect((await screen.findByRole("alert")).textContent).toMatch(/resposta não é a que a tela pediu/);
      expect(screen.queryByText(vazio)).toBeNull();
      cleanup();
    }
    abrirTela(falso(rotas({ vereditos: () => ({}) })).cliente);
    const d = await abrirJogador();
    expect(await within(d).findByText(/Detalhe não lido/)).toBeTruthy();
    expect(within(d).queryByText("Sem veredito")).toBeNull();
  });

  it("linhas ou vereditos de outra semana são recusados", async () => {
    abrirTela(falso(rotas({ linhas: () => ({ ok: true, semana: "Semana 97", jogadores: [jogador("111", "NickVelho", [partida()])] }) })).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(/não é a que a tela pediu/);
    expect(screen.queryByRole("option", { name: /Nº 1/ })).toBeNull();
    cleanup();
    abrirTela(falso(rotas({ vereditos: () => ({ ok: true, semana: "Semana 97", vereditos: [veredito], rascunhos: [], finais: [] }) })).cliente);
    await abrirJogador();
    expect((await screen.findByRole("alert")).textContent).toMatch(/não é a que a tela pediu/);
    expect(screen.queryByRole("button", { name: "Copiar report" })).toBeNull();
  });

  it("Atualizar com erro tira a lista antiga", async () => {
    let vez = 0;
    abrirTela(falso(rotas({ linhas: (p) => { if (++vez > 1) throw new ErroApi(503, "planilha_ilegivel");
      return { ok: true, semana: p.semana, jogadores: [jogador("111", "NickNovo", [partida()])] }; } })).cliente);
    await abrirJogador();
    fireEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Tente de novo/);
    expect(screen.queryByText("NickNovo")).toBeNull();
    expect(screen.queryByRole("option", { name: /Nº 1/ })).toBeNull();
  });

  it("ao trocar de semana, a anterior some na hora, o jogador fecha e a resposta atrasada é descartada", async () => {
    let soltar: (v: unknown) => void = () => {};
    const { cliente } = falso(rotas({
      linhas: (p) => p.semana === "Semana 98"
        ? { ok: true, semana: p.semana, jogadores: [jogador("111", "NickNovo", [partida()])] }
        : new Promise((r) => { soltar = r; }),
    }));
    abrirTela(cliente);
    await abrirJogador();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "Semana 97" } });
    expect(screen.queryByText("NickNovo")).toBeNull();
    expect(screen.queryByRole("option", { name: /Nº 1/ })).toBeNull();
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "Semana 98" } });
    await screen.findByRole("option", { name: /Nº 1/ });
    expect(screen.getByText("Escolha um jogador.")).toBeTruthy();
    soltar({ ok: true, semana: "Semana 97", jogadores: [jogador("999", "Atrasado", [partida()], { num: "7" })] });
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByRole("option", { name: /Nº 7/ })).toBeNull();
    expect(screen.getByRole("option", { name: /Nº 1/ })).toBeTruthy();       // a atrasada não apaga a atual
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("o que foi lido para uma chave nunca é devolvido para outra, nem no primeiro desenho", async () => {
    const vistos: [string, string | undefined][] = [];
    const { result, rerender } = renderHook(({ chave }) => {
      const r = useLeituraDaChave(async () => chave, chave);
      vistos.push([chave, r.dados]);
      return r;
    }, { initialProps: { chave: "A" } });
    await waitFor(() => expect(result.current.dados).toBe("A"));
    rerender({ chave: "B" });
    await waitFor(() => expect(result.current.dados).toBe("B"));
    expect(vistos.filter(([chave, dados]) => dados !== undefined && dados !== chave)).toEqual([]);
  });

  it("vereditos ilegíveis não viram 'Sem veredito'", async () => {
    abrirTela(falso(rotas({ vereditos: erro(503, "vereditos_ilegiveis") }, [partida({ tem_veredito: false, decisao: "" })])).cliente);
    const d = await abrirJogador();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Não consegui ler os vereditos/);
    expect(within(d).getByText("Veredito: não consegui ler.")).toBeTruthy();
    expect(within(d).queryByText("Sem veredito")).toBeNull();
  });

  it.each([
    ["decisão diferente", partida({ decisao: "Ban" }), [veredito]],
    ["veredito sumiu", partida(), []],
    ["veredito apareceu", partida({ tem_veredito: false, decisao: "" }), [veredito]],
    ["veredito de outro jogador", partida(), [{ ...veredito, id_gc: "333" }]],
  ])("leituras que não batem (%s) não oferecem cópia", async (_n, p, vs) => {
    abrirTela(falso(rotas({ vereditos: (q) => ({ ok: true, semana: q.semana, vereditos: vs, rascunhos: [], finais: [] }) }, [p])).cliente);
    await abrirJogador();
    expect((await screen.findByRole("alert")).textContent).toMatch(/mudou durante a leitura/);
    expect(screen.queryByRole("button", { name: "Copiar report" })).toBeNull();
    expect(screen.queryByText("Sem veredito")).toBeNull();
  });

  it("situação ilegível e avisos ilegíveis aparecem como erro", async () => {
    abrirTela(falso(rotas({ semanas: () => ({ ok: true, semanas: [semana("Semana 98", { situacao: "ilegivel" })] }) },
      [partida({ info_ilegivel: true })])).cliente);
    await abrirJogador();
    const textos = screen.getAllByRole("alert").map((a) => a.textContent).join(" | ");
    expect(textos).toMatch(/não li a situação da semana/);
    expect(textos).toMatch(/não li os avisos desta partida/);
  });

  it("só uma planilha lida e sem linhas diz que não há semana", async () => {
    abrirTela(falso({ semanas: () => ({ ok: true, semanas: [] }) }).cliente);
    expect(await screen.findByText("A planilha não tem nenhuma semana.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("Replay GC > Semana: Ver resumo", () => {
  const resumo = (id: string) => ({
    ok: true, partida: id, mapa: "de_mirage", limpo_em: "20/11/2026 10:00",
    reports: [{ por: "ReporterUm", reportado: "NickNovo", motivo: "TOXICIDADE", round: "4", data: "x" }],
    jogadores: [{ j: "J1", nome: "NickNovo", id_gc: "111" }, { j: "J2", nome: "Colega", id_gc: "333" }],
    falas: [{ j: "J1", linhas: [{ ini: 72, fim: 75, texto: "fala falsa" }] }],
    chat: [{ tick: 640, j: "", nome: "Visitante", time: true, texto: "oi" }],
    tks: [{ tick: 1280, autor: "J1", vitima: "J2", arma: "ak47" }],
    saidas: [{ tick: 1920, j: "J2", motivo: "caiu" }],
  });

  it("só lê quando pedem e mostra falas, chat, TK e saídas", async () => {
    const { cliente, chamadas } = falso(rotas({ resumo: (p) => resumo(String(p.partida)) }, [partida({ limpa: true })]));
    abrirTela(cliente);
    await abrirJogador();
    expect(chamadas.some((c) => c[0] === "resumo")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Ver resumo" }));
    const r = await screen.findByRole("region", { name: "Resumo da partida 9000001" });
    const t = r.textContent ?? "";
    for (const pedaco of ["round 5", "01:12  fala falsa", "00:10  Visitante (time): oi", "00:20  NickNovo matou Colega (ak47)", "00:30  Colega caiu"]) {
      expect(t).toContain(pedaco);
    }
    expect(chamadas[chamadas.length - 1]).toEqual(["resumo", { partida: "9000001" }]);
  });

  it("resumo ilegível ou de outra partida é erro", async () => {
    for (const [f, frase] of [[erro(503, "resumo_ilegivel"), /Não consegui ler o resumo/], [() => resumo("9000002"), /não é a que a tela pediu/]] as const) {
      abrirTela(falso(rotas({ resumo: f }, [partida({ limpa: true })])).cliente);
      await abrirJogador();
      fireEvent.click(screen.getByRole("button", { name: "Ver resumo" }));
      await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(frase));
      expect(screen.queryByRole("region", { name: /Resumo/ })).toBeNull();
      cleanup();
    }
  });

  it("partida que não está limpa não tem Ver resumo", async () => {
    abrirTela(falso(rotas()).cliente);
    await abrirJogador();
    expect(screen.queryByRole("button", { name: "Ver resumo" })).toBeNull();
  });
});

describe("Replay GC > Semana: ordem e semana aberta como no clássico", () => {
  // ordem em que a planilha devolve: não é a numérica
  const NOMES = ["Semana 19", "Semana 2", "Semana 9", "Semana 16"];
  const emOrdem = (nomes: () => string[]) => rotas({
    semanas: () => ({ ok: true, semanas: nomes().map((n) => semana(n)) }),
    linhas: (p) => ({ ok: true, semana: p.semana, jogadores: [jogador("111", `Nick ${p.semana}`, [partida()])] }),
  });
  const caixa = () => screen.getByRole("combobox") as HTMLSelectElement;

  it("lista sem reordenar e abre a última", async () => {
    const { cliente, chamadas } = falso(emOrdem(() => NOMES));
    abrirTela(cliente);
    await screen.findByRole("option", { name: /Nº 1/ });
    expect([...caixa().options].map((o) => o.value)).toEqual(NOMES);
    expect(caixa().value).toBe("Semana 16");
    expect(chamadas.filter((c) => c[0] !== "semanas").map((c) => c[1].semana)).toEqual(["Semana 16", "Semana 16"]);
  });

  it("Atualizar mantém a escolha do staff, mesmo com semana nova no fim", async () => {
    let nomes = NOMES;
    abrirTela(falso(emOrdem(() => nomes)).cliente);
    await screen.findByRole("option", { name: /Nº 1/ });
    fireEvent.change(caixa(), { target: { value: "Semana 2" } });
    await screen.findByRole("option", { name: /Nº 1/ });
    nomes = [...NOMES, "Semana 20"];
    fireEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    await screen.findByRole("option", { name: "Semana 20" });
    expect(caixa().value).toBe("Semana 2");
    expect(within(await abrirJogador()).getByRole("heading", { name: "Nick Semana 2" })).toBeTruthy();
  });

  it("se a semana escolhida sumir, abre a última e o jogador dela não passa para a outra", async () => {
    let nomes = NOMES;
    abrirTela(falso(emOrdem(() => nomes)).cliente);
    await screen.findByRole("option", { name: /Nº 1/ });
    fireEvent.change(caixa(), { target: { value: "Semana 2" } });
    await abrirJogador();
    nomes = NOMES.filter((n) => n !== "Semana 2");
    fireEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    await screen.findByText("Escolha um jogador.");
    expect(caixa().value).toBe("Semana 16");
    expect(screen.queryByText(/Nick Semana/)).toBeNull();
  });

  it("o item da lista separa reports e partidas", async () => {
    abrirTela(falso(rotas()).cliente);
    const item = await screen.findByRole("option", { name: /Nº 1/ });
    expect(item.querySelector(".item-passo")!.textContent).toBe("3 reports · 1 partida");
  });
});
