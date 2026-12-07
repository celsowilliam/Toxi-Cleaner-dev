import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import App from "../App";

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
    numero: "9100002", resultado: c.decisao === "invalido" ? "Inválido" : "Insuficiente", comentario: "comentário inventado",
    letras: pagina().jogadores, dados: { ...c.dados }, ...resumo },
});

type Opcoes = { ler?: (p: P) => unknown; pendentes?: () => unknown; preparar?: (c: Corpo) => unknown; confirmar?: () => unknown };

function abrir(o: Opcoes = {}) {
  const chamadas: [string, P][] = [];
  const agir = vi.fn(async () => (o.confirmar ?? (() => ({ executada: true, estado: "feito" })))());
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, p: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, p]);
      if (nome === "toxicidade_dia/ultimo") return { limpo: true, dia: "20/11/2026", por: "Admin Inventado", quando: "21/11/2026 09:30" };
      if (nome === "limpar_toxi/estado") return { estado: "terminou", data: "21/11/2026", feitos: 3, parou_em: null, motivo: null, ultimo_dia_gravado: true };
      if (nome === "toxicidade_dia/dia") return dia;
      if (nome === "toxicidade_dia/fila") return { casos: [] };
      if (nome === "acoes_pendentes/lista") return { pendentes: [] };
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
const resultado = () => screen.findByRole("region", { name: "Resultado sem punição" });
const doResultado = () => screen.queryByRole("region", { name: "Resultado sem punição" });
const botao = (n: string) => (n === "Preparar" ? doResultado() && within(doResultado()!).queryByRole("button", { name: n })
  : screen.queryByRole("button", { name: n })) as HTMLButtonElement | null;
async function atePreparar(decisao = "invalido") {
  await analisar();
  const s = await resultado();
  fireEvent.change(within(s).getByRole("combobox"), { target: { value: decisao } });
  fireEvent.change(within(s).getByRole("textbox", { name: "Staff" }), { target: { value: "Staff Falso" } });
  fireEvent.click(botao("Preparar")!);
}
const confirmar = async () => {
  fireEvent.click(await screen.findByRole("checkbox", { name: "Entendo que não pode ser desfeita" }));
  fireEvent.click(botao("Confirmar")!);
};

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
    expect(screen.queryByRole("region", { name: "Resultado sem punição" })).toBeNull();
    expect(f.de("report_vivo/ler")).toEqual([["report_vivo/ler", { caso: C2 }]]);
  });

  it.each([["outro número", { numero: "9100001" }], ["outro caso", { caso: C1 }], ["situação nova", { situacao: "talvez" }],
           ["letra trocada", { jogadores: [{ letra: "B", id: "7000001", nick: "x" }] }], ["sem jogador", { jogadores: [] }]])(
    "186184: leitura com %s não mostra nada", async (_n, extra) => {
      abrir({ ler: () => pagina(extra as P) });
      await analisar();
      expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
      expect(painel().textContent).not.toContain("Falso");
      expect(screen.queryByRole("region", { name: "Resultado sem punição" })).toBeNull();
    });

  it.each([["resolvido", /Já resolvido/], ["duvida", /Confira no site/]])("%s: não oferece gravar", async (situacao, texto) => {
    abrir({ ler: () => pagina({ situacao }) });
    await analisar();
    expect((await screen.findByRole("alert")).textContent).toMatch(texto);
    expect(botao("Preparar")).toBeNull();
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
    expect(painel().textContent).toContain("Confirmação enviada. Sem resposta, confira no site, não repita.");
    expect(botao("Preparar")).toBeNull();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it("dois passos: o corpo leva o caso, todas as letras, staff e observação; nunca número ou ID", async () => {
    const f = abrir();
    await atePreparar();
    await screen.findByRole("region", { name: "Conferência" });
    expect(f.de("acao/preparar")).toEqual([["acao/preparar", { tipo: "toxi.resultado", caso: C2, decisao: "invalido",
      letras: ["A", "B"], dados: { staff: "Staff Falso", obs: "" } }]]);
    expect(botao("Confirmar")!.disabled).toBe(true);
    await confirmar();
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir.mock.calls).toEqual([["/api/acao/confirmar", { tipo: "toxi.resultado", caso: C2, decisao: "invalido",
      letras: ["A", "B"], dados: { staff: "Staff Falso", obs: "" }, confirmacao: "Entendo que não pode ser desfeita" }, "t-acao"]]);
    expect(botao("Preparar")).toBeNull();
  });

  it("sem staff não prepara; mudar um campo descarta o preparado", async () => {
    const f = abrir();
    await analisar();
    const s = await resultado();
    fireEvent.change(within(s).getByRole("combobox"), { target: { value: "insuficiente" } });
    expect(botao("Preparar")!.disabled).toBe(true);
    fireEvent.change(within(s).getByRole("textbox", { name: "Staff" }), { target: { value: "Staff Falso" } });
    fireEvent.click(botao("Preparar")!);
    await screen.findByRole("region", { name: "Conferência" });
    fireEvent.change(within(s).getByRole("textbox", { name: "Observação" }), { target: { value: "outra" } });
    expect(screen.queryByRole("region", { name: "Conferência" })).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each([["outro report", { numero: "9100001" }], ["outro resultado", { resultado: "Insuficiente" }],
           ["outra conta", { letras: [{ letra: "A", id: "7000003", nick: "x" }, pagina().jogadores[1]] }],
           ["outro staff", { dados: { staff: "Outro", obs: "" } }]])("conferência com %s: nada a confirmar", async (_n, extra) => {
    const f = abrir({ preparar: (c) => preparado(c, extra as P) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao("Confirmar")).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("bloqueado mostra o resumo sem confirmar", async () => {
    abrir({ preparar: (c) => ({ bloqueado: true, resumo: preparado(c).resumo }) });
    await atePreparar();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Bloqueado/);
    expect(botao("Confirmar")).toBeNull();
  });

  it("ação desligada (501) no preparar", async () => {
    abrir({ preparar: () => { throw new AcaoIndisponivel(); } });
    await atePreparar();
    expect(await screen.findByText("Esta ação está indisponível neste PC: nada foi feito.")).toBeTruthy();
    expect(botao("Preparar")).toBeNull();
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
    expect(botao("Preparar")).toBeNull();
  });

  it("o report aprovado se pune aqui; o em revisão aponta o Resolver", async () => {
    abrir({ ler: (p) => p.caso === C1 ? pagina({ caso: C1, numero: "9100001" }) : pagina() });
    await analisar();
    await screen.findByRole("region", { name: "Resultado sem punição" });
    expect(screen.queryByText(/Para punir/)).toBeNull();
    expect(screen.getByRole("region", { name: "Ação real" })).toBeTruthy();
    await analisar("9100001");
    expect(await screen.findByText("Para punir, use Resolver neste report.")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Ação real" })).toBeNull();
  });

  it("punido por um passo, o Resultado preparado antes não grava no mesmo report (e vice-versa)", async () => {
    const f = abrir({ preparar: (c) => (c as unknown as { tipo: string }).tipo === "toxi.resultado" ? preparado(c) : {
      token: "t-punir", expira_em: 1, resumo: { numero: "9100002", numero_na_pagina: "9100002", dados: { ...c.dados },
        letras: c.letras.map((l) => { const j = pagina().jogadores.find((x) => x.letra === l)!; const q = { id: j.id, nick: j.nick };
          return { letra: l, salvo: q, pagina: { ...q }, bate: true }; }) } },
      confirmar: () => new Promise(() => {}) });
    await atePreparar();                                                   // o Resultado fica preparado
    const doR = (await resultado());
    await within(doR).findByRole("region", { name: "Conferência" });
    const punir = screen.getByRole("region", { name: "Ação real" });
    fireEvent.click(within(within(punir).getByRole("radiogroup", { name: "Ação do jogador A" })).getByRole("radio", { name: "C2" }));
    fireEvent.change(within(punir).getByRole("combobox", { name: /^Motivo/ }), { target: { value: "5" } });
    fireEvent.change(within(punir).getByRole("textbox", { name: "Prova" }), { target: { value: "https://exemplo.invalid/p" } });
    fireEvent.change(within(punir).getByRole("textbox", { name: "Staff" }), { target: { value: "Staff Falso" } });
    fireEvent.click(within(punir).getByRole("button", { name: "Preparar" }));
    const conferida = await within(punir).findByRole("region", { name: "Conferência" });
    fireEvent.click(within(conferida).getByRole("checkbox", { name: "Entendo que não pode ser desfeita" }));
    // o Resultado já está marcado e não é redesenhado antes do clique
    fireEvent.click(within(doR).getByRole("checkbox", { name: "Entendo que não pode ser desfeita" }));
    const gravarResultado = within(doR).getByRole("button", { name: "Confirmar" });
    fireEvent.click(within(conferida).getByRole("button", { name: "Confirmar" }));
    expect(f.agir).toHaveBeenCalledTimes(1);
    fireEvent.click(gravarResultado);
    expect(f.agir).toHaveBeenCalledTimes(1);
  });
});
