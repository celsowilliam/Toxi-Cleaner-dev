import { ARMAR } from "../punir/ConfirmarPunir";
import { trocar } from "./trocar";
import { act, cleanup, configure, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import App from "../App";
import Analisar from "../reports/Analisar";

configure({ asyncUtilTimeout: 4000 });      // o 1º teste do arquivo carrega o app inteiro e passava de 1 s sob carga

// B4, "Analisar" no Limpar Toxi (CONTRATO_PUNIR.md, report_vivo e toxi.resultado). Servidor falso, dados inventados.

type P = Record<string, unknown>;
const C1 = "c_" + "A".repeat(22), C2 = "c_" + "B".repeat(22);
const SITUACAO: Record<string, string> = { revisao: "Revisão Manual ⚠️", valido: "válido ✅", smurf: "Inválido - Smurf ❌" };
const report = (numero: string, categoria: string, grupo: string) => ({
  numero, resultado: "x", grupo, categoria, situacao: SITUACAO[categoria], motivo: "", hora: "10:15",
  em_revisao: grupo === "revisao", caso: grupo === "revisao" ? C1 : null,
});
const REPORTS = [report("9100001", "revisao", "revisao"), report("9100002", "valido", "aprovados"), report("9100003", "smurf", "smurf")];
const dia = { data: "21/11/2026", contagens: { total: 3, revisao: 1, por_categoria: { revisao: 1, valido: 1, smurf: 1 } }, reports: REPORTS };
const pendentes = { data: "21/11/2026", reports: [
  { numero: "9100001", caso: C1, grupo: "revisao" }, { numero: "9100002", caso: C2, grupo: "aprovados" }] };
const pagina = (extra: P = {}) => ({
  caso: C2, numero: "9100002", situacao: "pendente",
  jogadores: [{ letra: "A", id: "7000001", nick: "Falso Alfa" }, { letra: "B", id: "7000002", nick: "Falso Beta" }],
  reportante: { id: "7000009", nick: "Falso Nove" }, tipo: "Chat", modo_jogo: "5v5", partida: "123", descricao: "texto inventado",
  provas: "https://exemplo.invalid/p", links: ["https://exemplo.invalid/p"], lido_em: "14:05", ...extra,
});
type Corpo = { caso: string; decisao: string; letras: string[]; dados: P };
const preparado = (c: Corpo, resumo: P = {}) => ({
  token: "t-acao", expira_em: 1, resumo: {
    numero: "9100002", resultado: c.decisao === "invalido" ? "Inválido" : "Insuficiente", comentario: "comentário inventado", notificar: false,
    letras: pagina().jogadores, dados: { ...c.dados }, ...resumo },
});

type Opcoes = { concluidos?: P; ler?: (p: P) => unknown; pendentes?: () => unknown; preparar?: (c: Corpo) => unknown; confirmar?: () => unknown; estado?: P; abrirReplay?: () => unknown };

function abrir(o: Opcoes = {}) {
  const chamadas: [string, P][] = [];
  const agir = vi.fn(async () => (o.confirmar ?? (() => ({ executada: true, estado: "feito" })))());
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, p: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (nome === "punir/catalogo") return { modalidades: [], niveis: [], motivos: [], alertas: [], nivel_ban: "ban", nivel_padrao: "1", admin_id: "1", max_contas: 12,
        motivos_ban: [{ valor: "m1", rotulo: "Motivo Um" }, { valor: "m2", rotulo: "Motivo Dois" }], motivo_ban_padrao: {} };
      if (nome === "replay/abrir_replay" && o.abrirReplay) return o.abrirReplay();
      if (nome === "toxicidade_dia/ultimo") return { limpo: true, dia: "20/11/2026", por: "Admin Inventado", quando: "21/11/2026 09:30" };
      if (nome === "limpar_toxi/estado") return { estado: "terminou", data: "21/11/2026", feitos: 3, parou_em: null, motivo: null, ultimo_dia_gravado: true, ...o.estado };
      if (nome === "toxicidade_dia/dia") return dia;
      if (nome === "toxicidade_dia/fila") return { casos: [] };
      if (nome === "acoes_pendentes/lista") return { pendentes: [] };
      if (nome === "report_vivo/concluidos") return { concluidos: o.concluidos ?? {} };
      if (nome === "report_vivo/pendentes") return (o.pendentes ?? (() => pendentes))();
      if (nome === "report_vivo/ler") return (o.ler ?? (() => pagina()))(p);
      if (nome === "acao/preparar") return (o.preparar ?? preparado)(p as unknown as Corpo);
      throw new ErroApi(404, "nao_encontrado");
    }),
    agir,
  } as unknown as ClienteApi;
  window.location.hash = "#/toxi/toxicidade";
  render(<App cliente={cliente} />);
  return { chamadas, agir, de: (n: string) => chamadas.filter(([r]) => r === n) };
}

const analisar = async (n = "9100002") => fireEvent.click(await screen.findByRole("button", { name: `Analisar o report ${n}` }));
const painel = () => screen.getByRole("region", { name: "Reports de 21/11/2026" }).querySelector("article") as HTMLElement;
const resultado = () => screen.findByRole("complementary", { name: "Resultado do report" });
const doResultado = () => screen.queryByRole("complementary", { name: "Resultado do report" });
const botao = (n: string | RegExp) => screen.queryByRole("button", { name: n }) as HTMLButtonElement | null;
const marcar = (s: HTMLElement, nome: string) => fireEvent.click(within(s).getByRole("radio", { name: nome }));
const escrever = (nome: string, value: string) => fireEvent.change(screen.getByRole("textbox", { name: nome }), { target: { value } });
const assinar = async () => fireEvent.change(await screen.findByRole("textbox", { name: "Staff" }), { target: { value: "Staff Falso" } });
async function atePreparar(decisao = "Inválido") {
  await analisar();
  marcar(await resultado(), decisao);
  await assinar();
  fireEvent.click(botao("Concluir")!);
}
// 10/12: um clique só. O Concluir já grava quando o site bate; aqui só se espera a gravação seguir.
const confirmar = async () => { await act(async () => { await new Promise((r) => setTimeout(r, 30)); }); };

beforeEach(() => { ARMAR.ms = 0; });
beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Analisar um report (B4)", () => {
  it("só os pendentes ganham o botão, e abrir a tela não lê o site", async () => {
    const f = abrir();
    await screen.findByRole("button", { name: "Analisar o report 9100002" });
    expect(screen.getByRole("button", { name: "Analisar o report 9100001" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Analisar o report 9100003" })).toBeNull();
    expect(f.de("report_vivo/pendentes")).toEqual([["report_vivo/pendentes", { data: "21/11/2026" }]]);
    expect(f.de("report_vivo/ler")).toEqual([]);
  });

  it("sem a lista de pendentes não há botão e a tela diz", async () => {
    abrir({ pendentes: () => ({ data: "20/11/2026", reports: pendentes.reports }) });
    expect((await screen.findByRole("alert")).textContent).toMatch(/Sem "Analisar".*Erro de leitura/);
    expect(screen.queryByRole("button", { name: /Analisar o report/ })).toBeNull();
  });

  it("desligado no app (501): diz que está desligado, sem formulário", async () => {
    const f = abrir({ ler: () => { throw new AcaoIndisponivel(); } });
    await analisar();
    expect((await screen.findByRole("alert")).textContent).toBe("Analisar está indisponível neste PC.");
    expect(screen.queryByRole("complementary", { name: "Resultado do report" })).toBeNull();
    expect(f.de("report_vivo/ler")).toEqual([["report_vivo/ler", { caso: C2 }]]);
  });

  it.each([["outro número", { numero: "9100001" }], ["outro caso", { caso: C1 }], ["situação nova", { situacao: "talvez" }],
           ["letra trocada", { jogadores: [{ letra: "B", id: "7000001", nick: "x" }] }], ["sem jogador", { jogadores: [] }]])(
    "186184: leitura com %s não mostra nada", async (_n, extra) => {
      abrir({ ler: () => pagina(extra as P) });
      await analisar();
      expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
      expect(painel().textContent).not.toContain("Falso");
      expect(screen.queryByRole("complementary", { name: "Resultado do report" })).toBeNull();
    });

  it.each([["resolvido", /Já resolvido/], ["duvida", /Confira no site/]])("%s: não oferece gravar", async (situacao, texto) => {
    abrir({ ler: () => pagina({ situacao }) });
    await analisar();
    expect((await screen.findByRole("alert")).textContent).toMatch(texto);
    expect(botao("Concluir")).toBeNull();
  });

  it("uma leitura ao vivo por vez: outro report espera e o mesmo pega a leitura em curso", async () => {
    let soltar!: (v: unknown) => void;
    const f = abrir({ ler: () => new Promise((r) => { soltar = r; }) });
    await analisar();
    fireEvent.click(botao("Fechar")!);
    await analisar("9100001");
    expect((await screen.findByRole("alert")).textContent).toMatch(/Há outro report sendo lido/);
    await analisar();
    expect(f.de("report_vivo/ler")).toHaveLength(1);
    await act(async () => { soltar(pagina()); });
    expect(painel().textContent).toContain("Falso Alfa");
    await analisar("9100001");
    expect(f.de("report_vivo/ler")).toHaveLength(2);
  });

  it("fechar com a confirmação no ar não libera confirmar de novo", async () => {
    const f = abrir({ confirmar: () => new Promise(() => {}) });
    await atePreparar();
    await confirmar();
    fireEvent.click(botao("Fechar")!);
    await analisar();
    await waitFor(() => expect(painel().textContent).toContain("Falso Alfa"));
    expect(painel().textContent).toContain("Aplicando no site. Não feche o app: o resultado aparece aqui quando terminar.");
    expect(botao("Concluir")).toBeNull();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it("um clique: o corpo leva o caso, todas as letras, staff e observação; nunca número ou ID", async () => {
    const f = abrir();
    await atePreparar();
    await waitFor(() => expect(f.de("acao/preparar")).toHaveLength(1));
    expect(f.de("acao/preparar")).toEqual([["acao/preparar", { tipo: "toxi.resultado", caso: C2, decisao: "invalido",
      letras: ["A", "B"], dados: { staff: "Staff Falso", obs: "" } }]]);
    await confirmar();
    await waitFor(() => expect(screen.getByRole("region", { name: "Report em tela inteira" }).textContent).toContain("1 concluído"));
    expect(f.agir.mock.calls).toEqual([["/api/acao/confirmar", { tipo: "toxi.resultado", caso: C2, decisao: "invalido",
      letras: ["A", "B"], dados: { staff: "Staff Falso", obs: "" }, confirmacao: "Entendo que não pode ser desfeita" }, "t-acao"]]);
  });

  it("sem staff o Concluir fica travado; com staff, um clique prepara e grava", async () => {
    const f = abrir();
    await analisar();
    marcar(await resultado(), "Insuficiente");
    expect(botao("Concluir")!.disabled).toBe(true);
    await assinar();
    fireEvent.click(botao("Concluir")!);
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
  });

  it.each([["outro report", { numero: "9100001" }], ["outro resultado", { resultado: "Insuficiente" }],
           ["outra conta", { letras: [{ letra: "A", id: "7000003", nick: "x" }, pagina().jogadores[1]] }],
           ["outro staff", { dados: { staff: "Outro", obs: "" } }]])("conferência com %s: nada a confirmar", async (_n, extra) => {
    const f = abrir({ preparar: (c) => preparado(c, extra as P) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao(/^Gravar /)).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("bloqueado mostra o resumo sem confirmar", async () => {
    abrir({ preparar: (c) => ({ bloqueado: true, resumo: preparado(c).resumo }) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Bloqueado/);
    expect(botao(/^Gravar /)).toBeNull();
  });

  it("ação desligada (501) no preparar", async () => {
    abrir({ preparar: () => { throw new AcaoIndisponivel(); } });
    await atePreparar();
    expect(await screen.findByText("Esta ação está indisponível neste PC: nada foi feito.")).toBeTruthy();
    expect(botao("Concluir")).toBeNull();
  });

  it("incerto trava o report, mesmo reabrindo", async () => {
    abrir({ confirmar: () => { throw new ErroApi(502, "resultado_incerto"); } });
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("alert")).textContent).toBe("Resultado incerto: confira no site, não repita.");
    fireEvent.click(botao("Fechar")!);
    await analisar();
    await waitFor(() => expect(painel().textContent).toContain("Falso Alfa"));
    expect(screen.getByRole("alert").textContent).toBe("Resultado incerto: confira no site, não repita.");
    expect(botao("Concluir")).toBeNull();
  });

  const preparadoPunir = (c: Corpo, contas: P = {}) => ({
    token: "t-punir", expira_em: 1, resumo: { numero: "9100002", numero_na_pagina: "9100002", dados: { ...c.dados },
      letras: c.letras.map((l) => { const j = pagina().jogadores.find((x) => x.letra === l)!; const q = { id: j.id, nick: j.nick, ...contas };
        return { letra: l, salvo: q, pagina: { ...q }, bate: true }; }) } });
  const jogadorA = () => {
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador A" }), "C2");
    trocar(screen.getByRole("combobox", { name: "Motivo da punição" }), "5");
    escrever("O que foi falado", "xingou");
    expect(botao("Concluir")!.disabled).toBe(true);                          // sem concluir o jogador não há o que gravar
    fireEvent.click(botao("Concluir Falso Alfa")!);
  };
  const jogadorB = () => {
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador B" }), "Nada");
    fireEvent.click(botao("Concluir Falso Beta")!);
  };

  it("o em revisão também se responde aqui", async () => {
    abrir({ ler: () => pagina({ caso: C1, numero: "9100001" }) });
    await analisar("9100001");
    expect(await screen.findByRole("region", { name: "Responder o report" })).toBeTruthy();
  });

  it("punir: um jogador por vez, cada um com o seu motivo, prova (a do report) e descrição; só grava confirmando", async () => {
    const f = abrir({ preparar: (c) => preparadoPunir(c) });
    await analisar();
    await resultado();
    await assinar();
    jogadorA();
    expect(botao("Concluir")!.disabled).toBe(true);                          // falta o jogador B
    expect((within(doResultado()!).getByRole("radio", { name: "Inválido" }) as HTMLInputElement).checked).toBe(false);
    jogadorB();
    fireEvent.click(botao("Concluir")!);
    await waitFor(() => expect(f.de("acao/preparar")).toHaveLength(1));
    const corpo = f.de("acao/preparar")[0][1] as unknown as Corpo;
    expect(corpo).toMatchObject({ tipo: "toxi.punir", caso: C2, letras: ["A"], decisao: { A: "2" } });
    expect(JSON.parse(corpo.dados.por_letra as string)).toEqual({ A: { motivo_id: "5", prova: "https://exemplo.invalid/p", descricao: "xingou", alerta: "" } });
    await confirmar();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it.each([["o reportante da tela", "7000009", true], ["outra conta", "7000003", false]])(
    "notificar reportante: a linha R com %s", async (_n, id, passa) => {
      const f = abrir({ preparar: (c) => {
        const base = preparadoPunir(c);
        const q = { id, nick: "" };
        base.resumo.letras.push({ letra: "R", salvo: q, pagina: { ...q }, bate: true });
        return base;
      } });
      await analisar();
      await resultado();
      await assinar();
      jogadorA(); jogadorB();
      fireEvent.click(botao("Notificar reportante")!);
      fireEvent.click(botao("Concluir")!);
      if (passa) await waitFor(() => expect(f.agir).toHaveBeenCalled());
      else expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    });

  it("punir: mudar depois de preparar descarta; conferência com outra conta não confirma", async () => {
    const f = abrir({ preparar: (c) => preparadoPunir(c) });
    await analisar();
    await resultado();
    await assinar();
    jogadorA(); jogadorB();
    fireEvent.click(botao("Concluir")!);
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));     // site bate: o mesmo clique grava
    cleanup();
    abrir({ preparar: (c) => preparadoPunir(c, { id: "7000003" }) });
    await analisar();
    await resultado();
    await assinar();
    jogadorA(); jogadorB();
    fireEvent.click(botao("Concluir")!);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura|não bate/);
    expect(botao(/^Gravar /)).toBeNull();
  });

  it("no Analisar do dia, o card com caso responde aqui; sem caso só abre no site", async () => {
    const f = abrir({ estado: { analise: true, cards: [{ numero: "9100002", grupo: "valido", motivo: "", caso: C2 },
                                                       { numero: "9100009", grupo: "revisao", motivo: "x" }] } });
    const lista = await screen.findByRole("button", { name: "Analisar o report 9100002" });
    expect(screen.queryByRole("button", { name: "Analisar o report 9100009" })).toBeNull();
    expect(screen.getByRole("button", { name: "Abrir o report 9100009 no site" })).toBeTruthy();
    fireEvent.click(lista);
    expect(await screen.findByRole("region", { name: "Responder o report" })).toBeTruthy();
    expect(f.de("report_vivo/ler")).toEqual([["report_vivo/ler", { caso: C2 }]]);
    expect(f.agir).not.toHaveBeenCalled();
  });
});

describe("Tela de responder enxuta (07/12)", () => {
  it("assina com o primeiro nome da equipe, sem campo; Inválido apaga as punições marcadas", async () => {
    const chamadas: [string, P][] = [];
    const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir: vi.fn(),
      ler: vi.fn(async (rota: string, p: P = {}) => {
        chamadas.push([rota, p]);
        if (rota === "/api/config_garga/ler") return { equipe: { conectada: true, nome: "Celso Falso" } };
        if (rota === "/api/report_vivo/ler") return pagina();
        if (rota === "/api/acao/preparar") return preparado(p as unknown as Corpo);
        throw new ErroApi(404, "nao_encontrado");
      }) } as unknown as ClienteApi;
    render(<Analisar cliente={cliente} pendente={{ numero: "9100002", caso: C2, grupo: "aprovados" }} aoFechar={() => {}} />);
    const a = await screen.findByRole("radiogroup", { name: "Punição do jogador A" });
    marcar(a, "C2");
    marcar(screen.getByRole("complementary", { name: "Resultado do report" }), "Inválido");
    expect((within(a).getByRole("radio", { name: "C2" }) as HTMLInputElement).checked).toBe(false);
    expect(screen.queryByRole("textbox", { name: "Staff" })).toBeNull();
    await waitFor(() => expect(botao("Concluir")!.disabled).toBe(false));
    fireEvent.click(botao("Concluir")!);
    await waitFor(() => expect(chamadas.find(([r]) => r === "/api/acao/preparar")).toBeTruthy());
    expect(chamadas.find(([r]) => r === "/api/acao/preparar")![1]).toMatchObject({ dados: { staff: "Celso" } });
    fireEvent.click(screen.getByRole("button", { name: "Prova do report" }));
    expect(chamadas[chamadas.length - 1]).toEqual(["/api/report_vivo/abrir_prova", { caso: C2, indice: 0 }]);
    expect(cliente.agir).toHaveBeenCalledTimes(1);       // um clique: o Concluir já gravou
  });
});

describe("Lista e análise na mesma tela (15/12)", () => {
  const cards = [{ numero: "9100002", grupo: "valido", motivo: "", caso: C2 }, { numero: "9100001", grupo: "revisao", motivo: "x", caso: C1 }];
  const ler = (p: P) => (p.caso === C2 ? pagina() : pagina({ caso: C1, numero: "9100001" }));
  const preparar = (c: Corpo) => preparado(c, { numero: c.caso === C2 ? "9100002" : "9100001" });
  const entrar = async (n = "9100002") => {
    fireEvent.click(await screen.findByRole("button", { name: `Analisar o report ${n}` }));
    await screen.findByRole("region", { name: "Responder o report" });
  };

  it("clicar abre ao lado, sem tela cheia; trocar de report guarda o rascunho do outro", async () => {
    abrir({ ler, estado: { analise: true, cards } });
    await entrar();
    expect(screen.queryByRole("region", { name: "Report em tela inteira" })).toBeNull();
    marcar(await resultado(), "Inválido");
    escrever("Motivo (opcional)", "meu rascunho");
    await entrar("9100001");
    expect(screen.queryByRole("textbox", { name: "Motivo (opcional)" })).toBeNull();
    await entrar("9100002");
    expect(((await screen.findByRole("textbox", { name: "Motivo (opcional)" })) as HTMLInputElement).value).toBe("meu rascunho");
  });

  it("filtros: Pendentes, Concluídos e Sem demo; a partida sem demo ganha aviso e botão de baixar todas", async () => {
    const f = abrir({ ler, estado: { analise: true, cards: [{ ...cards[0], partida: "28467757", sem_demo: true }, cards[1]] } });
    expect(await screen.findByText("1 partida sem demo")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Sem demo/ }));
    expect(screen.getByRole("button", { name: "Analisar o report 9100002" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Analisar o report 9100001" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Concluídos/ }));
    expect(screen.getByText("Nenhum report neste filtro.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Baixar a demo" }));
    await waitFor(() => expect(f.de("replay/gerar")).toEqual([["replay/gerar", { partidas: ["28467757"], transcrever: false }]]));
  });

  const concluir = () => botao("Concluir e ir para o próximo")!;

  it("concluir deixa a linha verde (feito) e já abre o próximo; resultado incerto não anda nem pinta", async () => {
    const f = abrir({ ler, preparar, estado: { analise: true, cards } });
    await entrar();
    marcar(await resultado(), "Inválido");
    await assinar();
    fireEvent.click(concluir());
    await confirmar();
    await waitFor(() => expect(screen.getByRole("button", { name: "Analisar o report 9100002" }).textContent).toContain("✓ feito"));
    await waitFor(() => expect(f.de("report_vivo/ler")).toHaveLength(2));
    expect(screen.getByRole("button", { name: "Analisar o report 9100001" }).getAttribute("aria-current")).toBe("true");
    expect(f.agir).toHaveBeenCalledTimes(1);
    cleanup();
    abrir({ ler, preparar, estado: { analise: true, cards }, confirmar: () => { throw new ErroApi(502, "resultado_incerto"); } });
    await entrar();
    marcar(await resultado(), "Inválido");
    await assinar();
    fireEvent.click(concluir());
    await confirmar();
    await screen.findByRole("alert");
    const linha = screen.getByRole("button", { name: "Analisar o report 9100002" });
    expect(linha.textContent).not.toContain("✓ feito");
    expect(linha.getAttribute("aria-current")).toBe("true");
  });

  it("gravando, o staff foi para outro report: a tela não sai de onde ele está", async () => {
    let soltar!: (v: unknown) => void;
    const tres = [...cards, { numero: "9100003", grupo: "valido", motivo: "", caso: "c_" + "C".repeat(22) }];
    abrir({ ler: (p) => (p.caso === tres[2].caso ? pagina({ caso: p.caso, numero: "9100003" }) : ler(p)), preparar,
            estado: { analise: true, cards: tres }, confirmar: () => new Promise((r) => { soltar = r; }) });
    await entrar();
    marcar(await resultado(), "Inválido");
    await assinar();
    fireEvent.click(concluir());
    await confirmar();
    await entrar("9100003");
    await act(async () => { soltar({ executada: true, estado: "feito" }); });
    await waitFor(() => expect(screen.getByRole("button", { name: "Analisar o report 9100002" }).textContent).toContain("✓ feito"));
    expect(screen.getByRole("button", { name: "Analisar o report 9100003" }).getAttribute("aria-current")).toBe("true");
  });

  it("ficha: concluir o jogador valida, mudar ou reabrir tira a validação, e todos com Nada pede o resultado", async () => {
    const f = abrir({ ler, estado: { analise: true, cards } });
    await entrar();
    await resultado(); await assinar();
    const a = screen.getByRole("group", { name: "Reportado A" });
    fireEvent.click(botao("Abrir a ficha de Falso Alfa")!);
    expect(botao("Fechar a ficha de Falso Alfa")!.getAttribute("aria-expanded")).toBe("true");
    expect(botao("Concluir Falso Alfa")!.disabled).toBe(true);
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador A" }), "Alerta");
    expect(a.textContent).toContain("falta concluir");
    fireEvent.click(botao("Concluir Falso Alfa")!);
    expect(a.className).toContain("validado g-alerta");
    expect(botao("Fechar a ficha de Falso Beta")).toBeTruthy();              // abre o que falta
    fireEvent.click(botao("Reabrir Falso Alfa")!);
    expect(a.className).not.toContain("validado");
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador A" }), "Nada");
    fireEvent.click(botao("Concluir Falso Alfa")!);
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador B" }), "Nada");
    fireEvent.click(botao("Concluir Falso Beta")!);
    expect(screen.getByText("Ninguém foi punido: escolha Inválido ou Insuficiente.")).toBeTruthy();
    expect(concluir().disabled).toBe(true);
    marcar(doResultado()!, "Insuficiente");
    expect(concluir().disabled).toBe(false);
    expect(a.className).toContain("validado g-nada");
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("ban: mudar o motivo do banimento tira a validação de todos os jogadores com ban", async () => {
    abrir({ ler, estado: { analise: true, cards } });
    await entrar();
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador B" }), "Ban");
    trocar(await screen.findByRole("combobox", { name: "Motivo do banimento" }), "m1");
    escrever("O que foi falado", "xingou");
    fireEvent.click(botao("Concluir Falso Beta")!);
    expect(botao("Abrir a ficha de Falso Beta")!.textContent).toContain("confirmado");
    marcar(screen.getByRole("radiogroup", { name: "Punição do jogador A" }), "Ban");
    expect(botao("Abrir a ficha de Falso Beta")!.textContent).toContain("confirmado");
    trocar(screen.getByRole("combobox", { name: "Motivo do banimento" }), "m2");
    expect(botao("Abrir a ficha de Falso Beta")!.textContent).toContain("falta concluir");
    expect(botao("Abrir a ficha de Falso Beta")!.textContent).not.toContain("confirmado");
    expect(screen.getByText(/Falta concluir: Falso Alfa e Falso Beta/)).toBeTruthy();
    expect(concluir().disabled).toBe(true);
  });

  it("o nome abre o perfil na GC sem abrir a ficha, e Ver partida abre o replay", async () => {
    const f = abrir({ ler: (p) => ({ ...(ler(p) as P), partida: "28467757" }), estado: { analise: true, cards } });
    await entrar();
    fireEvent.click(botao("Abrir o perfil de Falso Alfa na GC")!);
    expect(botao("Abrir a ficha de Falso Alfa")!.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(botao("Abrir o perfil de Falso Nove na GC")!);
    fireEvent.click(botao(/Ver partida/)!);
    await waitFor(() => expect(f.de("replay/abrir_replay")).toEqual([["replay/abrir_replay", { partida: "28467757" }]]));
    expect(f.de("replay/abrir_perfil").map(([, p]) => p)).toEqual([{ jogador: "7000001" }, { jogador: "7000009" }]);
    fireEvent.click(botao("Chat da partida")!);
    expect(botao("Chat da partida")!.getAttribute("aria-expanded")).toBe("true");
  });

  it("Ver partida: replay_recusou (404 do Replay GC) mostra o aviso de baixar a demo", async () => {
    abrir({ ler: (p) => ({ ...(ler(p) as P), partida: "28467757" }), estado: { analise: true, cards },
      abrirReplay: () => { throw new ErroApi(409, "replay_recusou"); } });
    await entrar();
    fireEvent.click(botao(/Ver partida/)!);
    expect(await screen.findByText(/ainda não foi gerado neste PC/)).toBeTruthy();
  });
});

describe("Conclusão da equipe e link perigoso (07/12)", () => {
  const cards = [{ numero: "9100002", grupo: "valido", motivo: "", caso: C2 }];
  const dado = { resultado: "Cartão 2", punicao: "A: C2", por: "Bia", quando: "07/12 10:00" };

  it("respondido em outro PC: check, o que foi dado e nada lido no site", async () => {
    const f = abrir({ estado: { analise: true, cards }, concluidos: { "9100002": dado } });
    expect(await screen.findByText(/Cartão 2 · A: C2 · por Bia/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Analisar o report 9100002" }));
    expect((await screen.findByRole("article", { name: "Report concluído" })).textContent).toContain("por Bia");
    expect(f.de("report_vivo/ler")).toEqual([]);
  });

  it("site desconhecido: mostra o endereço, sem botão", async () => {
    abrir({ ler: () => pagina({ classes: ["desconhecido"] }), estado: { analise: true, cards } });
    fireEvent.click(await screen.findByRole("button", { name: "Analisar o report 9100002" }));
    expect((await screen.findByText(/Site desconhecido/)).textContent).toContain("https://exemplo.invalid/p");
    expect(botao("Prova do report")).toBeNull();
  });

  it("link perigoso: sem botão de abrir e fora do campo de prova", async () => {
    abrir({ ler: () => pagina({ links: ["https://bit.ly/x"], classes: ["perigoso"] }), estado: { analise: true, cards } });
    fireEvent.click(await screen.findByRole("button", { name: "Analisar o report 9100002" }));
    expect(await screen.findByText(/Link perigoso/)).toBeTruthy();
    expect(botao("Prova do report")).toBeNull();
    await resultado();
    fireEvent.click(screen.getAllByRole("radio", { name: /C2/ })[0]);
    expect((screen.getByRole("textbox", { name: "Link da prova" }) as HTMLInputElement).value).toBe("");
  });
});

describe("Adicionar jogador no report (10/12)", () => {
  it("o botão abre o bloco do jogador extra, o X tira, e o botão volta", async () => {
    abrir();
    await analisar();
    await resultado();
    expect(screen.queryByRole("region", { name: "Outro reportado" })).toBeNull();
    fireEvent.click(botao("+ Adicionar jogador")!);
    expect(screen.getByRole("region", { name: "Outro reportado" })).toBeTruthy();
    expect(botao("+ Adicionar jogador")).toBeNull();
    fireEvent.click(botao("Remover este jogador")!);
    expect(screen.queryByRole("region", { name: "Outro reportado" })).toBeNull();
    expect(botao("+ Adicionar jogador")).toBeTruthy();
  });
});

