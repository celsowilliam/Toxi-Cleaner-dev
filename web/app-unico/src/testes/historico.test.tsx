import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaMeuHistorico from "../historico/MeuHistorico";
import { contarDecisoes, somarPorPessoa, TelaRegistrosDaEquipe as TelaEquipe, TelaLimpezas, TelaMeuTrabalho, TelaPlacar, TelaReplay } from "../historico/Telas";

// Servidor falso nos formatos do Toxi (historico) e do Replay (historico_replay). Jogador falso: JogadorTeste / 9000001.
type Rotas = Record<string, (p: Record<string, unknown>) => unknown>;

function falso(rotas: Rotas) {
  const chamadas: [string, Record<string, unknown>][] = [];
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: Record<string, unknown> = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, params]);
      const f = rotas[nome];
      if (!f) throw new ErroApi(404, "nao_encontrado");
      return f(params);
    }) as ClienteApi["ler"],
    agir: vi.fn(async () => { throw new Error("nada de ação no histórico"); }) as ClienteApi["agir"],
  };
  return { cliente, chamadas };
}

const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Histórico > Meu trabalho", () => {
  const reports = (p: Record<string, unknown>) => ({
    periodo: p.periodo, grupos: [{ chave: "aprovados", rotulo: "Aprovados" }, { chave: "sem_prova", rotulo: "Sem prova" }],
    kpis: { total: 30, media: 7.5, pico_valor: 12, pico_rotulo: "Sem 47", aprovados: 18, por_grupo: { aprovados: 18, sem_prova: 12 } },
    barras: [{ rotulo: "Sem 46", grupos: { aprovados: 4, sem_prova: 2 } }, { rotulo: "Sem 47", grupos: { aprovados: 8, sem_prova: 4 } }],
  });

  it("mostra os números do período e troca o período", async () => {
    const { cliente, chamadas } = falso({ "historico/reports_gc": reports });
    com(cliente, <TelaMeuTrabalho />);
    expect(await screen.findByText("60% do total")).toBeTruthy();
    expect(screen.getByText("7,5")).toBeTruthy();
    const barras = screen.getByLabelText("Reports por período");
    expect(within(barras).getByText("12")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Ano" }));
    await waitFor(() => expect(chamadas[chamadas.length - 1]).toEqual(["historico/reports_gc", { periodo: "ano" }]));
  });

  it("filtra por modalidade: total, média, pico, barras e tabela são só dela, sem pedir de novo", async () => {
    const { cliente, chamadas } = falso({ "historico/reports_gc": reports });
    com(cliente, <TelaMeuTrabalho />);
    const grupo = await screen.findByRole("radiogroup", { name: "Modalidade" });
    expect(within(grupo).getAllByRole("radio").map((r) => r.textContent)).toEqual(["Todas", "Aprovados", "Sem prova"]);
    fireEvent.click(within(grupo).getByRole("radio", { name: "Sem prova" }));
    const kpis = [...document.querySelectorAll(".kpi")].map((k) => k.textContent);
    expect(kpis).toEqual(["Reports6", "Média3,0por período", "Pico4Sem 47", "Do total20%30 no período"]);
    expect(within(screen.getByLabelText("Reports por período")).getByText("4")).toBeTruthy();
    expect(within(screen.getByLabelText("Por resultado")).getAllByRole("row")).toHaveLength(1);
    fireEvent.click(within(grupo).getByRole("radio", { name: "Todas" }));
    expect(screen.getByText("60% do total")).toBeTruthy();
    expect(chamadas).toHaveLength(1);
  });

  it("fonte não ligada vira aviso, não erro estranho", async () => {
    const { cliente } = falso({ "historico/reports_gc": erro(503, "fonte_indisponivel") });
    com(cliente, <TelaMeuTrabalho />);
    expect(await screen.findByText("Esta fonte não está disponível.")).toBeTruthy();
  });
});

describe("Histórico > Equipe", () => {
  const regs = { registros: [
    { id: "1", acao: "ban", quando: "21/11 10:00", quem: "StaffTeste", tipo: "smurf", titulo: "Baniu JogadorTeste", detalhes: ["Report #187312"] },
    { id: "2", acao: "cartao", quando: "21/11 11:00", quem: "OutroStaff", tipo: "toxicidade", titulo: "Deu cartão 2 em 9000001", detalhes: [] },
  ] };

  it("a lista não mostra o alvo; só o detalhe do registro aberto mostra", async () => {
    const { cliente } = falso({ "historico/equipe": () => regs });
    com(cliente, <TelaEquipe />);
    const lista = await screen.findByRole("listbox", { name: "Registros" });
    expect(within(lista).getByText("smurf · Ban · StaffTeste")).toBeTruthy();
    expect(screen.queryByText(/JogadorTeste/)).toBeNull();
    expect(screen.queryByText(/9000001/)).toBeNull();
    fireEvent.click(within(lista).getByText("smurf · Ban · StaffTeste"));
    expect(screen.getByRole("heading", { name: "Baniu JogadorTeste" })).toBeTruthy();
    expect(screen.getByText("Report #187312")).toBeTruthy();
  });

  it("Toxicidade e Smurf filtram a lista sem pedir de novo", async () => {
    const { cliente, chamadas } = falso({ "historico/equipe": () => regs });
    com(cliente, <TelaMeuHistorico />);
    const quantos = () => within(screen.getByRole("listbox", { name: "Registros" })).queryAllByRole("option").map((o) => o.textContent);
    await screen.findByRole("listbox", { name: "Registros" });
    expect(quantos()).toHaveLength(2);
    fireEvent.click(screen.getByRole("tab", { name: "Toxicidade" }));
    expect(quantos()).toEqual([expect.stringContaining("OutroStaff")]);
    fireEvent.click(screen.getByRole("tab", { name: "Smurf" }));
    expect(quantos()).toEqual([expect.stringContaining("StaffTeste")]);
    expect(chamadas.map(([, p]) => p)).toEqual([{ acao: "todos", limite: 300 }]);
  });

  it("Só este PC: busca nos registros daqui e o jogador só aparece no detalhe", async () => {
    const linha = (id: string, tipo: string) => ({ id, tipo, status: "Punida", data: "01/01/2026", nivel: "", prova: "", perfil: `https://beta.gamersclub.com.br/player/${id}` });
    const { cliente } = falso({ "historico/equipe": () => regs, "punir/registros": () => ({
      incertas: [], admin_id: "1", placar: null, planilhas: [], planilha: "", lido_em: "10:00", smurf: { total_links: 1, links: [linha("9000001", "Smurf")], sessao: [] },
      toxicidade: { total_links: 1, links: [linha("9000002", "Toxicidade")], sessao: [], resumo: { punidos: 0, banidos: 0, alertas: 0, por_nivel: {} } } }) });
    com(cliente, <TelaEquipe />);
    fireEvent.change(await screen.findByLabelText("De onde"), { target: { value: "pc" } });
    await screen.findByText("Smurf · Punida");
    expect(screen.queryByText("9000001")).toBeNull();
    fireEvent.change(screen.getByRole("searchbox", { name: "Buscar" }), { target: { value: "9000002" } });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    expect(await screen.findByText("Toxicidade · Punida")).toBeTruthy();
    expect(screen.queryByText("Smurf · Punida")).toBeNull();
    fireEvent.click(screen.getByText("Toxicidade · Punida"));
    expect(screen.getByRole("heading", { name: "9000002" })).toBeTruthy();
  });

  it("busca no app e Atualizar lê de novo", async () => {
    const { cliente, chamadas } = falso({ "historico/equipe": () => regs });
    com(cliente, <TelaEquipe />);
    await screen.findByRole("listbox", { name: "Registros" });
    fireEvent.change(screen.getByRole("searchbox", { name: "Buscar" }), { target: { value: " 187312 " } });
    expect(chamadas).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await waitFor(() => expect(chamadas).toHaveLength(2));
    fireEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    await waitFor(() => expect(chamadas).toHaveLength(3));
    expect(chamadas.slice(1)).toEqual([1, 2].map(() => ["historico/equipe", { acao: "todos", limite: 300, busca: "187312" }]));
    expect(localStorage.length).toBe(0);
  });

  it("filtra por ação e explica a equipe não conectada", async () => {
    let vez = 0;
    const { cliente, chamadas } = falso({ "historico/equipe": () => { vez += 1; if (vez > 1) throw new ErroApi(409, "equipe_nao_conectada"); return regs; } });
    com(cliente, <TelaEquipe />);
    await screen.findByRole("listbox", { name: "Registros" });
    fireEvent.change(screen.getByLabelText("Ação"), { target: { value: "cartao" } });
    expect(await screen.findByText(/não está conectado à equipe/)).toBeTruthy();
    expect(chamadas[chamadas.length - 1]?.[1]).toEqual({ acao: "cartao", limite: 300 });
  });
});

describe("Histórico > Placar", () => {
  it("soma por staff, do maior para o menor", async () => {
    const { cliente, chamadas } = falso({ "historico/placar": () => ({ linhas: [
      { dia: "2026-11-20", nome: "B", smurfs: 1, principais: 1 }, { dia: "2026-11-21", nome: "A", smurfs: 3, principais: 0 },
      { dia: "2026-11-21", nome: "B", smurfs: 2, principais: 0 }] }) });
    com(cliente, <TelaPlacar />);
    const tabela = await screen.findByRole("table");
    const linhas = within(tabela).getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(linhas).toEqual(["B314", "A303"]);
    const p = chamadas[0][1] as { desde: string; ate: string };
    expect(p.desde <= p.ate && /^\d{4}-\d{2}-\d{2}$/.test(p.desde)).toBe(true);
    expect(somarPorPessoa([])).toEqual([]);
  });

  it("período invertido nem consulta", async () => {
    const { cliente, chamadas } = falso({ "historico/placar": () => ({ linhas: [] }) });
    const { container } = com(cliente, <TelaPlacar />);
    await screen.findByText("Ninguém pontuou neste período.");
    const [de] = container.querySelectorAll("input[type=date]");
    fireEvent.change(de, { target: { value: "2099-01-01" } });
    expect(await screen.findByText("O começo tem de ser antes do fim.")).toBeTruthy();
    expect(chamadas).toHaveLength(1);
  });
});

const linha = (numero: string, categoria: string, situacao: string, motivo = "") => ({
  numero, resultado: "x", grupo: categoria === "valido" ? "aprovados" : "smurf", categoria, situacao, motivo, hora: "", em_revisao: false, caso: null });
const rotasDoDia = (reports: ReturnType<typeof linha>[]) => ({
  "historico/limpezas_dias": () => ({ dias: [{ data: "21/11/2026", quantidade: reports.length }] }),
  "toxicidade_dia/dia": () => ({ data: "21/11/2026", reports, contagens: { total: reports.length, revisao: 0,
    por_categoria: Object.fromEntries(reports.map((r) => [r.categoria, reports.filter((x) => x.categoria === r.categoria).length])) } }),
  "report_vivo/pendentes": () => ({ data: "21/11/2026", reports: [] }),
  "toxicidade_dia/detalhe": (p: Record<string, unknown>) => ({ numero: p.numero, provas: "https://exemplo.invalid/p", porque: "" }),
});

describe("Histórico > Limpezas por dia", () => {
  it("só lê o dia escolhido; linha sem motivo não ganha etiqueta; clicar abre os detalhes", async () => {
    const { cliente, chamadas } = falso(rotasDoDia([linha("187312", "valido", "válido ✅"), linha("187313", "smurf", "Inválido - Smurf ❌")]));
    com(cliente, <TelaLimpezas />);
    expect(chamadas.some(([n]) => n === "toxicidade_dia/dia")).toBe(false);
    fireEvent.click(await screen.findByRole("option", { name: /21\/11\/2026/ }));
    expect(await screen.findByText("#187312")).toBeTruthy();
    expect(screen.queryByText(/Motivo não guardado/)).toBeNull();
    expect(screen.getByText(/não é caso deste canal/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Responder" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Detalhes do report 187313" }));
    expect(await screen.findByText("https://exemplo.invalid/p")).toBeTruthy();
    expect(chamadas[chamadas.length - 1]).toEqual(["toxicidade_dia/detalhe", { numero: "187313" }]);
  });
});

describe("Histórico > Replay", () => {
  const rotas: Rotas = {
    "historico_replay/resumo": () => ({ jogadores: 4, partidas: 3, casos: 6, sem_veredito: 2, importado_em: "21/11/2026 10:00" }),
    "historico_replay/semanas": () => ({ semanas: [{ semana: "2026-W47", casos: 6, jogadores: 4, com_veredito: 4 }] }),
    "historico_replay/quadro": () => ({ quadro: [{ tipo: "semana", ident: "2026-W47", pessoa: "StaffTeste", fonte: "analisou", estado: "ok",
      semana: "2026-W47", quando: "", n_analisados: 3,
      decisoes: { "9000001": { decisao: "Cartão 1", quando: "" }, "9000002": { decisao: "Nada", quando: "" }, "9000003": { decisao: "Nada", quando: "" } } }] }),
  };

  it("resumo, semanas e quadro do time, com as decisões só contadas (sem ID de jogador)", async () => {
    const { cliente, chamadas } = falso(rotas);
    com(cliente, <TelaReplay />);
    expect(await screen.findByText("Importado em 21/11/2026 10:00")).toBeTruthy();
    expect(await screen.findByText("4/6")).toBeTruthy();
    expect(await screen.findByText("Nada: 2 · Cartão 1: 1")).toBeTruthy();
    expect(screen.queryByText(/900000/)).toBeNull();
    expect(chamadas.find(([n]) => n === "historico_replay/quadro")?.[1]).toEqual({ tipo: "semana" });
    expect(chamadas.some(([n]) => /buscar|jogador/.test(n))).toBe(false);
  });

  it("sem dados importados explica, e nada é gravado nem chamado como ação", async () => {
    const { cliente } = falso({ ...rotas, "historico_replay/resumo": erro(404, "banco_nao_importado") });
    const grava = vi.spyOn(Storage.prototype, "setItem");
    com(cliente, <TelaReplay />);
    expect(await screen.findByText(/ainda não foram importados/)).toBeTruthy();
    expect(cliente.agir).not.toHaveBeenCalled();
    expect(grava).not.toHaveBeenCalled();
    expect(contarDecisoes({})).toBe("—");
  });
});

describe("Histórico > Limpezas por dia: modalidade", () => {
  it("mostra só os reports do resultado escolhido", async () => {
    const { cliente } = falso(rotasDoDia([linha("9100001", "smurf", "Inválido - Smurf ❌"), linha("9100002", "valido", "válido ✅")]));
    com(cliente, <TelaLimpezas />);
    fireEvent.click(await screen.findByRole("option", { name: /21\/11\/2026/ }));
    fireEvent.change(await screen.findByRole("combobox"), { target: { value: "Inválido - Smurf" } });
    expect(await screen.findByText("#9100001")).toBeTruthy();
    expect(screen.queryByText("#9100002")).toBeNull();
  });
});
