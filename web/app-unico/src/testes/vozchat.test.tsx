import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import ArquivosPc from "../replay/ArquivosPc";
import TelaChat from "../replay/TelaChat";
import TelaVoz from "../replay/TelaVoz";

// Servidor falso no formato de app_unico/secoes/replay (LEIAME, "Voz e Chat"). Só dados inventados.
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

const parado = { ok: true, pausada: false, atual: null, fila: [], feitas: [], prontas: {} };
const ok = () => ({ ok: true });
const REF = "abcdefabcdef";
const frases = [{ i: 0, ini: 12.5, fim: 14, texto: "frase um" }, { i: 1, ini: 70, fim: 72, texto: "frase dois" }];
const jogadores = [{ ref: REF, nome: "NickInventado", id_gc: "7000001", tem_audio: true, frases }];
const mensagens = [
  { i: 0, hora: "10:01", nome: "NickA", texto: "oi", time: 0, reportado: false, comando: false },
  { i: 1, hora: "10:02", nome: "NickB", texto: "xingou", time: 1, reportado: true, comando: false },
];
const lido = { ok: true, partida: "9000001", estado: "lido", quando: "01/01 10:10", mensagens, times: [{ nome: "Time 1" }, { nome: "Time 2" }],
  log: [{ hora: "10:00", round: 1, tipo: "tk", nome: "NickB", texto: "matou o time", alerta: "TK" }] };

function falso(rotas: Rotas = {}) {
  const r: Rotas = {
    "estado": () => parado, "vozes": () => ({ ok: true, vozes: [] }),
    "voz_partida": (p) => ({ ok: true, partida: p.partida, jogadores }),
    "voz_audio": () => ({ ok: true, url: "/arquivo/abcdefgh12?t=tok" }),
    "voz_prova": () => ({ ok: true, titulo: "Prova 1", texto: "Voice: frase dois", faltando: 0, erro: null }),
    "preparar_tudo": (p) => ({ ok: true, ...((p.o_que as string[]).includes("chat") ? { chat: "lido" } : {}),
      ...((p.o_que as string[]).includes("voz") ? { voz: "pronta" } : {}) }),
    "voz_extrair": ok, "voz_abrir_prova": ok, "voz_transcrever": ok, "chat_ler": ok, "chat_partida": () => lido,
    "chat_prova": () => ({ ok: true, jogadores: [{ nome: "NickB", titulo: "Chat 1", erro: null }] }),
    ...rotas,
  };
  const chamadas: [string, P][] = [];
  const agir = vi.fn(async () => { throw new Error("nada de ação"); });
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/replay/", "");
      chamadas.push([nome, params]);
      if (!r[nome]) throw new ErroApi(404, "nao_encontrado");
      return r[nome](params);
    }) as ClienteApi["ler"],
    agir: agir as unknown as ClienteApi["agir"],
  };
  const leituras = ["preparar_tudo", "estado", "vozes", "voz_item", "voz_partida", "voz_audio", "chat_partida", "arquivos"];
  const escritas = () => chamadas.filter(([n]) => !leituras.includes(n));
  return { cliente, chamadas, escritas, agir };
}
const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);
const botao = (nome: string | RegExp) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
const mudar = (nome: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(nome), { target: { value } });
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };
const abrir = (id = "9000001") => { mudar("Partida", id); fireEvent.click(botao("Abrir")); };

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Replay GC > Voz", () => {
  async function abrirJogador(rotas: Rotas = {}) {
    const f = falso(rotas);
    const tela = com(f.cliente, <TelaVoz />);
    abrir();
    fireEvent.click(await screen.findByRole("option", { name: /NickInventado/ }));
    return { ...f, ...tela };
  }

  it("abrir a tela só lê; a prova vai com a posição e o tempo das frases marcadas", async () => {
    const f = await abrirJogador();
    expect(f.escritas()).toEqual([]);
    expect(botao(/^Gerar a prova/).disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: /frase dois/ }));
    fireEvent.click(botao("Gerar a prova (1)"));
    const prova = await screen.findByRole("region", { name: "Prova" });
    expect((within(prova).getByLabelText("Texto da prova") as HTMLTextAreaElement).value).toBe("Voice: frase dois");
    fireEvent.click(within(prova).getByRole("button", { name: "Abrir a prova" }));
    await waitFor(() => expect(f.escritas()).toHaveLength(2));
    expect(f.escritas()).toEqual([["voz_prova", { partida: "9000001", ref: REF, frases: [{ i: 1, ini: 70 }] }],
      ["voz_abrir_prova", { tipo: "partida", ref: "9000001", titulo: "Prova 1" }]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("ouve pelo ref do jogador; marcar outra frase apaga a prova antiga", async () => {
    const f = await abrirJogador();
    fireEvent.click(botao("Ouvir"));
    await waitFor(() => expect(f.container.querySelector("audio")).toBeTruthy());
    expect(f.chamadas.find(([n]) => n === "voz_audio")![1]).toEqual({ partida: "9000001", ref: REF });
    fireEvent.click(screen.getByRole("checkbox", { name: /frase um/ }));
    fireEvent.click(botao("Gerar a prova (1)"));
    await screen.findByRole("region", { name: "Prova" });
    fireEvent.click(screen.getByRole("checkbox", { name: /frase dois/ }));
    expect(screen.queryByRole("region", { name: "Prova" })).toBeNull();
  });

  it("tela desatualizada: manda ler de novo, sem prova", async () => {
    await abrirJogador({ voz_prova: erro(409, "tela_desatualizada") });
    fireEvent.click(screen.getByRole("checkbox", { name: /frase um/ }));
    fireEvent.click(botao("Gerar a prova (1)"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Leia de novo/);
    expect(screen.queryByRole("region", { name: "Prova" })).toBeNull();
  });

  it("partida não gerada diz o que fazer; extrair de um jogador vai pelo ID da GC", async () => {
    const f = falso({ voz_partida: erro(404, "nao_existe") });
    com(f.cliente, <TelaVoz />);
    abrir();
    expect((await screen.findByRole("alert")).textContent).toMatch(/ainda não tem a voz/);
    mudar("Extrair só de um jogador (ID GC)", "7000001");
    fireEvent.click(botao("Extrair a voz"));
    await waitFor(() => expect(f.escritas()).toEqual([["voz_extrair", { partida: "9000001", jogador: "7000001" }]]));
  });

  it("áudio enviado: transcreve; demo: cria o áudio do jogador e abre o item novo", async () => {
    const itens: Record<string, P> = {
      voz_aaaaaaaa: { nome: "audio", demo: false, frases: null, jogadores: null },
      voz_bbbbbbbb: { nome: "demo", demo: true, frases: null, jogadores: [{ ref: REF, nome: "NickDemo", segundos: 9 }] },
      voz_cccccccc: { nome: "criado", demo: false, frases, jogadores: null },
    };
    const f = falso({
      vozes: () => ({ ok: true, vozes: ["voz_aaaaaaaa", "voz_bbbbbbbb"].map((item) => (
        { item, nome: String(itens[item].nome), partida: "", quando: "01/01", demo: !!itens[item].demo, pronta: true, quantos: 1 })) }),
      voz_item: (p) => ({ ok: true, item: p.item, ...itens[p.item as string] }),
      voz_da_demo: () => ({ ok: true, item: "voz_cccccccc" }),
    });
    com(f.cliente, <TelaVoz />);
    fireEvent.click(await screen.findByRole("option", { name: /^Áudio · audio/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Transcrever" }));
    fireEvent.click(await screen.findByRole("option", { name: /^Demo · demo/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Criar o áudio" }));
    expect(await screen.findByText("criado")).toBeTruthy();
    expect(f.escritas()).toEqual([["voz_transcrever", { item: "voz_aaaaaaaa" }], ["voz_da_demo", { item: "voz_bbbbbbbb", ref: REF }]]);
  });
});

describe("Demo ou áudio do PC (E2)", () => {
  const arquivos = [{ ref: "r1", nome: "partida.dem", pasta: "Downloads", demo: true, bytes: 10, quando: "01/01" }];
  const rotas: Rotas = { arquivos: () => ({ ok: true, arquivos }), arquivo_enviar: () => ({ ok: true, item: "voz_aaaaaaaa" }) };

  it("só lê a lista quando pedem; envia o ref escolhido, nunca um caminho", async () => {
    const f = falso(rotas);
    const enviou = vi.fn();
    com(f.cliente, <ArquivosPc cliente={f.cliente} aoEnviar={enviou} />);
    expect(f.chamadas).toEqual([]);
    fireEvent.click(botao("Ver arquivos do PC"));
    await screen.findByLabelText("Arquivo");
    expect(botao("Separar as vozes").disabled).toBe(true);
    mudar("Arquivo", "r1"); mudar("ID da partida (opcional)", "abc");
    expect(botao("Separar as vozes").disabled).toBe(true);
    mudar("ID da partida (opcional)", "9000001"); mudar("Nick (opcional)", " Zeca ");
    fireEvent.click(botao("Separar as vozes"));
    await waitFor(() => expect(enviou).toHaveBeenCalledWith("voz_aaaaaaaa"));
    expect(f.escritas()).toEqual([["arquivo_enviar", { ref: "r1", nome: "Zeca", partida: "9000001" }]]);
  });
});

describe("Replay GC > Chat", () => {
  it("abrir já pede a leitura, uma vez, e acompanha sozinho até o chat chegar", async () => {
    let vez = 0;
    const f = falso({ preparar_tudo: () => ({ ok: true, chat: "lendo" }),
      chat_partida: () => (++vez === 1 ? { ok: true, estado: "nada", msg: "" } : vez === 2 ? { ok: true, estado: "lendo", msg: "Faça o login no navegador" } : lido) });
    com(f.cliente, <TelaChat intervaloMs={20} />);
    abrir();
    expect(await screen.findByText("Aguardando login no navegador")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Ler o chat" })).toBeNull();
    expect(await screen.findByRole("list", { name: "Mensagens" })).toBeTruthy();
    expect(f.chamadas.filter(([n]) => n === "preparar_tudo")).toEqual([["preparar_tudo", { partida: "9000001", o_que: ["chat"] }]]);
    expect(f.escritas()).toEqual([]);
    expect(vez).toBe(3);                                     // relê só enquanto não chegou
  });

  it("deu erro: Tentar de novo pede com de_novo", async () => {
    let ok2 = false;
    const f = falso({ preparar_tudo: (p) => { ok2 = !!p.de_novo; return { ok: true, chat: ok2 ? "lido" : "erro" }; },
      chat_partida: () => (ok2 ? lido : { ok: true, estado: "erro", msg: "Não deu para ler." }) });
    com(f.cliente, <TelaChat intervaloMs={5} />);
    abrir();
    expect((await screen.findByRole("alert")).textContent).toBe("Não deu para ler.");
    fireEvent.click(botao("Tentar de novo"));
    expect(await screen.findByRole("list", { name: "Mensagens" })).toBeTruthy();
    expect(f.chamadas.filter(([n]) => n === "preparar_tudo").map(([, p]) => p.de_novo)).toEqual([undefined, true]);
  });

  it("prova: vai por posição e hora, e abre a pasta", async () => {
    const f = falso();
    com(f.cliente, <TelaChat />);
    abrir();
    await screen.findByRole("list", { name: "Mensagens" });
    expect(botao(/^Gerar a prova/).disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Só os reportados" }));
    expect(within(screen.getByRole("list", { name: "Mensagens" })).getAllByRole("listitem")).toHaveLength(1);
    fireEvent.click(screen.getByRole("checkbox", { name: /xingou/ }));
    fireEvent.click(botao("Gerar a prova (1)"));
    const provas = await screen.findByRole("list", { name: "Provas do chat" });
    fireEvent.click(within(provas).getByRole("button", { name: "Abrir a prova" }));
    await waitFor(() => expect(f.escritas()).toHaveLength(2));
    expect(f.escritas()).toEqual([["chat_prova", { partida: "9000001", mensagens: [{ i: 1, hora: "10:02" }] }],
      ["voz_abrir_prova", { tipo: "chat", ref: "9000001", titulo: "Chat 1" }]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each<[string, () => unknown, RegExp]>([
    ["Replay fechado", erro(503, "replay_fechado"), /O Replay ainda está abrindo/],
    ["estado desconhecido", () => ({ ok: true, estado: "?" }), /Erro de leitura/],
    ["lido sem mensagens", () => ({ ok: true, estado: "lido", quando: "x" }), /Erro de leitura/],
  ])("%s: erro, sem botão de ler no admin", async (_n, chat, frase) => {
    com(falso({ chat_partida: chat }).cliente, <TelaChat />);
    abrir();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByRole("button", { name: "Ler o chat" })).toBeNull();
  });

  it("trocar o número fecha a partida aberta", async () => {
    com(falso().cliente, <TelaChat />);
    abrir();
    await screen.findByRole("list", { name: "Mensagens" });
    mudar("Partida", "9000002");
    expect(screen.queryByRole("list", { name: "Mensagens" })).toBeNull();
  });
});
