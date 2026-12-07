import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaComparar from "../smurf/TelaComparar";
import { problemaEntradas } from "../smurf/dados";

// Servidor falso nos formatos do Garga (smurf) e do Replay (smurf_voz). Steam falsos.
const S = ["76561198000000001", "76561198000000002", "76561198000000003"];

const conta = (nick: string, steam: string) =>
  ({ steam, emac: { nick, gc_id: "9000001" }, admin: { banido: false }, falhas: [], lido_em: "10:00:00" });

const sinal = (id: string, rotulo: string, estado: string, forca = "nenhum", porque = "") => ({ id, rotulo, estado, forca, porque });

function faixaConta(pares: [string, string][], hwidForte = false) {
  return { estado: "pronto", pares: pares.map(([a, b]) => ({ a, b, faixa: "conta", forca: hwidForte ? "forte" : "nenhum",
    porque: `Conta ${a}×${b}`, sinais: [sinal("hwid", "HWID", hwidForte ? "sim" : "nao", hwidForte ? "forte" : "nenhum"),
                                        sinal("email", "E-mail", "nao_consegui_ler", "nenhum", "O app não lê e-mail.")] })) };
}

function faixaJogo(pares: [string, string][], compartilham: string[] = []) {
  return { estado: "pronto", pares: pares.map(([a, b]) => ({ a, b, faixa: "jogo", forca: "fraco", porque: `Jogo ${a}×${b}`,
    sinais: [sinal("mesmo_horario_partidas_diferentes", "Mesmo horário em partidas diferentes",
                   compartilham.includes(a + b) ? "sim" : "nao", compartilham.includes(a + b) ? "forte" : "nenhum")] })) };
}

type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;

function falso(rotas: Partial<Rotas> = {}) {
  const chamadas: [string, Record<string, unknown>][] = [];
  const base: Rotas = {
    "smurf/par_estado": () => ({ estado: "pronto", id: 7, steams: S.slice(0, 2), contas: { A: conta("Principal", S[0]), B: conta("Segunda", S[1]) } }),
    "smurf/conta_faixa": () => faixaConta([["A", "B"]], true),
    "smurf/jogo_ler": () => ({ ok: true, iniciado: true }),
    "smurf/jogo_estado": () => ({ estado: "pronto" }),
    "smurf/jogo_faixa": () => faixaJogo([["A", "B"]], ["AB"]),
    "smurf/voz_faixa": () => ({ estado: "nao_consegui_ler", porque: "Voz chega no passo 2", pares: [] }),
    "smurf_voz/estado": () => ({ comparacoes: [] }),
  };
  const todas = { "ferramentas_scanner/estado": () => ({ estado: "parado", codigo: "", feitos: 0, total: 0, contas: 0, mensagem: "" }), ...base, ...rotas } as Rotas;
  const cliente: ClienteApi = {
    abrirSessao: async () => true,
    temSessao: () => true,
    ler: vi.fn(async (rota: string, params: Record<string, unknown> = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, params]);
      if (!todas[nome]) throw new ErroApi(404, "nao_encontrado");
      return todas[nome](params);
    }) as ClienteApi["ler"],
    agir: vi.fn(async () => { throw new Error("nenhuma ação nesta tela"); }) as ClienteApi["agir"],
    sair: () => {},
  };
  return { cliente, chamadas };
}

/** A varredura que termina na hora e não traz fichas (a leitura do par é o que se testa aqui). */
const varreu = {
  "ferramentas_scanner/estado": () => ({ estado: "pronto", codigo: "", feitos: 0, total: 0, contas: 0, mensagem: "" }),
  "ferramentas_scanner/iniciar": () => ({}),
  "ferramentas_scanner/contas": () => { throw new ErroApi(409, "sem_resultado"); },
  "ferramentas_scanner/resumo": () => { throw new ErroApi(409, "sem_resultado"); },
};
const digitar = async (texto: string) => {
  fireEvent.change(screen.getByRole("textbox"), { target: { value: texto } });
  await waitFor(() => expect((screen.getByRole("button", { name: /Comparar/ }) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(screen.getByRole("button", { name: /Comparar/ }));
};

const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Smurf > Comparar contas: o caso já aberto no app", () => {
  it("mostra as contas em cima e as 3 faixas lado a lado com força e porquê", async () => {
    const { cliente } = falso();
    com(cliente, <TelaComparar intervaloMs={5} />);
    const contas = await screen.findByLabelText("Contas do caso");
    expect(within(contas).getByText("Principal")).toBeTruthy();
    expect(within(contas).getByText("Segunda")).toBeTruthy();
    await screen.findByText("Conta A×B");
    expect(within(screen.getByLabelText("Faixa Conta")).getAllByText("Forte").length).toBeGreaterThan(0);
    await screen.findByText("Jogo A×B");
    expect(within(screen.getByLabelText("Faixa Voz")).getByText("Não consegui ler")).toBeTruthy();
    expect(within(screen.getByLabelText("Faixa Conta")).getByText("Não consegui ler")).toBeTruthy();      // e-mail
  });

  it("HWID forte avisa que basta para abrir o caso", async () => {
    const { cliente } = falso();
    com(cliente, <TelaComparar intervaloMs={5} />);
    expect(await screen.findByText(/HWID forte entre A e B/)).toBeTruthy();
  });

  it("mesmo horário em partidas diferentes vira COMPARTILHAMENTO, separado de smurf", async () => {
    const { cliente } = falso();
    com(cliente, <TelaComparar intervaloMs={5} />);
    expect(await screen.findByText("Compartilhamento de conta, não smurf.")).toBeTruthy();
    expect(within(screen.getByLabelText("Faixa Jogo")).getByText("Compartilhamento")).toBeTruthy();
  });

  it("sem HWID forte nem horário sobreposto, nada de destaque", async () => {
    const { cliente } = falso({ "smurf/conta_faixa": () => faixaConta([["A", "B"]]), "smurf/jogo_faixa": () => faixaJogo([["A", "B"]]) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    await screen.findByText("Jogo A×B");
    expect(screen.queryByText(/HWID forte/)).toBeNull();
    expect(screen.queryByText(/Compartilhamento de conta/)).toBeNull();
  });

  it("sem caso aberto mostra só o formulário", async () => {
    const { cliente, chamadas } = falso({ "smurf/par_estado": () => ({ estado: "parado", contas: {} }) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    await waitFor(() => expect(chamadas).toHaveLength(2));
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByLabelText("Contas do caso")).toBeNull();
    expect(screen.queryByText(/Último caso aberto/)).toBeNull();
    expect(screen.getByRole("textbox")).toBeTruthy();
    expect(chamadas.map(([n]) => n).sort()).toEqual(["ferramentas_scanner/estado", "smurf/par_estado"]);          // abrir a tela não abre conta nova
  });

  it("caso ainda sendo lido aparece quando fica pronto, avisando que é o anterior", async () => {
    let vez = 0;
    const pronto = { estado: "pronto", id: 7, steams: S.slice(0, 2), contas: { A: conta("Principal", S[0]), B: conta("Segunda", S[1]) } };
    const { cliente } = falso({ "smurf/par_estado": () => (++vez < 3 ? { estado: "buscando" } : pronto) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    expect(within(await screen.findByLabelText("Contas do caso")).getByText("Principal")).toBeTruthy();
    expect(screen.getByText(/Último caso aberto no app/)).toBeTruthy();
  });

  it("falha ao ler o caso aberto é dita, sem inventar caso", async () => {
    const { cliente } = falso({ "smurf/par_estado": () => { throw new ErroApi(500, "x"); } });
    com(cliente, <TelaComparar intervaloMs={5} />);
    expect((await screen.findByRole("alert")).textContent).toBe("Não consegui ler o caso já aberto.");
    expect(screen.queryByLabelText("Contas do caso")).toBeNull();
  });

  it("pediu outra comparação: o caso anterior, que chega atrasado, não aparece", async () => {
    let soltar: (v: unknown) => void = () => {};
    let vez = 0;
    const { cliente } = falso({ ...varreu, "smurf/comparar_abrir": () => ({ ok: true }),
      "smurf/par_estado": () => (++vez === 1 ? new Promise((r) => { soltar = r; }) : { estado: "buscando" }) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    await digitar([S[1], S[2]].join(String.fromCharCode(10)));
    soltar({ estado: "pronto", id: 7, steams: S.slice(0, 2), contas: { A: conta("Principal", S[0]), B: conta("Segunda", S[1]) } });
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByLabelText("Contas do caso")).toBeNull();
  });

  it("sem a marca do par, Punir fica desligado; sem Sim/Não e nenhuma ação chamada", async () => {
    const { cliente, chamadas } = falso();
    com(cliente, <TelaComparar intervaloMs={5} />);
    await screen.findByText("Jogo A×B");
    expect((screen.getByRole("button", { name: /Punir/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Releia o par para punir por aqui.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^(Sim|Não)$/ })).toBeNull();
    expect(cliente.agir).not.toHaveBeenCalled();
    expect(chamadas.some(([n]) => /punir|marcar|preparar|iniciar|baixar/.test(n))).toBe(false);
  });
});

describe("Faixa de voz", () => {
  const cmp = { id: "c1", criada: 10, expira_em_s: 3600, perfis: [
    { letra: "A", estado: "pronta", tem_audio: true, partidas: [{ lobby: "1", mapa: "Mirage", data: "01/11/2026", estado: "pronta" }] },
    { letra: "B", estado: "pronta", tem_audio: false, partidas: [{ lobby: "2", mapa: "Inferno", data: "01/10/2026", estado: "vencida", msg: "Passou dos 7 dias" }] },
  ] };

  it("sem comparação diz que criar chega no passo 8", async () => {
    const { cliente } = falso();
    com(cliente, <TelaComparar intervaloMs={5} />);
    expect(await screen.findByText(/Nenhuma comparação de voz destas contas/)).toBeTruthy();
  });

  it("Ouvir pede o áudio da ficha pela letra e toca pela URL do servidor", async () => {
    const { cliente, chamadas } = falso({
      "smurf_voz/estado": () => ({ comparacoes: [cmp] }),
      "smurf_voz/audio": () => ({ arquivo: "abcdefgh12", caso: "c1", url: "/arquivo/abcdefgh12?t=tok-arquivo", expira_em: 1 }),
    });
    const { container } = com(cliente, <TelaComparar intervaloMs={5} />);
    const a = await screen.findByLabelText("Voz A");
    expect(within(screen.getByLabelText("Voz B")).getByText("Passou dos 7 dias")).toBeTruthy();
    expect(screen.getByText(/Apaga sozinha em 60 min/)).toBeTruthy();
    fireEvent.click(within(a).getByRole("button", { name: /Ouvir/ }));
    await waitFor(() => expect(container.querySelector("audio")?.getAttribute("src")).toBe("/arquivo/abcdefgh12?t=tok-arquivo"));
    expect(chamadas.find(([n]) => n === "smurf_voz/audio")?.[1]).toEqual({ da_ficha: true, comparacao: "c1", letra: "A", nome: "perfil" });
    expect(chamadas.find(([n]) => n === "smurf_voz/estado")?.[1]).toEqual({ da_ficha: true });
  });

  it("URL de áudio fora de /arquivo/ não toca", async () => {
    const { cliente } = falso({
      "smurf_voz/estado": () => ({ comparacoes: [cmp] }),
      "smurf_voz/audio": () => ({ url: "https://evil.example/a.mp3" }),
    });
    const { container } = com(cliente, <TelaComparar intervaloMs={5} />);
    fireEvent.click(within(await screen.findByLabelText("Voz A")).getByRole("button", { name: /Ouvir/ }));
    expect(await screen.findByText("Não consegui abrir o áudio.")).toBeTruthy();
    expect(container.querySelector("audio")).toBeNull();
  });
});

describe("Smurf > Comparar contas", () => {
  const tres = { estado: "pronto", id: null, steams: S, contas: { A: conta("Um", S[0]), B: conta("Dois", S[1]), C: conta("Tres", S[2]) } };

  it("aceita de 2 a 6 contas, sem repetida", () => {
    expect(problemaEntradas(["x", ""])).not.toBe("");
    expect(problemaEntradas(["x", "X"])).not.toBe("");
    expect(problemaEntradas(["a", "b"])).toBe("");
    expect(problemaEntradas(["a", "b", "c", "d", "e", "f", "g"])).not.toBe("");
  });

  it("até 6 contas num campo só; varre e depois lê o par, com as entradas limpas", async () => {
    const { cliente, chamadas } = falso({ ...varreu, "smurf/comparar_abrir": () => ({ ok: true, iniciado: true }), "smurf/par_estado": () => tres,
      "smurf/conta_faixa": () => faixaConta([["A", "B"], ["A", "C"], ["B", "C"]]),
      "smurf/jogo_faixa": () => faixaJogo([["A", "B"], ["A", "C"], ["B", "C"]], ["BC"]) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    expect(screen.getAllByRole("textbox")).toHaveLength(1);
    await digitar(`  ${S[0]} 
${S[1]}
gc:9000003`);
    await screen.findByText("Conta A×B");
    expect(chamadas.find(([n]) => n === "smurf/comparar_abrir")?.[1]).toEqual({ entradas: [S[0], S[1], "gc:9000003"] });
    // três contas: escolhe o par; o par B×C traz o compartilhamento
    const abas = screen.getByRole("tablist", { name: "Par de contas" });
    expect(within(abas).getAllByRole("tab").map((t) => t.textContent)).toEqual(["A × B", "A × C", "B × C"]);
    expect(screen.queryByText(/Compartilhamento de conta/)).toBeNull();
    fireEvent.click(within(abas).getByRole("tab", { name: "B × C" }));
    expect(screen.getByText("Conta B×C")).toBeTruthy();
    expect(screen.getByText("Compartilhamento de conta, não smurf.")).toBeTruthy();
  });

  it("não mostra a leitura de um par da lista como se fosse a comparação", async () => {
    const { cliente } = falso({ ...varreu, "smurf/comparar_abrir": () => ({ ok: true }),
      "smurf/par_estado": () => ({ ...tres, id: 5, steams: S.slice(0, 2) }) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    await digitar([S[0], S[1]].join(String.fromCharCode(10)));
    await new Promise((r) => setTimeout(r, 60));
    expect(screen.queryByLabelText("Contas do caso")).toBeNull();
    expect(screen.getByRole("button", { name: /Lendo/ })).toBeTruthy();
  });

  it("nada do que foi digitado vai para o localStorage", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    const { cliente } = falso({ ...varreu, "smurf/comparar_abrir": () => ({ ok: true }), "smurf/par_estado": () => ({ ...tres, steams: S.slice(0, 2), contas: { A: conta("Um", S[0]), B: conta("Dois", S[1]) } }) });
    com(cliente, <TelaComparar intervaloMs={5} />);
    await digitar([S[0], S[1]].join(String.fromCharCode(10)));
    await screen.findByText("Conta A×B");
    expect(grava).not.toHaveBeenCalled();
  });
});


describe("Comparar contas: a letra nunca vale para duas contas", () => {
  const ficha = (letra: string, steam: string) => ({ letra, nick: `Nick ${steam.slice(-1)}`, steam_id: steam, gc_id: "", login_steam: "", criado_em: "",
    horas_cs: "", verificado: false, assinante: "Não", ban: null, partidas_meses: [], contas_ligadas: 0, voz: { texto: "", confirmados: 0 } });
  const varridas = (steams: string[]) => ({
    "ferramentas_scanner/estado": () => ({ estado: "pronto", codigo: "", feitos: 2, total: 2, contas: steams.length, mensagem: "" }),
    "ferramentas_scanner/contas": () => ({ contas: steams.map((s, i) => ficha("AB"[i], s)) }),
    "ferramentas_scanner/resumo": () => ({ batem: { windows: 0, hardware: 0, pc: 0, voz: 0 }, texto: "resumo", vinculos: [],
      ligadas: { grupo: 0, recentes: 0, lidas: 0, pendentes: 0, pendentes_recentes: 0, sugestao: 0, meses: 3 } }),
  });
  const aviso = /As letras da varredura acima não são as do caso/;

  it.each<[string, string[]]>([["ordem trocada", [S[1], S[0]]], ["uma conta faltou na varredura", [S[1]]]])("%s: avisa e mostra a ficha do caso", async (_n, steams) => {
    com(falso(varridas(steams)).cliente, <TelaComparar intervaloMs={5} />);
    expect(await screen.findByText(aviso)).toBeTruthy();
    expect(document.querySelector("section.fichas")).toBeTruthy();
  });

  it("mesma ordem: sem aviso e sem repetir a ficha", async () => {
    com(falso(varridas([S[0], S[1]])).cliente, <TelaComparar intervaloMs={5} />);
    await screen.findByLabelText("Contas do caso");
    await waitFor(() => expect(document.querySelector("section.fichas")).toBeNull());
    expect(screen.queryByText(aviso)).toBeNull();
  });
});
