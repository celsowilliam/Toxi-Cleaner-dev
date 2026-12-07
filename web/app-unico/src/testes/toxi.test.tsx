import { waitFor, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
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
const andamento = (estado: string, data: string | null, extra: P = {}) => ({ estado, data, feitos: 0, parou_em: null, motivo: null,
  ultimo_dia_gravado: null, ...extra });
const feita = (data: string) => andamento("terminou", data, { feitos: 4, ultimo_dia_gravado: true });
const normais: Rotas = {
  "toxicidade_dia/ultimo": () => ultimo,
  "limpar_toxi/estado": () => feita("21/11/2026"),
  "config_garga/ler": () => ({ invisivel: true, admin_id: "", planilha: "A", planilhas: ["A"], equipe: { conectada: true, gcid: "1", nome: "Pessoa Falsa" } }),
  "limpar_toxi/preparar": (p) => ({ token: "t-limpar", expira_em: 1, data: p.data, quantidade_maxima: p.quantidade_maxima,
    confirmacao_exigida: "Entendo que não pode ser desfeita" }),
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
  const agir = vi.fn(async (rota: string, p: P, t: string) => {
    const nome = rota.replace("/api/", "");
    if (!r[nome]) throw new ErroApi(404, "nao_encontrado");
    return r[nome]({ ...p, _token: t });
  });
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/", "");
      if (nome.startsWith("caso_aberto/presenca")) return { caso: params.caso, aviso: "" };
      if (nome === "toxicidade_dia/ultimo") return r[nome](params);      // lida à parte; tem os testes dela
      if (nome === "report_vivo/pendentes") return { data: params.data, reports: [] };   // idem: analisar.test.tsx
      if (nome === "limpar_toxi/estado") return r[nome](params);                         // o andamento tem os testes dele
      if (nome === "config_garga/ler") return r[nome](params);                           // o nome do staff vem daqui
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
  it("depois de limpar mostra o dia, com placar, filtros e um card por report", async () => {
    const f = abrir("#/toxi/toxicidade");
    const regiao = await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    expect(f.chamadas).toEqual([["toxicidade_dia/dia", { data: "21/11/2026" }]]);
    expect([...regiao.querySelectorAll(".placar b")].map((b) => b.textContent)).toEqual(["2", "2"]);   // revisão passa
    expect(within(regiao).getAllByRole("tab").map((t) => t.textContent))
      .toEqual(["Todos 4", "Válidos 1", "Hack 0", "Smurf 1", "Hack/Smurf 0", "Outros inválidos 1", "Revisão 1"]);
    expect(cards().map((c) => c.className)).toEqual(["card-report cat-revisao", "card-report cat-valido", "card-report cat-smurf", "card-report cat-invalido"]);
    expect(cards()[0].textContent).toBe("#9100001 Revisão Manual ⚠️precisa ouvir10:15Resolver");
    expect(principal().textContent).not.toContain("texto do resultado");
  });

  it("filtro mostra só a categoria", async () => {
    abrir("#/toxi/toxicidade");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    fireEvent.click(screen.getByRole("tab", { name: "Smurf 1" }));
    expect(cards().map((c) => c.querySelector("b")!.textContent)).toEqual(["#9100003"]);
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
    expect(f.chamadas.slice(1)).toEqual([["caso_aberto/casos", {}], ["caso_aberto/caso", { caso: C1 }]]);
    expect(localStorage.length).toBe(0);
    fireEvent.click(botao("Fechar"));
    expect(aberto()).toBeNull();
  });

  it.each<[string, () => void]>([
    ["trocar de filtro", () => fireEvent.click(screen.getByRole("tab", { name: "Revisão 1" }))],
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

  it("503 no dia: erro, sem placar e sem zero", async () => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/dia": erro(503, "nao_consegui_ler") });
    await naoLeu();
    expect(principal().querySelector(".placar")).toBeNull();
    expect(principal().textContent).not.toContain("Todos 0");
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

describe("Limpar Toxi: último dia limpo, data e Limpar", () => {
  const parada = { "limpar_toxi/estado": () => andamento("parado", null) };
  const limpar = () => botao("Limpar");
  const pronta = async () => { await waitFor(() => { escolherDia("2026-11-20"); expect(limpar().disabled).toBe(false); }); };
  const confirmarLimpeza = async () => { await pronta(); fireEvent.click(limpar()); };

  it("a tela tem só o último dia limpo, a data de hoje, Limpar e Analisar; sem data não limpa", async () => {
    const f = abrir("#/toxi/toxicidade", parada);
    const u = await screen.findByRole("status", { name: "Último dia limpo" });
    expect(u.textContent).toBe("Último dia limpo da equipe20/11/2026por Admin Inventado em 21/11/2026 09:30");
    expect(within(principal().querySelector(".tela-hist") as HTMLElement).getAllByRole("button").map((b) => b.textContent)).toEqual(["‹", "›", "Limpar", "Analisar"]);
    expect([...principal().querySelectorAll("input")].map((i) => i.type)).toEqual(["date"]);
    const campo = screen.getByLabelText("Dia") as HTMLInputElement;
    const hoje = new Date(), dois = (n: number) => String(n).padStart(2, "0");
    expect(campo.value).toBe(`${hoje.getFullYear()}-${dois(hoje.getMonth() + 1)}-${dois(hoje.getDate())}`);
    escolherDia("2026-03-01"); fireEvent.click(botao("Dia anterior"));
    expect(campo.value).toBe("2026-02-28");
    escolherDia("");
    await waitFor(() => expect(campo.value).toBe(""));
    expect(limpar().disabled).toBe(true);
    expect(principal().querySelector(".placar")).toBeNull();
    expect(f.chamadas).toEqual([]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("um clique em Limpar inicia, com a data, e os cards aparecem quando termina", async () => {
    let vez = 0;
    const f = abrir("#/toxi/toxicidade", {
      "limpar_toxi/estado": () => (vez === 0 ? andamento("parado", null) : vez++ === 1 ? andamento("rodando", "20/11/2026", { feitos: 1 }) : feita("20/11/2026")),
      "limpar_toxi/iniciar": () => { vez = 1; return { iniciado: true }; },
    });
    await pronta();
    expect(f.chamadas).toEqual([]);
    fireEvent.click(limpar());
    const a = await screen.findByRole("status", { name: "Limpeza em andamento" });
    expect(a.textContent).toContain("Limpando 20/11/2026: 1 report feito.");
    expect(limpar().disabled).toBe(true);
    expect(principal().querySelector(".placar")).toBeNull();                   // cards só no fim
    expect(await screen.findByRole("region", { name: "Reports de 20/11/2026" }, { timeout: 4000 })).toBeTruthy();
    expect(screen.getByText("Limpeza de 20/11/2026 concluída: 4 reports.")).toBeTruthy();
    // preparar (leitura) devolve o token; iniciar (ação) o usa, com a inicial do staff tirada do nome guardado
    expect(f.chamadas.filter(([n]) => n === "limpar_toxi/preparar")).toEqual([["limpar_toxi/preparar",
      { data: "20/11/2026", quantidade_maxima: null, staff: "PF" }]]);
    expect(f.agir.mock.calls).toEqual([["/api/limpar_toxi/iniciar",
      { data: "20/11/2026", quantidade_maxima: null, staff: "PF", confirmacao: "Entendo que não pode ser desfeita" }, "t-limpar"]]);
  }, 10000);

  it("Pausar pede a pausa; pausado oferece Retomar e Parar e não deixa começar outra", async () => {
    let estado = "rodando";
    const f = abrir("#/toxi/toxicidade", {
      "limpar_toxi/estado": () => andamento(estado, "20/11/2026", { feitos: 1 }),
      "limpar_toxi/pausar": () => { estado = "pausado"; return { pausado: true }; },
      "limpar_toxi/retomar": () => { estado = "rodando"; return { retomado: true }; },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Pausar" }));
    fireEvent.click(await screen.findByRole("button", { name: "Retomar" }));
    expect(await screen.findByRole("button", { name: "Pausar" })).toBeTruthy();
    expect(botao("Parar")).toBeTruthy();
    expect(limpar().disabled).toBe(true);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("Drive sem login: aviso curto com botão que abre a tela; sem aviso quando está tudo certo", async () => {
    const f = abrir("#/toxi/toxicidade", {
      "limpar_toxi/estado": () => andamento("terminou", "20/11/2026", { drive_sem_login: true }),
      "limpar_toxi/login_drive": () => ({ aberto: true }),
    });
    const a = await screen.findByRole("status", { name: "Login do Google Drive" });
    expect(a.textContent).toContain("vai para revisão manual");
    fireEvent.click(botao("Abrir login do Google"));
    await waitFor(() => expect(f.chamadas.some(([n]) => n === "limpar_toxi/login_drive")).toBe(true));
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("no fim, só os cards dos reports desta rodada", async () => {
    abrir("#/toxi/toxicidade", { "limpar_toxi/estado": () => andamento("terminou", "20/11/2026", { feitos: 0, reports: [] }) });
    await screen.findByText("Limpeza de 20/11/2026 concluída: 0 reports.");
    await waitFor(() => expect(screen.getByText(/Nenhum report salvo em 20\/11\/2026/)).toBeTruthy());
  });

  it("o último dia limpo é relido quando a limpeza termina", async () => {
    let fim = false, lidos = 0;
    abrir("#/toxi/toxicidade", {
      "toxicidade_dia/ultimo": () => { lidos += 1; return ultimo; },
      "limpar_toxi/estado": () => (fim ? feita("20/11/2026") : andamento("parado", null)),
      "limpar_toxi/iniciar": () => { fim = true; return { iniciado: true }; },
    });
    await confirmarLimpeza();
    await screen.findByRole("region", { name: "Reports de 20/11/2026" });
    await waitFor(() => expect(lidos).toBeGreaterThanOrEqual(2));
  });

  it("Parar pede a parada; parando não oferece de novo", async () => {
    let estado = "rodando";
    const f = abrir("#/toxi/toxicidade", {
      "limpar_toxi/estado": () => andamento(estado, "20/11/2026", { feitos: 2 }),
      "limpar_toxi/parar": () => { estado = "parando"; return { parando: true }; },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Parar" }));
    expect(await screen.findByText("Parando ao fim do report atual.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Parar" })).toBeNull();
    expect(limpar().disabled).toBe(true);
    expect(f.chamadas).toEqual([["limpar_toxi/parar", {}]]);
  });

  it.each<[string, P, RegExp, boolean]>([
    ["parou", { motivo: "Dúvida no report." }, /parou depois de 2 reports\. Os seguintes não rodaram\. Dúvida no report\./, true],
    ["incerta", {}, /confira no site, não repita/, false],
    ["erro", { motivo: "Login não feito." }, /não começou\. Login não feito\./, false],
    ["erro", { motivo: "leitura_falhou" }, /não começou\. Não consegui ler os reports do dia\./, false],
    ["terminou", { ultimo_dia_gravado: false }, /último dia limpo não foi gravado/, true],
  ])("fim %s: avisa e mostra os cards só quando é o caso", async (estado, extra, frase, comCards) => {
    abrir("#/toxi/toxicidade", { "limpar_toxi/estado": () => andamento(estado, "21/11/2026", { feitos: 2, ...extra }) });
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    if (comCards) expect(await screen.findByRole("region", { name: "Reports de 21/11/2026" })).toBeTruthy();
    else expect(principal().querySelector(".placar")).toBeNull();
  });

  it.each<[string, () => unknown, RegExp]>([
    ["501", () => { throw new AcaoIndisponivel(); }, /indisponível neste PC: nada foi feito/],
    ["já rodando", erro(409, "ja_rodando"), /Já há uma limpeza rodando/],
    ["motor", erro(503, "motor_indisponivel"), /motor de limpeza não está disponível: nada foi feito/],
    ["falha sem resposta", () => { throw new Error("rede"); }, /Veja o andamento antes de pedir de novo/],
    ["resposta estranha", () => ({}), /Não sei se a limpeza começou/],
  ])("iniciar com %s", async (_n, resposta, frase) => {
    const f = abrir("#/toxi/toxicidade", { ...parada, "limpar_toxi/iniciar": resposta });
    await confirmarLimpeza();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(f.agir).toHaveBeenCalledTimes(1);                                               // nunca repete sozinha
  });

  const pedidos = (f: ReturnType<typeof abrir>) => f.chamadas.filter(([n]) => n === "limpar_toxi/preparar").length;

  it.each<[string, () => unknown, RegExp]>([
    ["501 no preparar (o Clássico ainda é o dono)", () => { throw new AcaoIndisponivel(); }, /indisponível neste PC: nada foi feito/],
    ["resposta estranha", () => ({ token: "t" }), /Não sei se a limpeza começou/],
    ["data trocada", () => ({ token: "t", expira_em: 1, data: "01/01/2026", quantidade_maxima: null, confirmacao_exigida: "Entendo que não pode ser desfeita" }), /Não sei se a limpeza começou/],
    ["confirmação outra", () => ({ token: "t", expira_em: 1, data: "20/11/2026", quantidade_maxima: null, confirmacao_exigida: "ok" }), /Não sei se a limpeza começou/],
  ])("preparar com %s: não inicia", async (_n, resposta, frase) => {
    const f = abrir("#/toxi/toxicidade", { ...parada, "limpar_toxi/preparar": resposta });
    await confirmarLimpeza();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(pedidos(f)).toBe(1);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each<[string, number, string, RegExp]>([["pedido vencido", 401, "pedido_vencido", /venceu: nada foi feito/],
    ["pedido diferente", 403, "pedido_diferente", /mudou: nada foi feito/], ["token usado", 403, "token_ja_usado", /já foi usado/]])(
    "iniciar recusado (%s) avisa e não repete", async (_n, status, codigo, frase) => {
      const f = abrir("#/toxi/toxicidade", { ...parada, "limpar_toxi/iniciar": erro(status, codigo) });
      await confirmarLimpeza();
      expect((await screen.findByRole("alert")).textContent).toMatch(frase);
      expect(f.agir).toHaveBeenCalledTimes(1);
    });

  it.each<[string, P, string]>([["nome composto", { nome: "Celso William" }, "CW"], ["nome só", { nome: "Celso" }, "CE"],
    ["acentos", { nome: "Ana Lúcia Souza" }, "ALS"]])("o staff vem do nome guardado: %s", async (_n, equipe, staff) => {
    const f = abrir("#/toxi/toxicidade", { ...parada, "config_garga/ler": () => ({ invisivel: true, admin_id: "", planilha: "A", planilhas: ["A"],
      equipe: { conectada: true, gcid: "1", ...equipe } }) });
    await confirmarLimpeza();
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
    expect(f.chamadas.find(([n]) => n === "limpar_toxi/preparar")![1].staff).toBe(staff);
  });

  it("sem equipe conectada usa o nome do quadro; sem nome nenhum, não pede nada e não pergunta", async () => {
    const semEquipe = () => ({ invisivel: true, admin_id: "", planilha: "A", planilhas: ["A"], equipe: { conectada: false, gcid: "", nome: "" } });
    const f = abrir("#/toxi/toxicidade", { ...parada, "config_garga/ler": semEquipe, "replay/quadro": () => ({ ok: true, nome: "Fulano Tal", nick: "x", conectado: true }) });
    await confirmarLimpeza();
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(1));
    expect(f.chamadas.find(([n]) => n === "limpar_toxi/preparar")![1].staff).toBe("FT");
    cleanup();
    const g = abrir("#/toxi/toxicidade", { ...parada, "config_garga/ler": semEquipe });
    await confirmarLimpeza();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Seu nome não está guardado/);
    expect(pedidos(g)).toBe(0);
    expect(g.agir).not.toHaveBeenCalled();
  });

  it.each<[string, () => unknown]>([["erro", erro(503, "x")], ["estado novo", () => andamento("talvez", null)],
    ["sem data rodando", () => andamento("rodando", null)], ["campo estranho", () => andamento("parado", null, { feitos: -1 })]])(
    "andamento com %s: avisa e não deixa limpar", async (_n, estado) => {
      abrir("#/toxi/toxicidade", { "limpar_toxi/estado": estado });
      expect((await screen.findByRole("alert")).textContent).toBe("Não consegui ler o andamento da limpeza.");
      escolherDia("2026-11-20");
      expect(limpar().disabled).toBe(true);
      expect(principal().querySelector(".placar")).toBeNull();
    });

  it.each<[string, () => unknown, RegExp]>([
    ["sem equipe", erro(409, "equipe_nao_conectada"), /não está conectado à equipe/],
    ["limite", erro(503, "limite_de_leituras"), /limite de leituras/],
    ["falha", erro(503, "nao_consegui_ler"), /Não consegui ler o último dia limpo/],
    ["campo a mais", () => ({ ...ultimo, ip: "x" }), /Erro de leitura/],
    ["limpo sem dia", () => ({ ...ultimo, dia: null }), /Erro de leitura/],
    ["texto no dia", () => ({ ...ultimo, dia: "ontem" }), /Erro de leitura/],
    ["link no nome", () => ({ ...ultimo, por: "https://exemplo.invalid" }), /Erro de leitura/],
  ])("último dia, %s: mostra o erro, nunca 'não limpo'", async (_n, resposta, frase) => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/ultimo": resposta });
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(principal().textContent).not.toMatch(/ainda não registrou|exemplo\.invalid/);
  });

  it("a nuvem respondeu que não há nenhum: diz isso", async () => {
    abrir("#/toxi/toxicidade", { "toxicidade_dia/ultimo": () => ({ limpo: false, dia: null, por: "", quando: null }) });
    expect(await screen.findByText("A equipe ainda não registrou nenhum dia limpo.")).toBeTruthy();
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
  it("o endereço antigo cai no Limpar Toxi", async () => {
    abrir("#/toxi/limpeza");
    await screen.findByRole("region", { name: "Reports de 21/11/2026" });
    expect(window.location.hash).toBe("#/toxi/toxicidade");
  });
});

describe("Devolver RP", () => {
  const estado = (extra = {}) => ({ fase: "pronta", partida: 555, progresso: "", erro: null, limite: 100, resultados: [], resumo: null,
    motivos: [{ valor: "", rotulo: "Não definido (sem notificação)" }],
    jogadores: [{ id: 11, time: "A", pontos: -20, sugestao: 20 }, { id: 22, time: "B", pontos: 15, sugestao: null }], ...extra });

  const rp = () => within(principal().querySelector(".tela-hist") as HTMLElement).getByRole("button", { name: "Devolver RP" }) as HTMLButtonElement;

  it("por jogador: só envia depois de Confirmar", async () => {
    const f = abrir("#/toxi/rp/jogador", {
      "devolver_rp/estado": () => estado({ partida: null, jogador: 77, ficha: { id: 77, rating: 1000, desafio: 1, freeze: 0 }, jogadores: [], motivos_jogador: [{ valor: "", rotulo: "Não definido" }] }),
      "devolver_rp/preparar_jogador": () => ({ token: "t-j", expira_em: 1 }),
      "devolver_rp/enviar_jogador": () => ({ iniciado: true }),
    });
    fireEvent.change(await screen.findByLabelText("RP a adicionar (negativo retira)"), { target: { value: "-5" } });
    fireEvent.click(botao("Enviar"));
    expect(f.agir).not.toHaveBeenCalled();
    fireEvent.click(botao("Confirmar"));
    await waitFor(() => expect(f.agir.mock.calls[0][1]).toMatchObject({ jogador: "77", operacao: "rp", valor: -5 }));
  });

  it("só envia depois de Confirmar, com os valores preenchidos", async () => {
    const f = abrir("#/toxi/rp/partida", {
      "devolver_rp/estado": () => estado(),
      "devolver_rp/preparar": () => ({ token: "t-rp", expira_em: 1 }),
      "devolver_rp/enviar": () => ({ iniciado: true }),
    });
    fireEvent.click(await screen.findByRole("button", { name: "Preencher quem perdeu" }));
    fireEvent.click(rp());
    expect(f.agir).not.toHaveBeenCalled();
    fireEvent.click(botao("Confirmar"));
    await waitFor(() => expect(f.agir.mock.calls).toEqual([["/api/devolver_rp/enviar",
      { partida: "555", quantidades: { "11": 20 }, motivo: "", confirmacao: "Entendo que não pode ser desfeita" }, "t-rp"]]));
  });

  it("valor acima do limite não deixa enviar", async () => {
    abrir("#/toxi/rp/partida", { "devolver_rp/estado": () => estado() });
    fireEvent.change(await screen.findByLabelText("RP de 11"), { target: { value: "101" } });
    expect(rp().disabled).toBe(true);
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
    expect(Object.keys(fontes)).toHaveLength(8);
    for (const [caminho, t] of Object.entries(fontes)) {
      // só limpeza.ts age (iniciar, com o token do preparar); as outras telas não
      const comum = /\/api\/acao|innerHTML|dangerouslySetInnerHTML|\beval\(|localStorage|sessionStorage|indexedDB|\bfetch\(/;
      expect(t).not.toMatch(comum);
      if (!caminho.endsWith("/limpeza.ts") && !caminho.endsWith("/rp.ts")) expect(t).not.toMatch(/\.agir\b/);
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
