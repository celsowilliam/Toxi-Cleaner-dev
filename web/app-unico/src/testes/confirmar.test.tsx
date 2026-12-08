import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { trocar } from "./trocar";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaPunir from "../punir/TelaPunir";
import { ESPERA } from "../punir/Simulacao";
import { ARMAR } from "../punir/ConfirmarPunir";

// F5: confirmar garga.punir (app_unico/caminho_garga.py) e o andamento por conta. Servidor falso, dados inventados.

type P = Record<string, unknown>;
// no alerta os botões dizem 'Enviar alerta'
const CONFIRMAR = /^Enviar alerta a /;
const catalogo = {
  modalidades: [{ id: "alerta", nome: "Alerta", explicacao: "x", tipo: "garga.punir" }],
  niveis: [{ valor: "1", rotulo: "1" }], nivel_ban: "ban", nivel_padrao: "1", motivos: [],
  alertas: [{ chave: "padrao", nome: "Alerta padrão", assunto: "Assunto", texto: "Texto" }], admin_id: "123", max_contas: 12,
};
const contas = [{ letra: "A", papel: "jogador", entrada: "100001", acao: "Enviar a mensagem" },
  { letra: "B", papel: "jogador", entrada: "100002", acao: "Enviar a mensagem" }];
const textos = { assunto: "Assunto" };
const casoDe = (n: number) => "c_" + String(n).repeat(24);
const rascunho = (n: number, extra: P = {}) => ({ caso: casoDe(n), tipo: "garga.punir", modalidade: "alerta", decisao: "aplicar",
  letras: ["A", "B"], contas, textos, avisos: [], validade_s: 1800, ...extra });
const linhas = contas.map((c) => ({ ...c, id: c.entrada, nick: `Falso ${c.letra}`, banido: false }));
const resumo = (caso: string, extra: P = {}) => ({ modalidade: "alerta", nome: "Alerta", rascunho: caso, linhas, textos, avisos: [],
  admin_id: "123", ...extra });
const preparado = (p: P, extra: P = {}) => ({ token: "t-acao", expira_em: 1, resumo: resumo(p.caso as string, extra) });
const andando = (caso: string, estado: string, alvos: P[], alertas: P[] = []) => ({ estado, caso, mensagem: "", alvos, alertas });

type Opcoes = { tipo?: string; contas?: P[]; preparar?: (p: P) => unknown; confirmar?: () => unknown; andamento?: () => unknown };

function abrir(o: Opcoes = {}) {
  const chamadas: [string, P][] = [];
  let n = 0;
  const agir = vi.fn(async () => (o.confirmar ?? (() => ({ executada: true, estado: "feito" })))());
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, p: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (nome === "punir/catalogo") return catalogo;
      if (nome === "punir/rascunho") return rascunho(++n, { ...(o.contas ? { contas: o.contas } : {}), ...(o.tipo ? { tipo: o.tipo } : {}) });
      if (nome === "acao/preparar") return (o.preparar ?? preparado)(p);
      if (nome === "punir/andamento") return (o.andamento ?? (() => andando("", "parado", [])))();
      throw new ErroApi(404, "nao_encontrado");
    }),
    agir,
  } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}><TelaPunir /></ClienteContexto.Provider>);
  return { chamadas, agir, de: (x: string) => chamadas.filter(([r]) => r === x) };
}
const botao = (nome: string | RegExp) => screen.queryByRole("button", { name: nome }) as HTMLButtonElement | null;
async function atePreparar() {
  await screen.findByRole("tablist", { name: "Tipo de punição" });
  trocar(screen.getByLabelText("Tipo de alerta"), "padrao");
  fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100001 100002" } });
}
const confirmar = async () => {
  await screen.findByRole("button", { name: CONFIRMAR });
  fireEvent.click(botao(CONFIRMAR)!);
};

beforeEach(() => { localStorage.clear(); ESPERA.ms = 0; ARMAR.ms = 0; });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Punir: confirmar e andamento (F5)", () => {
  it("dois passos: só o rascunho e as letras vão; um botão confirma e grava uma vez; o segundo clique de um duplo clique não vale", async () => {
    const f = abrir();
    await atePreparar();
    const c = await screen.findByRole("region", { name: "Conferência" });
    expect(c.textContent).toContain("Falso A");
    const corpo = { tipo: "garga.punir", caso: casoDe(1), decisao: "aplicar", letras: ["A", "B"] };
    expect(f.de("acao/preparar")).toEqual([["acao/preparar", corpo]]);
    fireEvent.click(botao(CONFIRMAR)!, { detail: 2 });
    expect(f.agir).not.toHaveBeenCalled();
    await confirmar();
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir.mock.calls).toEqual([["/api/acao/confirmar", { ...corpo, confirmacao: "Entendo que não pode ser desfeita" }, "t-acao"]]);
    expect(botao("Preparar a punição")).toBeNull();
  });

  it("conta com ação recente: a confirmação avisa e continua liberada", async () => {
    const f = abrir({ preparar: (p: P) => ({ ...preparado(p), recente: "A conta A já recebeu uma ação há 3 min. Confira antes de repetir." }) });
    await atePreparar();
    expect(await screen.findByText(/já recebeu uma ação há 3 min/)).toBeTruthy();
    await confirmar();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it("desligado (501): diz que está desligado e não há o que confirmar", async () => {
    const f = abrir({ preparar: () => { throw new AcaoIndisponivel(); } });
    await atePreparar();
    expect(await screen.findByText("Punir está indisponível neste PC (a chave desta punição está desligada): nada foi feito.")).toBeTruthy();
    expect(botao("Preparar a punição")).toBeNull();
    expect(botao(CONFIRMAR)).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("sem janela: botão apagado até a conferência, com o nick lido; Enter no formulário não envia", async () => {
    let soltar!: () => void;
    const f = abrir({ preparar: (p) => new Promise((r) => { soltar = () => r(preparado(p)); }) });
    await atePreparar();
    await screen.findByText("Conferindo as contas no site...");
    expect(botao(CONFIRMAR)).toBeNull();
    await act(async () => { soltar(); });
    expect(botao("Enviar alerta a 2 jogadores")!.textContent).toBe("Enviar alerta a 2 jogadores");
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.submit(screen.getByLabelText("Jogadores que recebem").closest("form")!);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("botão que acabou de aparecer não aceita clique", async () => {
    ARMAR.ms = 100000;
    const f = abrir();
    await atePreparar();
    await confirmar();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("mudar uma conta apaga o botão e lê de novo", async () => {
    const f = abrir();
    await atePreparar();
    await screen.findByRole("button", { name: CONFIRMAR });
    ESPERA.ms = 100000;
    fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100001 100003" } });
    await waitFor(() => expect(botao(CONFIRMAR)).toBeNull());
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("mexer no formulário durante o envio não perde o resultado; falha não parece sucesso", async () => {
    let responder!: () => void;
    abrir({ confirmar: () => new Promise((_r, falha) => { responder = () => falha(new ErroApi(502, "resultado_incerto")); }) });
    await atePreparar();
    await confirmar();
    fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100009" } });
    await act(async () => { responder(); });
    await new Promise((x) => setTimeout(x, 30));                        // o cartão não pode sumir depois da resposta
    const r = await screen.findByRole("region", { name: "Resultado" });
    expect(r.textContent).toContain("Falso A (ID 100001) INCERTO");
    expect(r.textContent).not.toContain("RECEBEU");
  });

  it("recusado com o formulário já mudado: o pedido antigo sai, não há o que reenviar", async () => {
    let responder!: () => void;
    abrir({ confirmar: () => new Promise((_r, falha) => { responder = () => falha(new ErroApi(409, "nada_aplicado")); }) });
    await atePreparar();
    await confirmar();
    ESPERA.ms = 100000;
    fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100009" } });
    await act(async () => { responder(); });
    await waitFor(() => expect(screen.queryByRole("group", { name: "Pedido" })).toBeNull());
    expect(botao("Conferir de novo")).toBeNull();
  });

  it("gravado: o cartão diz quem recebeu", async () => {
    abrir();
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("region", { name: "Resultado" })).textContent).toContain("JOGADOR Falso A (ID 100001) RECEBEU O ALERTA");
  });

  const troca = (extra: P) => [{ ...linhas[0], ...extra }, linhas[1]];
  it.each<[string, P]>([
    ["outro rascunho", { rascunho: casoDe(9) }], ["outra modalidade", { modalidade: "smurf" }],
    ["outra conta digitada", { linhas: troca({ entrada: "100009" }) }], ["ID diferente do digitado", { linhas: troca({ id: "100009" }) }],
    ["outra ação", { linhas: troca({ acao: "Banir" }) }], ["conta a menos", { linhas: [linhas[0]] }],
    ["duas letras na mesma conta", { linhas: [linhas[0], { ...linhas[1], entrada: "100002", id: "100001" }] }],
    ["texto trocado", { textos: { assunto: "Outro" } }],
  ])("conferência com %s: nada a confirmar", async (_n, extra) => {
    const f = abrir({ preparar: (p) => preparado(p, extra) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao(CONFIRMAR)).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  const S1 = "76561190000000001", S2 = "76561190000000002";
  it.each<[string, P[], P[]]>([
    ["smurf já banida", [{ ...contas[0], papel: "smurf" }, contas[1]], [{ ...linhas[0], papel: "smurf", banido: true }, linhas[1]]],
    ["duas Steam no mesmo ID", [{ ...contas[0], entrada: S1 }, { ...contas[1], entrada: S2 }],
      [{ ...linhas[0], entrada: S1, id: "100001" }, { ...linhas[1], entrada: S2, id: "100001" }]],
  ])("conferência com %s, igual à simulação: nada a confirmar", async (_n, simuladas, vivas) => {
    abrir({ contas: simuladas, preparar: (p) => preparado(p, { linhas: vivas }) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao(CONFIRMAR)).toBeNull();
  });

  it("rascunho de outro tipo (toxi.punir) nunca é preparado", async () => {
    const f = abrir({ tipo: "toxi.punir" });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(f.de("acao/preparar")).toEqual([]);
  });

  it("recusa antes de agir (mesma Steam) mostra o motivo e deixa preparar de novo", async () => {
    abrir({ preparar: () => { throw new ErroApi(409, "mesma_steam"); } });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/mesma Steam/);
    expect(botao("Conferir de novo")).toBeTruthy();
  });

  it("incerto trava as contas, mesmo com um rascunho novo", async () => {
    const f = abrir({ confirmar: () => { throw new ErroApi(502, "resultado_incerto"); } });
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("alert")).textContent).toBe("Resultado incerto: confira no site, não repita.");
    fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100002" } });
    fireEvent.change(screen.getByLabelText("Jogadores que recebem"), { target: { value: "100001 100002" } });
    expect((await screen.findByRole("alert")).textContent).toBe("Resultado incerto: confira no site, não repita.");
    expect(botao("Preparar a punição")).toBeNull();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it("andamento por conta enquanto roda, e os Alertas enviados com o print", async () => {
    let soltar!: (v: unknown) => void;
    let vez = 0;
    const alvo = (letra: string, estado: string, extra: P = {}) => ({ letra, estado, detalhe: "", ...extra });
    const f = abrir({ confirmar: () => new Promise((r) => { soltar = r; }), andamento: () => (++vez === 1
      ? andando(casoDe(1), "executando", [alvo("A", "executando"), alvo("B", "pendente")])
      : andando(casoDe(1), "feito", [alvo("A", "concluido", { print: "https://exemplo.invalid/a" }), alvo("B", "falhou")],
        [{ letra: "A", nome: "Observação falsa", print: "https://exemplo.invalid/a" }])) });
    await atePreparar();
    await confirmar();
    const a = await screen.findByRole("region", { name: "Andamento" });
    expect(within(a).getAllByRole("row").slice(1).map((l) => l.textContent))
      .toEqual(["AFalso A (ID 100001)Executando", "BFalso B (ID 100002)Na fila"]);
    const alertas = await screen.findByRole("region", { name: "Alertas enviados" }, { timeout: 4000 });
    expect(alertas.textContent).toContain("Alertas enviados (1)");
    expect(alertas.textContent).toContain("A · Falso A (ID 100001) · Observação falsa");
    expect(alertas.textContent).toContain("https://exemplo.invalid/a");
    expect(screen.getByText(/a mensagem pode ter ido sem aparecer abaixo/)).toBeTruthy();
    expect(alertas.querySelector("a")).toBeNull();
    expect(botao("Preparar a punição")).toBeNull();
    await act(async () => { soltar({ executada: true, estado: "feito" }); });
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir).toHaveBeenCalledTimes(1);
  }, 10000);

  it("bloqueado não existe nestes tipos: é resposta estranha", async () => {
    abrir({ preparar: (p) => ({ ...preparado(p), bloqueado: true }) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao(CONFIRMAR)).toBeNull();
  });

  it("erro sem trava ainda mostra o andamento do pedido", async () => {
    abrir({ confirmar: () => { throw new ErroApi(409, "nada_aplicado"); }, andamento: () => ({ ...andando(casoDe(1), "erro", []), mensagem: "Parado antes do clique" }) });
    await atePreparar();
    await confirmar();
    expect((await screen.findByRole("region", { name: "Andamento" })).textContent).toContain("Parado antes do clique");
    expect(botao("Conferir de novo")).toBeTruthy();
  });

  it.each<[string, unknown]>([["sem a lista", undefined], ["com print que não é link", [{ letra: "A", nome: "x", print: "javascript:x" }]]])(
    "andamento %s é erro", async (_n, alertas) => {
      abrir({ confirmar: () => new Promise(() => {}), andamento: () => ({ ...andando(casoDe(1), "executando", []), alertas }) });
      await atePreparar();
      await confirmar();
      expect((await screen.findByRole("alert")).textContent).toMatch(/Não consegui ler o andamento/);
      expect(screen.queryByRole("region", { name: "Andamento" })).toBeNull();
    });

  it("andamento de outro rascunho não aparece", async () => {
    const f = abrir({ confirmar: () => new Promise(() => {}), andamento: () => andando(casoDe(9), "executando",
      [{ letra: "A", estado: "concluido", detalhe: "de outro" }]) });
    await atePreparar();
    await confirmar();
    await waitFor(() => expect(f.de("punir/andamento").length).toBeGreaterThan(0));
    expect(screen.queryByRole("region", { name: "Andamento" })).toBeNull();
    expect(screen.getByRole("status").textContent).toMatch(/Confirmação enviada/);
  });
});
