import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { AVISO_QUADRO } from "../replay/Julgar";
import PartidaAvulsa, { idsDePartida } from "../replay/PartidaAvulsa";
import TelaSemana from "../reports/TelaSemana";
import TelaVozes, { problemaPerfis } from "../smurf/TelaVozes";

// Servidor falso no formato de app_unico/secoes/replay (LEIAME). Só dados inventados.
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

const parado = { ok: true, versao: "1", pausada: false, atual: null, fila: [], feitas: [], prontas: {}, limpas: [], disco: {} };
const andamento = (extra: P = {}) =>
  ({ id: "9000001", tipo: "partida", etapa: "Baixando a demo", pct: 40, pronto: false, fim: false, erro: null, aviso: null, ...extra });
const rodando = { ...parado, atual: andamento(), fila: [{ id: "9000001", tipo: "partida" }, { id: "9000002", tipo: "partida" }] };
const ok = () => ({ ok: true });

function falso(rotas: Rotas = {}) {
  const r: Rotas = { "replay/estado": () => parado, ...rotas };
  const chamadas: [string, P][] = [];
  const agir = vi.fn(async () => { throw new Error("nada de ação"); });
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, params]);
      if (!r[nome]) throw new ErroApi(404, "nao_encontrado");
      return r[nome](params);
    }) as ClienteApi["ler"],
    agir: agir as unknown as ClienteApi["agir"],
  };
  const leituras = ["replay/estado", "replay/smurf_estado", "replay/smurf_audio"];
  const escritas = () => chamadas.filter(([n]) => n.startsWith("replay/") && !leituras.includes(n));
  return { cliente, chamadas, escritas, agir };
}

const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);
const botao = (nome: string | RegExp) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
const campo = (nome: string | RegExp) => screen.getByLabelText(nome) as HTMLInputElement;
const mudar = (nome: string | RegExp, value: string) => fireEvent.change(campo(nome), { target: { value } });
const pausa = (ms = 20) => act(() => new Promise<void>((r) => setTimeout(r, ms)));
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); });

describe("Partida avulsa (E2)", () => {
  it("só aceita IDs de partida", () => {
    expect(idsDePartida("9000001, 9000002 9000001")).toEqual(["9000001", "9000002"]);
    for (const ruim of ["", "123", "abc", "9000001 x", "https://exemplo.invalid/9000001", "1234567890123"]) {
      expect(idsDePartida(ruim), ruim).toBeNull();
    }
  });

  it("abrir só lê a fila; Baixar e gerar manda os IDs, o jogador e a transcrição", async () => {
    const f = falso({ "replay/gerar": ok });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    await screen.findByText("Nada rodando agora.");
    expect(f.escritas()).toEqual([]);
    expect(botao("Baixar e gerar").disabled).toBe(true);
    mudar("ID da partida", "9000001, 9000002");
    fireEvent.click(botao("Baixar e gerar"));
    expect(await screen.findByText(/Pedido enviado ao Replay GC/)).toBeTruthy();
    mudar("Ouvir só o time de (ID GC)", "7000001");
    fireEvent.click(screen.getByRole("checkbox", { name: "Transcrever as falas" }));
    await waitFor(() => expect(botao("Baixar e gerar").disabled).toBe(false));
    fireEvent.click(botao("Baixar e gerar"));
    await waitFor(() => expect(f.escritas()).toHaveLength(2));
    expect(f.escritas()).toEqual([
      ["replay/gerar", { partidas: ["9000001", "9000002"], transcrever: true }],
      ["replay/gerar", { partidas: ["9000001", "9000002"], alvo: "7000001", transcrever: false }],
    ]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("campo errado não pede nada e dois cliques mandam um pedido só", async () => {
    const f = falso({ "replay/gerar": () => new Promise(() => {}) });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    mudar("ID da partida", "partida 1");
    fireEvent.submit(campo("ID da partida").closest("form")!);
    mudar("ID da partida", "9000001");
    mudar("Ouvir só o time de (ID GC)", "fulano");
    fireEvent.submit(campo("ID da partida").closest("form")!);
    expect(f.escritas()).toEqual([]);
    mudar("Ouvir só o time de (ID GC)", "");
    fireEvent.submit(campo("ID da partida").closest("form")!);
    fireEvent.submit(campo("ID da partida").closest("form")!);
    expect(f.escritas()).toHaveLength(1);
  });

  it.each<[string, () => unknown, RegExp]>([
    ["Replay fechado", erro(503, "replay_fechado"), /O Replay GC está fechado/],
    ["sem resposta", erro(502, "motor_sem_resposta"), /não dá para saber se foi feito/],
    ["resposta sem ok", () => ({}), /Erro de leitura/],
  ])("%s: nunca diz que foi enviado", async (_n, gerar, frase) => {
    const f = falso({ "replay/gerar": gerar });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    mudar("ID da partida", "9000001");
    fireEvent.click(botao("Baixar e gerar"));
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByText(/Pedido enviado/)).toBeNull();
  });
});

describe("Fila do Replay", () => {
  it("fechado diz como abrir, sem mostrar fila", async () => {
    const f = falso({ "replay/estado": erro(503, "replay_fechado") });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    expect(await screen.findByText(/O Replay GC está fechado/)).toBeTruthy();
    expect(screen.queryByText("Nada rodando agora.")).toBeNull();
  });

  it("repete a leitura a cada 2 s só enquanto há trabalho", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let vez = 0;
    const f = falso({ "replay/estado": () => (++vez < 3 ? rodando : parado) });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    await screen.findByText("Baixando a demo");
    await act(async () => { await vi.advanceTimersByTimeAsync(20_000); });
    expect(vez).toBe(3);
    expect(screen.getByText("Nada rodando agora.")).toBeTruthy();
  });

  it("parar pede confirmação antes; o resto manda o que o contrato pede", async () => {
    const f = falso({ "replay/estado": () => rodando, "replay/parar": ok, "replay/pausa": ok, "replay/cancelar": ok });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    await screen.findByText("Baixando a demo");
    fireEvent.click(botao("Parar a atual"));
    expect(screen.getByRole("alertdialog").textContent).toContain("apaga o replay pela metade. A demo não é apagada.");
    fireEvent.click(botao("Continuar rodando"));
    fireEvent.click(botao("Parar tudo"));
    expect(screen.getByRole("alertdialog").textContent).toContain("esvaziar a fila");
    expect(f.escritas()).toEqual([]);
    const passo = async (nome: string, vezes: number) => {
      const achar = () => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
      await waitFor(() => expect(achar().disabled).toBe(false));
      fireEvent.click(achar());
      await waitFor(() => expect(f.escritas()).toHaveLength(vezes));
    };
    await passo("Parar", 1);
    await passo("Pausar a fila", 2);
    await passo("Tirar a partida 9000002 da fila", 3);
    expect(botao("Tirar a partida 9000001 da fila").disabled).toBe(true);      // a que está rodando: só pelo Parar
    expect(f.escritas()).toEqual([["replay/parar", { alcance: "fila" }], ["replay/pausa", { pausar: true }],
      ["replay/cancelar", { partida: "9000002" }]]);
  });

  it("partida pronta sem log do admin diz isso", async () => {
    const f = falso({ "replay/estado": () => ({ ...parado, feitas: [andamento({ fim: true }), andamento({ id: "9000002", fim: true })],
      prontas: { "9000001": { com_falas: true, sem_log: true }, "9000002": { com_falas: true, sem_log: false } } }) });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    const itens = within(await screen.findByRole("list", { name: "Terminadas" })).getAllByRole("listitem");
    expect(itens.map((l) => l.textContent!.includes("Sem log do admin"))).toEqual([true, false]);
  });

  it("terminada: Assistir e Demo vão com o número da partida", async () => {
    const f = falso({ "replay/estado": () => ({ ...parado, feitas: [andamento({ fim: true, pronto: true })] }),
      "replay/abrir_replay": ok, "replay/mostrar_demo": ok });
    com(f.cliente, <PartidaAvulsa cliente={f.cliente} />);
    fireEvent.click(await screen.findByRole("button", { name: "Assistir a partida 9000001" }));
    await waitFor(() => expect(f.escritas()).toHaveLength(1));
    await waitFor(() => expect(botao("Mostrar a demo da partida 9000001").disabled).toBe(false));
    fireEvent.click(botao("Mostrar a demo da partida 9000001"));
    await waitFor(() => expect(f.escritas()).toEqual([["replay/abrir_replay", { partida: "9000001" }], ["replay/mostrar_demo", { partida: "9000001" }]]));
  });
});

describe("Semana (E1)", () => {
  const partida = (id: string, decisao = "") => ({ id, mapa: "de_mirage", lobby: "", reporters: 1, tem_demo_link: true, demo_no_pc: false,
    replay_pronto: false, limpa: false, sem_log: false, mapa_replay: "", conferencia: [], info_ilegivel: false, tem_veredito: !!decisao, decisao,
    reports: [{ por: "ReporterInventado", id_reporter: "222", motivo: "TOXICIDADE", round: "1", hora: "10:00" }] });
  const meu = { id_gc: "111", partida: "9000002", decisao: "Cartão 1", texto: "xingou", provas: ["https://exemplo.invalid/p"], quando: "01/01" };
  const jogador = { id_gc: "111", nick: "NickInventado", num: "1", banido: false, finalizado: false, decisao_final: "", total: 2,
    reporters: 1, toxi: 2, anti: 0, sem_veredito: 1, partidas: [partida("9000001"), partida("9000002", "Cartão 1")] };
  const rotas = (extra: Rotas = {}): Rotas => ({
    "reports_semana/semanas": () => ({ ok: true, semanas: [{ nome: "Semana 98", situacao: null, jogadores: 1, partidas: 2, reports: 2, sem_veredito: 1, ignorados: 0 }] }),
    "reports_semana/linhas": () => ({ ok: true, semana: "Semana 98", jogadores: [jogador] }),
    "reports_semana/vereditos": () => ({ ok: true, semana: "Semana 98", vereditos: [meu], rascunhos: [], finais: [] }),
    "replay/extrair": ok, "replay/veredito": ok, "replay/final": ok,
    "replay/preparar": () => ({ ok: true, novas: 2, buscar_links: 1 }),
    ...extra,
  });
  const abrirJogador = async () => fireEvent.click(await screen.findByRole("option", { name: /Nº 1/ }));
  const cartao = (id: string) => screen.findByRole("region", { name: `Partida ${id}` });

  it("avisa que extrair e baixar demos abrem o navegador do Replay", async () => {
    com(falso(rotas()).cliente, <TelaSemana />);
    expect(screen.getByText(/abrir o navegador dele e ler a GC ou o report com o seu login/)).toBeTruthy();
  });

  it("extrai a semana digitada, com dias e limite só quando preenchidos", async () => {
    const f = falso(rotas());
    com(f.cliente, <TelaSemana />);
    expect(botao("Extrair").disabled).toBe(true);
    for (const [nome, dias] of [["semana 99", ""], ["Semana 99", "61"], ["Semana 99", "0"], ["", "7"]]) {
      mudar("Nome da semana", nome); mudar("Quantos dias", dias);
      expect(botao("Extrair").disabled, `${nome}|${dias}`).toBe(true);
    }
    mudar("Nome da semana", "Semana 99"); mudar("Quantos dias", "7");
    fireEvent.click(botao("Extrair"));
    expect(await screen.findByText(/Extração da Semana 99 enviada/)).toBeTruthy();
    expect(f.escritas()).toEqual([["replay/extrair", { semana: "Semana 99", dias: 7 }]]);
  });

  it("baixa as demos da semana toda ou só as do jogador aberto", async () => {
    const f = falso(rotas());
    com(f.cliente, <TelaSemana />);
    fireEvent.click(await screen.findByRole("button", { name: "Baixar as demos da semana" }));
    expect(await screen.findByText("2 partidas entraram na fila; buscando o link de 1.")).toBeTruthy();
    await abrirJogador();
    fireEvent.click(botao("Baixar as demos deste jogador"));
    await waitFor(() => expect(f.escritas()).toHaveLength(2));
    expect(f.escritas()).toEqual([["replay/preparar", { semana: "Semana 98" }],
      ["replay/preparar", { semana: "Semana 98", partidas: ["9000001", "9000002"] }]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("abre a planilha e o perfil pelo app, sem montar endereço na tela", async () => {
    const f = falso(rotas({ "replay/abrir_planilha": ok, "replay/abrir_perfil": erro(502, "navegador_nao_abriu") }));
    const { container } = com(f.cliente, <TelaSemana />);
    fireEvent.click(await screen.findByRole("button", { name: "Abrir a planilha" }));
    await abrirJogador();
    fireEvent.click(botao("Abrir perfil na GC"));
    expect(await screen.findByText("Não consegui abrir o navegador deste PC.")).toBeTruthy();
    expect(f.escritas()).toEqual([["replay/abrir_planilha", {}], ["replay/abrir_perfil", { jogador: "111" }]]);
    expect(container.querySelector("a")).toBeNull();
  });

  it("veredito: avisa do quadro do time antes de gravar, nada vem escolhido, e relê a semana", async () => {
    const f = falso(rotas());
    com(f.cliente, <TelaSemana />);
    await abrirJogador();
    const c = await cartao("9000001");
    expect(screen.queryByText(AVISO_QUADRO)).toBeNull();
    fireEvent.click(await within(c).findByRole("button", { name: "Dar veredito" }));
    expect(within(c).getByText(AVISO_QUADRO)).toBeTruthy();
    const salvar = () => within(c).getByRole("button", { name: "Salvar e publicar no quadro" }) as HTMLButtonElement;
    expect(salvar().disabled).toBe(true);
    expect(within(c).getAllByRole("radio").some((r) => (r as HTMLInputElement).checked)).toBe(false);
    fireEvent.click(within(c).getByRole("radio", { name: "Alerta" }));
    fireEvent.change(within(c).getByRole("textbox", { name: "Link da prova (opcional)" }), { target: { value: "http://exemplo.invalid" } });
    expect(salvar().disabled).toBe(true);
    fireEvent.change(within(c).getByRole("textbox", { name: "Link da prova (opcional)" }), { target: { value: "" } });
    fireEvent.change(within(c).getByRole("textbox", { name: "O que aconteceu ou o que foi dito" }), { target: { value: " flash no time " } });
    expect(f.escritas()).toEqual([]);
    const antes = f.chamadas.filter(([n]) => n === "reports_semana/vereditos").length;
    fireEvent.click(salvar());
    await waitFor(() => expect(f.chamadas.filter(([n]) => n === "reports_semana/vereditos").length).toBe(antes + 1));
    expect(f.escritas()).toEqual([["replay/veredito", { semana: "Semana 98", jogador: "111", partida: "9000001", decisao: "Alerta", texto: "flash no time" }]]);
  });

  it("veredito já dado vem preenchido; remover pede confirmação", async () => {
    const f = falso(rotas());
    com(f.cliente, <TelaSemana />);
    await abrirJogador();
    const c = await cartao("9000002");
    fireEvent.click(await within(c).findByRole("button", { name: "Mudar veredito" }));
    expect((within(c).getByRole("radio", { name: "Cartão 1" }) as HTMLInputElement).checked).toBe(true);
    fireEvent.click(within(c).getByRole("button", { name: "Remover veredito" }));
    expect(f.escritas()).toEqual([]);
    fireEvent.click(within(c).getByRole("button", { name: "Confirmar remoção" }));
    await waitFor(() => expect(f.escritas()).toEqual([["replay/veredito", { semana: "Semana 98", jogador: "111", partida: "9000002", decisao: "" }]]));
  });

  it("falha ao salvar mantém o que foi digitado e diz o erro", async () => {
    const f = falso(rotas({ "replay/veredito": erro(502, "motor_sem_resposta") }));
    com(f.cliente, <TelaSemana />);
    await abrirJogador();
    const c = await cartao("9000001");
    fireEvent.click(await within(c).findByRole("button", { name: "Dar veredito" }));
    fireEvent.click(within(c).getByRole("radio", { name: "Nada" }));
    fireEvent.change(within(c).getByRole("textbox", { name: "O que aconteceu ou o que foi dito" }), { target: { value: "nada demais" } });
    fireEvent.click(within(c).getByRole("button", { name: "Salvar e publicar no quadro" }));
    expect((await within(c).findByRole("alert")).textContent).toMatch(/não dá para saber se foi feito/);
    expect((within(c).getByRole("textbox", { name: "O que aconteceu ou o que foi dito" }) as HTMLTextAreaElement).value).toBe("nada demais");
  });

  it.each<[string, Rotas]>([
    ["vereditos não lidos", { "reports_semana/vereditos": erro(503, "x") }],
    ["vereditos que discordam da lista", { "reports_semana/vereditos": () => ({ ok: true, semana: "Semana 98", vereditos: [], rascunhos: [], finais: [] }) }],
  ])("%s: não deixa gravar por cima", async (nome, extra) => {
    com(falso(rotas(extra)).cliente, <TelaSemana />);
    await abrirJogador();
    const c = await cartao("9000002");
    await waitFor(() => expect(within(c).queryByText("Lendo...")).toBeNull());
    expect(within(c).queryByRole("button", { name: /veredito/i })).toBeNull();
    if (nome === "vereditos não lidos") expect(screen.queryByRole("button", { name: "Finalizar jogador" })).toBeNull();
  });

  it("finalizar: monta os textos das partidas punidas, pede a punição final e fica só neste PC", async () => {
    const f = falso(rotas());
    com(f.cliente, <TelaSemana />);
    await abrirJogador();
    fireEvent.click(await screen.findByRole("button", { name: "Finalizar jogador" }));
    const form = screen.getByRole("group", { name: "Fechamento do jogador" });
    expect(form.textContent).toContain("não pune e não grava na planilha");
    const salvar = within(form).getByRole("button", { name: "Salvar fechamento" }) as HTMLButtonElement;
    expect(salvar.disabled).toBe(true);
    fireEvent.click(within(form).getByRole("radio", { name: "Cartão 2" }));
    fireEvent.click(salvar);
    await waitFor(() => expect(f.escritas()).toHaveLength(1));
    expect(f.escritas()[0]).toEqual(["replay/final", { semana: "Semana 98", jogador: "111", decisao: "Cartão 2", partidas: ["9000002"],
      texto: "9000002 (https://exemplo.invalid/p): xingou.\n\nReportado por: 222",
      obs: "Partidas: 9000002: \n\nReportado por: 222" }]);
    expect(f.agir).not.toHaveBeenCalled();
  });
});

describe("Smurf > Vozes do Smurf (C3)", () => {
  const jogo = { mira: "CSGO-aaaa", kit: 3, faca: "karambit", arma: "AK-47", ping: 20, hs: 40 };
  const cmp = (extra: P = {}) => ({ id: "smurf_aaaaaaaa", quando: "01/11 10:00", rodando: false, perfis: [
    { letra: "A", nick: "NickInventadoA", estado: "pronto", msg: "", tem_audio: true, partidas: [
      { partida: "28000001", mapa: "Mirage", data: "01/11/2026", estado: "pronta", msg: "", segundos: 75, jogo }] },
    { letra: "B", nick: "", estado: "erro", msg: "", tem_audio: false, partidas: [
      { partida: "28000002", mapa: "Inferno", data: "02/11/2026", estado: "erro", msg: "Falhou.", segundos: 0, jogo: null },
      { partida: "28000003", mapa: "Nuke", data: "03/11/2026", estado: "pronta", msg: "", segundos: 5, jogo: { ...jogo, kit: 9, ping: 60 } }] },
  ], ...extra });
  const rotas: Rotas = {
    "replay/smurf_estado": () => ({ ok: true, comparacoes: [cmp()] }),
    "replay/smurf_audio": () => ({ ok: true, url: "/arquivo/abcdefgh12?t=tok" }),
    "replay/smurf_nova": () => ({ ok: true, comparacao: "smurf_bbbbbbbb" }),
    "replay/smurf_mais": ok, "replay/smurf_refazer": ok, "replay/smurf_reler": ok, "replay/smurf_pasta": ok, "replay/smurf_parar": ok,
  };

  it("de 2 a 4 jogadores, por ID ou link do perfil, sem repetir", () => {
    expect(problemaPerfis(["7000001", ""])).not.toBe("");
    expect(problemaPerfis(["7000001", "fulano"])).not.toBe("");
    expect(problemaPerfis(["7000001", "https://exemplo.invalid/player/7000002"])).not.toBe("");
    expect(problemaPerfis(["7000001", "https://gamersclub.com.br/player/7000001"])).toMatch(/repetido/);
    expect(problemaPerfis(["7000001", "gamersclub.com.br/player/7000002"])).toBe("");
  });

  it("cria a comparação com o que foi digitado, no máximo 4", async () => {
    const f = falso(rotas);
    com(f.cliente, <TelaVozes />);
    const mais = botao("Jogador");
    fireEvent.click(mais); fireEvent.click(mais);
    expect(mais.disabled).toBe(true);
    expect(botao("Comparar vozes").disabled).toBe(true);
    mudar("Jogador A", " 7000001 "); mudar("Jogador B", "7000002"); mudar("Partidas de B", "28000001");
    fireEvent.click(botao("Comparar vozes"));
    expect(await screen.findByText(/Comparação criada/)).toBeTruthy();
    expect(f.escritas()).toEqual([["replay/smurf_nova", { perfis: [{ perfil: "7000001" }, { perfil: "7000002", partidas: "28000001" }] }]]);
  });

  it("lê e ouve pelas rotas do Replay, pela letra, e pede cada coisa sem ID de jogador", async () => {
    const f = falso(rotas);
    const { container } = com(f.cliente, <TelaVozes />);
    const a = await screen.findByRole("group", { name: "Voz A" });
    fireEvent.click(within(a).getByRole("button", { name: "Ouvir" }));
    await waitFor(() => expect(container.querySelector("audio")?.getAttribute("src")).toBe("/arquivo/abcdefgh12?t=tok"));
    expect(f.chamadas.find(([n]) => n === "replay/smurf_audio")![1]).toEqual({ comparacao: "smurf_aaaaaaaa", letra: "A", nome: "28000001" });
    expect(f.chamadas.some(([n]) => n.startsWith("smurf_voz/"))).toBe(false);          // aquela pasta é outra
    const pedir = async (regiao: () => HTMLElement, nome: string) => {
      const achar = () => within(regiao()).getByRole("button", { name: nome }) as HTMLButtonElement;
      await waitFor(() => expect(achar().disabled).toBe(false));
      const antes = f.escritas().length;
      fireEvent.click(achar());
      await waitFor(() => expect(f.escritas()).toHaveLength(antes + 1));
    };
    const voz = (l: string) => () => screen.getByRole("group", { name: `Voz ${l}` });
    await pedir(voz("B"), "Tentar de novo");
    await pedir(voz("B"), "Baixar mais uma");
    expect(within(voz("A")()).queryByRole("button", { name: "Ler as partidas de novo" })).toBeNull();     // só em perfil que falhou
    await pedir(voz("B"), "Ler as partidas de novo");
    await pedir(() => screen.getByRole("region", { name: "Comparação" }), "Baixar mais uma de cada");
    const id = { comparacao: "smurf_aaaaaaaa" };
    expect(f.escritas()).toEqual([["replay/smurf_refazer", { ...id, letra: "B", partida: "28000002" }],
      ["replay/smurf_mais", { ...id, letra: "B" }], ["replay/smurf_reler", { ...id, letra: "B" }], ["replay/smurf_mais", id]]);
    expect(container.textContent).not.toMatch(/Apagar|Excluir/);
  });

  it("diz o que é igual entre as contas e monta a comparação de jogo", async () => {
    com(falso(rotas).cliente, <TelaVozes />);
    const comum = await screen.findByRole("list", { name: "Em comum" });
    expect(within(comum).getAllByRole("listitem").map((l) => l.textContent)).toEqual(["Mesma mira: A e B", "Mesma faca: A e B"]);
    const linhas = within(screen.getByRole("table")).getAllByRole("row").map((l) => l.textContent);
    expect(linhas).toContain("Kit de músicanº 3nº 9");
    expect(linhas).toContain("Ping médio2060");
    expect(screen.getByRole("table").textContent).not.toContain("CSGO-");
  });

  it.each<[string, unknown]>([
    ["sem a lista", {}], ["letra que é um nome", { comparacoes: [cmp({ perfis: [{ ...cmp().perfis[0], letra: "NickInventado" }] })] }],
    ["formato antigo", { comparacoes: [{ id: "smurf_aaaaaaaa", criada: 1, perfis: [] }] }],
  ])("resposta estranha (%s) é erro", async (_n, resposta) => {
    com(falso({ "replay/smurf_estado": () => resposta }).cliente, <TelaVozes />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("group", { name: /^Voz/ })).toBeNull();
  });

  it("áudio com endereço de fora não toca", async () => {
    const f = falso({ ...rotas, "replay/smurf_audio": () => ({ url: "https://exemplo.invalid/a.mp3" }) });
    const { container } = com(f.cliente, <TelaVozes />);
    fireEvent.click(within(await screen.findByRole("group", { name: "Voz A" })).getByRole("button", { name: "Ouvir tudo" }));
    expect(await screen.findByText("Não consegui abrir o áudio.")).toBeTruthy();
    expect(container.querySelector("audio")).toBeNull();
  });

  it("erro ao ler é erro, nunca 'nenhuma comparação'", async () => {
    const f = falso({ "replay/smurf_estado": erro(503, "replay_fechado") });
    com(f.cliente, <TelaVozes />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/O Replay GC está fechado/);
    expect(screen.queryByText(/Nenhuma comparação/)).toBeNull();
  });

  it("enquanto roda, relê até parar", async () => {
    let vez = 0;
    const f = falso({ "replay/smurf_estado": () => ({ ok: true, comparacoes: [cmp({ rodando: ++vez < 3 })] }) });
    com(f.cliente, <TelaVozes intervaloMs={5} />);
    await waitFor(() => expect(vez).toBe(3));
    await pausa(40);
    expect(vez).toBe(3);
  });
});
