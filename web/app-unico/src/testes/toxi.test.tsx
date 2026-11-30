import { waitFor, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import App from "../App";
import { DECISOES } from "../reports/casoAberto";

// ToxiCleaner (Limpar Toxi, Devolver RP, Limpeza) e Punir > Fila. Servidor falso no contrato do LEIAME de
// app_unico/secoes/toxicidade_dia. Só dados inventados.

type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

const C1 = "c_" + "A".repeat(22), C2 = "c_" + "B".repeat(22);
const report = (numero: string, situacao: string, categoria: string, grupo: string, extra: P = {}) => ({
  numero, resultado: "texto do resultado", grupo, categoria, situacao, motivo: "", hora: "10:15",
  em_revisao: grupo === "revisao", caso: grupo === "revisao" ? C1 : null, ...extra,
});
const REPORTS = [
  report("9100001", "Revisão Manual ⚠️", "revisao", "revisao", { motivo: "precisa ouvir" }),
  report("9100002", "válido ✅", "valido", "aprovados"),
  report("9100003", "Inválido - Smurf ❌", "smurf", "smurf"),
  report("9100004", "inválido ❌", "invalido", "duplicado", { motivo: "Duplicado do #9100002", hora: "" }),
];
function doDia(data: string, reports: ReturnType<typeof report>[] = REPORTS, extra: P = {}) {
  const por: Record<string, number> = {};
  for (const r of reports) por[r.categoria] = (por[r.categoria] ?? 0) + 1;
  return { data, contagens: { total: reports.length, revisao: reports.filter((r) => r.em_revisao).length, por_categoria: por }, reports, ...extra };
}
const DIAS = { dias: [{ data: "21/11/2026", quantidade: 4 }, { data: "20/11/2026", quantidade: 1 }] };
const naFila = (caso = C1, numero = "9100001", extra: P = {}) => ({ caso, numero, data: "21/11/2026", estado: "ok", letras: ["A", "B"], ...extra });
const doCaso = { caso: C1, numero: "9100001", estado: "ok", letras: ["A", "B"] };

const ultimo = { limpo: true, dia: "20/11/2026", por: "Admin Inventado", quando: "21/11/2026 09:30" };
const escolherDia = (iso: string) => fireEvent.change(screen.getByLabelText("Dia"), { target: { value: iso } });
const normais: Rotas = {
  "toxicidade_dia/ultimo": () => ultimo,
  "toxicidade_dia/dias": () => DIAS,
  "toxicidade_dia/dia": (p) => p.data === "21/11/2026" ? doDia("21/11/2026") : doDia("20/11/2026", [report("9000009", "válido ✅", "valido", "aprovados")]),
  "toxicidade_dia/fila": () => ({ casos: [naFila(), naFila(C2, "9000008", { data: "", estado: "nao_consegui_ler", letras: [] })] }),
  "caso_aberto/casos": () => ({ casos: [doCaso] }),
  "caso_aberto/caso": () => ({ ...doCaso, decisoes: DECISOES.map(([valor, texto]) => ({ valor, texto })), quem_decide: "Quem decide é o staff." }),
  "smurf/par_estado": () => ({ estado: "pronto", id: 1, steams: ["76561190000000001", "76561190000000002"],
    contas: { A: { emac: { nick: "NickInventado" } } } }),
};

function abrir(hash: string, rotas: Rotas = {}) {
  const r = { ...normais, ...rotas };
  const chamadas: [string, P][] = [];
  const agir = vi.fn();
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/", "");
      if (nome.startsWith("caso_aberto/presenca")) return { caso: params.caso, aviso: "" };
      if (nome === "toxicidade_dia/ultimo") return r[nome](params);      // lida à parte; tem os testes dela
      if (nome === "report_vivo/pendentes") return { data: params.data, reports: [] };   // idem: analisar.test.tsx
      chamadas.push([nome, params]);
      if (!r[nome]) throw new ErroApi(404, "nao_encontrado");
      return r[nome](params);
    }),
    agir,
  } as unknown as ClienteApi;
  window.location.hash = hash;
  const tela = render(<App cliente={cliente} />);
  return { chamadas, agir, tela, rotas: () => chamadas.map(([n]) => n) };
}
const principal = () => screen.getByRole("main");
const botao = (nome: string | RegExp) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
const cards = () => [...principal().querySelectorAll(".card-report")];
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };
const naoLeu = async () => expect((await screen.findByRole("alert")).textContent).toMatch(/Não consegui ler|Erro de leitura/);

beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Limpar Toxi", () => {
  it("abre no dia mais recente, com placar, filtros e um card por report", async () => {
    const f = abrir("#/toxi/toxicidade");
    const regiao = await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    expect(f.chamadas).toEqual([["toxicidade_dia/dias", {}], ["toxicidade_dia/dia", { data: "21/11/2026" }]]);
    expect([...regiao.querySelectorAll(".placar b")].map((b) => b.textContent)).toEqual(["2", "2"]);   // revisão passa
    expect(within(regiao).getAllByRole("tab").map((t) => t.textContent))
      .toEqual(["Todos 4", "Válidos 1", "Hack 0", "Smurf 1", "Hack/Smurf 0", "Outros inválidos 1", "Revisão 1"]);
    expect(cards().map((c) => c.className)).toEqual(["card-report cat-revisao", "card-report cat-valido", "card-report cat-smurf", "card-report cat-invalido"]);
    expect(cards()[0].textContent).toBe("#9100001 Revisão Manual ⚠️precisa ouvir10:15Resolver");
    expect(principal().textContent).not.toContain("texto do resultado");
  });

  it("filtro mostra só a categoria e trocar de dia lê o dia escolhido", async () => {
    abrir("#/toxi/toxicidade");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    fireEvent.click(screen.getByRole("tab", { name: "Smurf 1" }));
    expect(cards().map((c) => c.querySelector("b")!.textContent)).toEqual(["#9100003"]);
    escolherDia("2026-11-20");
    await screen.findByRole("region", { name: "Reports de 20/11/2026" });
    expect(cards().map((c) => c.querySelector("b")!.textContent)).toEqual(["#9000009"]);   // o filtro volta a "Todos"
  });

  it("rodar a limpeza está desligado e manda usar o Clássico", async () => {
    const f = abrir("#/toxi/toxicidade");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    expect(botao("Limpar").disabled).toBe(true);
    fireEvent.click(botao("Limpar"));
    expect(principal().textContent).toContain("use o Clássico");
    expect(f.rotas()).toEqual(["toxicidade_dia/dias", "toxicidade_dia/dia"]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  const resolver = () => botao("Resolver o report 9100001");
  const aberto = () => screen.queryByRole("article", { name: "Caso aberto" });

  it("só o report em revisão tem Resolver, e ele abre aquele caso ali mesmo", async () => {
    const f = abrir("#/toxi/toxicidade");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    expect(within(principal()).getAllByRole("button", { name: /^Resolver o report/ })).toHaveLength(1);
    expect(aberto()).toBeNull();
    fireEvent.click(resolver());
    expect(await screen.findByRole("radiogroup", { name: "Decisão" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 3, name: "Caso 9100001" })).toBeTruthy();
    expect(resolver().getAttribute("aria-expanded")).toBe("true");
    expect(window.location.hash).toBe("#/toxi/toxicidade");                    // o id não vai para o endereço
    expect(f.chamadas.slice(2)).toEqual([["caso_aberto/casos", {}], ["caso_aberto/caso", { caso: C1 }]]);
    expect(localStorage.length).toBe(0);
    fireEvent.click(botao("Fechar"));
    expect(aberto()).toBeNull();
  });

  it.each<[string, () => void]>([
    ["trocar de filtro", () => fireEvent.click(screen.getByRole("tab", { name: "Revisão 1" }))],
    ["trocar de dia", () => escolherDia("2026-11-20")],
    ["Atualizar", () => fireEvent.click(botao("Atualizar"))],
    ["clicar de novo em Resolver", () => fireEvent.click(resolver())],
  ])("%s fecha o caso aberto", async (_n, fazer) => {
    abrir("#/toxi/toxicidade");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    fireEvent.click(resolver());
    await screen.findByRole("radiogroup", { name: "Decisão" });
    fazer();
    await waitFor(() => expect(aberto()).toBeNull());
  });

  it.each<[string, P]>([
    ["o id saiu da lista", { casos: [{ ...doCaso, caso: C2 }] }],
    ["o id é o mesmo mas o número é outro (186184)", { casos: [{ ...doCaso, numero: "9100099" }] }],
    ["a lista ficou vazia", { casos: [] }],
  ])("Resolver quando %s: avisa e não abre caso nenhum", async (_n, lista) => {
    const f = abrir("#/toxi/toxicidade", { "caso_aberto/casos": () => lista });
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    fireEvent.click(botao("Resolver o report 9100001"));
    expect((await screen.findByRole("alert")).textContent).toContain("Não achei o report 9100001");
    expect(f.rotas()).not.toContain("caso_aberto/caso");
    expect(screen.queryByRole("radiogroup")).toBeNull();
  });

  it("503 é 'não consegui ler', sem zero e sem card", async () => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dias": erro(503, "nao_consegui_ler") });
    await naoLeu();
    expect(principal().textContent).toContain("Não consegui ler");
    expect(principal().querySelector(".placar")).toBeNull();
    expect(principal().textContent).not.toMatch(/Nenhuma limpeza|Todos 0/);
  });

  it("503 só no dia: não mostra placar nem lista", async () => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dia": erro(503, "nao_consegui_ler") });
    await naoLeu();
    expect(principal().querySelector(".placar")).toBeNull();
  });

  it("lista de dias vazia, lida, diz que não há limpeza", async () => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dias": () => ({ dias: [] }) });
    expect(await screen.findByText("Nenhuma limpeza salva neste PC. Escolha um dia.")).toBeTruthy();
  });

  it.each<[string, unknown]>([
    ["sem a lista", {}],
    ["campo a mais", { ...DIAS, nick: "x" }],
    ["campo a mais no dia", { dias: [{ data: "21/11/2026", quantidade: 4, nick: "x" }] }],
    ["data errada", { dias: [{ data: "ontem", quantidade: 4 }] }],
    ["quantidade zero", { dias: [{ data: "21/11/2026", quantidade: 0 }] }],
    ["dia repetido", { dias: [DIAS.dias[0], DIAS.dias[0]] }],
  ])("dias com %s: erro", async (_n, resposta) => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dias": () => resposta });
    await naoLeu();
    expect(screen.queryByRole("option")).toBeNull();
  });

  const ruim = (extra: P, i = 0) => doDia("21/11/2026", REPORTS.map((r, n) => (n === i ? { ...r, ...extra } : r)));
  const base = doDia("21/11/2026");
  it.each<[string, unknown]>([
    ["outro dia", doDia("20/11/2026")],
    ["campo a mais", { ...base, nick: "x" }],
    ["jogador no report", ruim({ jogadores: ["NickInventado"] })],
    ["link no motivo", ruim({ motivo: "prova em https://exemplo.invalid/x" })],
    ["Steam no motivo", ruim({ motivo: "conta 76561190000000001" })],
    ["IP no motivo", ruim({ motivo: "ip 10.0.0.1" })],
    ["e-mail no resultado", ruim({ resultado: "x@exemplo.test" })],
    ["número que não é texto", ruim({ numero: 9100001 })],
    ["número ruim e jogador no report", ruim({ numero: "x", jogadores: ["NickInventado"] })],
    ["número ruim e link no motivo", ruim({ numero: "x", motivo: "https://exemplo.invalid/x" })],
    ["número ruim e total que não fecha", { ...ruim({ numero: "x" }), contagens: { ...base.contagens, total: 9 } }],
    ["situação desconhecida", ruim({ situacao: "Banido" }, 1)],
    ["categoria que não é a da situação", ruim({ categoria: "hack" }, 1)],
    ["revisão sem caso", ruim({ caso: null })],
    ["caso em report fora da revisão", ruim({ caso: C2 }, 1)],
    ["em_revisao trocado", ruim({ em_revisao: true, caso: C2 }, 1)],
    ["número repetido", ruim({ numero: "9100001" }, 1)],
    ["total que não fecha", { ...base, contagens: { ...base.contagens, total: 9 } }],
    ["revisão que não fecha", { ...base, contagens: { ...base.contagens, revisao: 0 } }],
    ["categoria que não fecha", { ...base, contagens: { ...base.contagens, por_categoria: { ...base.contagens.por_categoria, smurf: 5 } } }],
    ["categoria a mais", { ...base, contagens: { ...base.contagens, por_categoria: { ...base.contagens.por_categoria, hack: 0 } } }],
  ])("dia com %s: erro, nada é mostrado", async (_n, resposta) => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dia": () => resposta });
    await naoLeu();
    expect(cards()).toHaveLength(0);
    expect(document.body.textContent).not.toMatch(/NickInventado|76561190000000001|exemplo/);
  });
});

describe("Limpar Toxi: último dia limpo e seletor de dia", () => {
  it("mostra só o último dia limpo da equipe, sem listar os outros, e leva até ele", async () => {
    abrir("#/toxi/toxicidade");
    const u = await screen.findByRole("status", { name: "Último dia limpo" });
    expect(u.textContent).toBe("Último dia limpo da equipe20/11/2026por Admin Inventado em 21/11/2026 09:30Ver este dia");
    expect(screen.queryByRole("listbox", { name: "Dia" })).toBeNull();
    expect(screen.queryByRole("option")).toBeNull();
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    fireEvent.click(botao("Ver este dia"));
    expect(await screen.findByRole("region", { name: "Reports de 20/11/2026" })).toBeTruthy();
    expect((screen.getByLabelText("Dia") as HTMLInputElement).value).toBe("2026-11-20");
    expect(screen.queryByRole("region", { name: "Reports de 21/11/2026" })).toBeNull();      // um dia por vez
  });

  it.each<[string, () => unknown, RegExp]>([
    ["sem equipe", erro(409, "equipe_nao_conectada"), /não está conectado à equipe/],
    ["limite", erro(503, "limite_de_leituras"), /limite de leituras/],
    ["falha", erro(503, "nao_consegui_ler"), /Não consegui ler o último dia limpo/],
    ["campo a mais", () => ({ ...ultimo, ip: "x" }), /Erro de leitura/],
    ["limpo sem dia", () => ({ ...ultimo, dia: null }), /Erro de leitura/],
    ["texto no dia", () => ({ ...ultimo, dia: "ontem" }), /Erro de leitura/],
    ["link no nome", () => ({ ...ultimo, por: "https://exemplo.invalid" }), /Erro de leitura/],
  ])("%s: mostra o erro, nunca 'não limpo', e o dia continua lendo", async (_n, resposta, frase) => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/ultimo": resposta });
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(principal().textContent).not.toMatch(/ainda não registrou|exemplo\.invalid/);
    expect(await screen.findByRole("region", { name: "Reports de 21/11/2026" })).toBeTruthy();
  });

  it("a nuvem respondeu que não há nenhum: diz isso", async () => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/ultimo": () => ({ limpo: false, dia: null, por: "", quando: null }) });
    expect(await screen.findByText("A equipe ainda não registrou nenhum dia limpo.")).toBeTruthy();
  });

  it("escolher um dia sem report diz isso; dá para escolher mesmo sem nenhum dia salvo", async () => {
    const f = abrir("#/toxi/toxicidade", {
      "toxicidade_dia/dias": () => ({ dias: [] }),
      "toxicidade_dia/dia": (p) => ({ data: p.data, contagens: { total: 0, revisao: 0, por_categoria: {} }, reports: [] }),
    });
    expect(await screen.findByText("Nenhuma limpeza salva neste PC. Escolha um dia.")).toBeTruthy();
    escolherDia("2026-11-05");
    expect(await screen.findByText("Nenhum report salvo em 05/11/2026 neste PC.")).toBeTruthy();
    expect(f.chamadas[f.chamadas.length - 1]).toEqual(["toxicidade_dia/dia", { data: "05/11/2026" }]);
  });

  it("recolher a lista esconde filtros e cards, e fecha o caso aberto", async () => {
    abrir("#/toxi/toxicidade");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    fireEvent.click(botao("Resolver o report 9100001"));
    await screen.findByRole("radiogroup", { name: "Decisão" });
    fireEvent.click(botao("Recolher a lista"));
    expect(cards()).toHaveLength(0);
    expect(screen.queryByRole("radiogroup")).toBeNull();
    expect(screen.queryByRole("tablist", { name: "Mostrar somente" })).toBeNull();
    fireEvent.click(botao("Mostrar a lista"));
    expect(cards()).toHaveLength(4);
  });
});

describe("Limpeza saiu do menu", () => {
  it("o endereço antigo cai no Limpar Toxi, que mostra as contagens do dia e as ações desligadas", async () => {
    abrir("#/toxi/limpeza");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    expect(window.location.hash).toBe("#/toxi/toxicidade");
    expect(screen.getByRole("tab", { name: "Todos 4" })).toBeTruthy();
    expect(botao("Limpar").disabled).toBe(true);
  });
});

describe("Devolver RP: o formulário antigo, desligado", () => {
  const controles = () => [...principal().querySelectorAll("fieldset input, fieldset select, fieldset button")];

  it.each<[string, string[], string[]]>([
    ["partida", ["ID da partida", "Motivo"], ["Buscar", "Preencher quem perdeu", "Limpar", "Devolver RP"]],
    ["jogador", ["ID do jogador (GC ID)", "RP a adicionar (negativo retira)", "Motivo", "Desafio RP restantes", "Freeze RP restantes"],
      ["Buscar", "Enviar", "Alterar Desafio RP", "Alterar Freeze RP"]],
  ])("por %s: tudo desligado, sem nenhum pedido ao app", (aba, campos, botoes) => {
    const f = abrir(`#/toxi/rp/${aba}`);
    const form = screen.getByRole("group", { name: `Devolver RP por ${aba}` });
    for (const c of campos) expect(within(form).getByLabelText(c)).toBeTruthy();
    expect(within(form).getAllByRole("button").map((b) => b.textContent)).toEqual(botoes);
    expect(controles().length).toBe(campos.length + botoes.length);
    expect(controles().every((x) => x.matches(":disabled"))).toBe(true);
    for (const b of within(form).getAllByRole("button")) { fireEvent.click(b); fireEvent.keyDown(b, { key: "Enter" }); }
    expect(principal().textContent).toContain("use o Clássico");
    expect(principal().querySelector("form")).toBeNull();
    expect(f.chamadas).toEqual([]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("trocar de aba muda o endereço, e o código da tela não fala com o app", () => {
    abrir("#/toxi/rp");
    fireEvent.click(screen.getByRole("tab", { name: "Por jogador" }));
    expect(window.location.hash).toBe("#/toxi/rp/jogador");
    const fonte = Object.values(import.meta.glob("../toxi/TelaDevolverRp.tsx", { query: "?raw", import: "default", eager: true }))[0] as string;
    expect(fonte).not.toMatch(/useCliente|contexto|\/api\/|\.agir\b|\.ler\b|\bfetch\(/);
  });
});

describe("Punir > Fila", () => {
  const toxi = () => screen.getByRole("region", { name: "Toxicidade" });
  const caixa = () => screen.getByRole("region", { name: "Smurf" });

  it("lista os casos em revisão e o caso de smurf, sem nick nem Steam", async () => {
    const f = abrir("#/punir/fila");
    await within(toxi()).findByText("#9100001");
    expect(within(toxi()).getAllByRole("row").slice(1).map((l) => [...l.querySelectorAll("td")].slice(0, 3).map((c) => c.textContent)))
      .toEqual([["#9100001", "21/11/2026", "A, B"], ["#9000008", "Sem data", "Não consegui ler os jogadores"]]);
    expect(await within(caixa()).findByText("Há um caso de smurf aberto, com 2 contas.")).toBeTruthy();
    expect(within(caixa()).getByRole("link", { name: "Ver o caso de smurf aberto" }).getAttribute("href")).toBe("#/smurf/comparar");
    expect(document.body.textContent).not.toMatch(/NickInventado|7656119/);
    expect([...f.rotas()].sort()).toEqual(["smurf/par_estado", "toxicidade_dia/fila"]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("Resolver abre o caso ali mesmo, um de cada vez", async () => {
    const f = abrir("#/punir/fila");
    fireEvent.click(await screen.findByRole("button", { name: "Resolver o caso 9100001" }));
    expect(await within(toxi()).findByRole("radiogroup", { name: "Decisão" })).toBeTruthy();
    expect(f.chamadas[f.chamadas.length - 1]).toEqual(["caso_aberto/caso", { caso: C1 }]);
    expect(window.location.hash).toBe("#/punir/fila");
    fireEvent.click(botao("Resolver o caso 9000008"));                          // não está na lista do caso aberto
    expect((await within(toxi()).findByRole("alert")).textContent).toContain("Não achei o report 9000008");
    expect(screen.getAllByRole("article", { name: "Caso aberto" })).toHaveLength(1);
    expect(screen.queryByRole("radiogroup", { name: "Decisão" })).toBeNull();
    fireEvent.click(botao("Atualizar"));
    await waitFor(() => expect(screen.queryByRole("article", { name: "Caso aberto" })).toBeNull());
  });

  it.each<[string, unknown]>([
    ["503", null], ["sem a lista", {}], ["nick no caso", { casos: [naFila(C1, "9100001", { nick: "NickInventado" })] }],
    ["id estranho", { casos: [naFila("9100001")] }], ["letras trocadas", { casos: [naFila(C1, "9100001", { letras: ["NickInventado"] })] }],
    ["texto na data", { casos: [naFila(C1, "9100001", { data: "NickInventado" })] }],
    ["caso repetido", { casos: [naFila(), naFila(C1, "9000007")] }], ["número repetido", { casos: [naFila(), naFila(C2)] }],
  ])("toxicidade com %s: erro, nunca 'nenhum caso'", async (_n, resposta) => {
    abrir("#/punir/fila", { "toxicidade_dia/fila": resposta === null ? erro(503, "nao_consegui_ler") : () => resposta });
    expect((await within(toxi()).findByRole("alert")).textContent).toMatch(/Não consegui ler|Erro de leitura/);
    expect(toxi().textContent).not.toMatch(/Nenhum caso|NickInventado/);
    expect(await within(caixa()).findByText(/Há um caso de smurf aberto/)).toBeTruthy();       // uma falha não derruba a outra
  });

  it.each<[string, unknown, string]>([
    ["parado", { estado: "parado", contas: {} }, "Nenhum caso de smurf aberto."],
    ["uma conta só", { estado: "pronto", steams: ["76561190000000001", ""] }, "Nenhum caso de smurf aberto."],
    ["buscando", { estado: "buscando" }, "As contas do caso ainda estão sendo lidas."],
  ])("smurf %s", async (_n, foto, texto) => {
    abrir("#/punir/fila", { "smurf/par_estado": () => foto });
    expect(await within(caixa()).findByText(texto)).toBeTruthy();
  });

  it.each<[string, unknown]>([["erro", { estado: "erro" }], ["estranho", {}], ["pronto sem contas", { estado: "pronto" }], ["falha", null]])(
    "smurf com estado %s: não consegui ler, nunca 'nenhum'", async (_n, foto) => {
      abrir("#/punir/fila", { "smurf/par_estado": foto === null ? erro(503, "x") : () => foto });
      expect((await within(caixa()).findByRole("alert")).textContent).toContain("Não consegui ler");
      expect(caixa().textContent).not.toContain("Nenhum caso de smurf");
    });

  it("trocar de caso na Fila não leva a decisão de um para o outro", async () => {
    const segundo = { caso: C2, numero: "9000008", estado: "ok", letras: ["A", "B"] };
    abrir("#/punir/fila", {
      "toxicidade_dia/fila": () => ({ casos: [naFila(), naFila(C2, "9000008")] }),
      "caso_aberto/casos": () => ({ casos: [doCaso, segundo] }),
      "caso_aberto/caso": (p) => ({ ...(p.caso === C1 ? doCaso : segundo), decisoes: DECISOES.map(([valor, texto]) => ({ valor, texto })), quem_decide: "Quem decide é o staff." }),
    });
    fireEvent.click(await screen.findByRole("button", { name: "Resolver o caso 9100001" }));
    const decisao = async () => within(await screen.findByRole("radiogroup", { name: "Decisão" })).getAllByRole("radio") as HTMLInputElement[];
    fireEvent.click((await decisao())[0]);
    fireEvent.click(screen.getByRole("checkbox", { name: "Jogador A" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Staff" }), { target: { value: "Staff Falso" } });
    fireEvent.click(botao("Resolver o caso 9000008"));
    await screen.findByRole("heading", { level: 3, name: "Caso 9000008" });
    expect((await decisao()).some((r) => r.checked)).toBe(false);
    expect((screen.getByRole("checkbox", { name: "Jogador A" }) as HTMLInputElement).checked).toBe(false);
    expect((screen.getByRole("textbox", { name: "Staff" }) as HTMLInputElement).value).toBe("");
  });

  it("o código das telas novas não age, não grava e não sai do app", () => {
    const fontes = import.meta.glob(["../toxi/*.{ts,tsx}", "../punir/TelaFila.tsx", "../reports/Resolver.tsx"],
      { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    expect(Object.keys(fontes)).toHaveLength(6);
    for (const t of Object.values(fontes)) {
      expect(t).not.toMatch(/\.agir\b|\/api\/acao|innerHTML|dangerouslySetInnerHTML|\beval\(|localStorage|sessionStorage|indexedDB|\bfetch\(/);
    }
  });
});

describe("Linha sem número legível sai sozinha", () => {
  const ruins = ["NickInventado", "", "9100001 ", "1234567890123"];
  const aviso = async (frase: RegExp) => expect((await screen.findByRole("alert")).textContent).toMatch(frase);

  it.each(ruins)("Limpar Toxi, número %j: o resto aparece, sem atalho para a linha ruim", async (numero) => {
    const reports = REPORTS.map((r, n) => (n === 0 ? { ...r, numero } : r));
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dia": () => doDia("21/11/2026", reports) });
    await aviso(/^1 report ficou fora da lista/);
    expect(cards().map((c) => c.querySelector("b")!.textContent)).toEqual(["#9100002", "#9100003", "#9100004"]);
    expect(screen.queryByRole("button", { name: /^Resolver o report/ })).toBeNull();
    expect(screen.getByRole("tab", { name: "Todos 4" })).toBeTruthy();
    expect(document.body.textContent).not.toContain("NickInventado");
    fireEvent.click(screen.getByRole("tab", { name: "Revisão 1" }));
    expect(cards()).toHaveLength(0);
    expect(principal().textContent).not.toContain("Nenhum report");
  });

  it("Limpar Toxi com duas linhas ruins de mesmo texto: as duas saem", async () => {
    const reports = REPORTS.map((r, n) => (n < 2 ? { ...r, numero: "" } : r));
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dia": () => doDia("21/11/2026", reports) });
    await aviso(/^2 reports ficaram fora da lista/);
    expect(cards()).toHaveLength(2);
  });

  it.each(ruins)("Fila, número %j: o resto aparece, sem atalho para a linha ruim", async (numero) => {
    const f = abrir("#/punir/fila", { "toxicidade_dia/fila": () => ({ casos: [naFila(), naFila(C2, numero)] }) });
    await aviso(/^1 caso ficou fora da lista/);
    expect(screen.getAllByRole("button", { name: /^Resolver o caso/ }).map((b) => b.getAttribute("aria-label")))
      .toEqual(["Resolver o caso 9100001"]);
    expect(document.body.textContent).not.toContain("NickInventado");
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("Fila só com linhas ruins não vira 'Nenhum caso'", async () => {
    abrir("#/punir/fila", { "toxicidade_dia/fila": () => ({ casos: [naFila(C1, ""), naFila(C2, "")] }) });
    await aviso(/^2 casos ficaram fora da lista/);
    expect(principal().textContent).not.toContain("Nenhum caso em revisão");
    expect(screen.queryByRole("button", { name: /^Resolver o caso/ })).toBeNull();
  });

  it.each<[string, unknown]>([
    ["nick junto", naFila(C2, "x", { nick: "NickInventado" })],
    ["texto na data", naFila(C2, "x", { data: "NickInventado" })],
    ["id repetido", naFila(C1, "x")],
    ["número que não é texto", naFila(C2, "x", { numero: 1 })],
  ])("Fila: outro defeito (%s) continua recusando tudo", async (_n, linha) => {
    abrir("#/punir/fila", { "toxicidade_dia/fila": () => ({ casos: [naFila(), linha] }) });
    await naoLeu();
    expect(screen.queryByRole("button", { name: /^Resolver o caso/ })).toBeNull();
  });

  it("Início conta o caso sem número: ele continua em revisão", async () => {
    abrir("#/inicio", { "toxicidade_dia/fila": () => ({ casos: [naFila(), naFila(C2, "x")] }) });
    const cartao = await screen.findByRole("link", { name: "Reports em revisão manual" });
    expect(await within(cartao).findByText("2")).toBeTruthy();
  });
});
