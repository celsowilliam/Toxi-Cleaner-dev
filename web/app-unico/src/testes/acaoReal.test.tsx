/// <reference types="vite/client" />
import { ARMAR } from "../punir/ConfirmarPunir";
import { trocar } from "./trocar";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { AcaoIndisponivel, ErroApi, SemSessao, criarCliente, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { ALERTAS, MOTIVOS, montarCorpo, type Corpo } from "../reports/acaoReal";
import { DECISOES, type Caso } from "../reports/casoAberto";
import Bancada from "./bancada";

// Servidor falso no formato de app_unico/CONTRATO_8C.md. Só dados inventados.
type P = Record<string, unknown>;
const ID1 = "c_" + "a".repeat(22);
const BANS = ["Comportamento Tóxico", "Entrar em contato com a administração"];
const catalogoBan = { modalidades: [], niveis: [], motivos: [], alertas: [], nivel_ban: "ban", nivel_padrao: "2", admin_id: "", max_contas: 12,
  motivos_ban: BANS.map((v) => ({ valor: v, rotulo: v })), motivo_ban_padrao: { toxicidade: BANS[0] } };
const ID2 = "c_" + "b".repeat(22);
const casos = [
  { caso: ID1, numero: "9100001", estado: "ok", letras: ["A", "B"] },
  { caso: ID2, numero: "9100002", estado: "ok", letras: ["A"] },
];
const quem = "Quem decide é o staff.";
const contas: Record<string, { id: string; nick: string }> = {
  A: { id: "7000001", nick: "Falso Alfa" }, B: { id: "7000002", nick: "Falso Beta" },
};
const linha = (letra: string, extra: P = {}) => ({ letra, salvo: contas[letra], pagina: { ...contas[letra] }, bate: true, ...extra });
const resumo = (p: Corpo, extra: P = {}) => {
  const numero = casos.find((c) => c.caso === p.caso)!.numero;
  return { numero, numero_na_pagina: numero, letras: p.letras.map((l) => linha(l)), dados: { ...p.dados }, ...extra };
};
const preparado = (p: Corpo, extra: P = {}) => ({ token: "t-acao", expira_em: 1234567890, resumo: resumo(p), ...extra });
const feito = { executada: true, estado: "feito" };

type Opcoes = { preparar?: (p: Corpo) => unknown; confirmar?: () => unknown; catalogo?: () => unknown };

function falso(o: Opcoes = {}) {
  const chamadas: [string, P][] = [];
  const agir = vi.fn(async (_rota: string, _p: P, _t: string) => (o.confirmar ?? (() => feito))());
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, p: P = {}) => {
      if (rota.includes("/presenca")) return { caso: p.caso, aviso: "" };
      if (rota === "/api/punir/catalogo") return (o.catalogo ?? (() => catalogoBan))();
      if (rota === "/api/toxicidade_dia/fila") return { casos: casos.map((c) => ({ ...c, data: "20/11/2026", etiqueta: "x" })) };
      if (rota === "/api/limpar_toxi/estado") return { estado: "terminou", data: "20/11/2026", feitos: 1, parou_em: null, motivo: null, ultimo_dia_gravado: true };
      if (rota === "/api/toxicidade_dia/dia") return { data: "20/11/2026", contagens: { total: 1, revisao: 1, por_categoria: { revisao: 1 } },
        reports: [{ numero: "9100001", resultado: "x", grupo: "revisao", categoria: "revisao", situacao: "Revisão Manual ⚠️", motivo: "", hora: "", em_revisao: true, caso: casos[0].caso }] };
      chamadas.push([rota, p]);
      if (rota === "/api/caso_aberto/casos") return { casos };
      if (rota === "/api/caso_aberto/caso") {
        return { ...casos.find((c) => c.caso === p.caso)!, decisoes: DECISOES.map(([valor, texto]) => ({ valor, texto })), quem_decide: quem };
      }
      if (rota === "/api/acao/preparar") return (o.preparar ?? preparado)(p as unknown as Corpo);
      throw new ErroApi(404, "nao_encontrado");
    }) as ClienteApi["ler"],
    agir: agir as unknown as ClienteApi["agir"],
  };
  return { cliente, chamadas, agir, preparos: () => chamadas.filter(([r]) => r === "/api/acao/preparar") };
}

const abrir = (c: ClienteApi) => render(<ClienteContexto.Provider value={c}><Bancada casos={casos} /></ClienteContexto.Provider>);
const escolher = async (numero = "9100001") => {
  fireEvent.click(await screen.findByRole("option", { name: new RegExp(numero) }));
  await screen.findByRole("region", { name: "Ação real" });
};
const secao = () => screen.getByRole("region", { name: "Ação real" });
const lista = (nome: string) => within(secao()).getByRole("combobox", { name: new RegExp(`^${nome}`) }) as HTMLSelectElement;
// ação por letra: botões (radios); "" = Fora
const grupo = (l: string) => within(secao()).queryByRole("radiogroup", { name: `Ação do jogador ${l}` });
const marcado = (l: string) => (within(grupo(l)!).getAllByRole("radio") as HTMLInputElement[]).find((r) => r.checked)!.value;
const acao = (l: string, v: string) => fireEvent.click((within(grupo(l)!).getAllByRole("radio") as HTMLInputElement[]).find((r) => r.value === v)!);
const texto = (nome: string) => within(secao()).getByRole("textbox", { name: nome }) as HTMLInputElement;
const mudar = (el: Element, value: string) => trocar(el, value);
const botao = (nome: string | RegExp) => screen.queryByRole("button", { name: nome }) as HTMLButtonElement | null;
const conferencia = () => screen.queryByRole("region", { name: "Conferência" });

function preencher(acoes: Record<string, string> = { A: "2" }) {
  Object.entries(acoes).forEach(([l, v]) => acao(l, v));
  if (!Object.values(acoes).every((v) => v === "ban")) mudar(lista("Motivo"), "5");
  mudar(texto("Prova"), "https://exemplo.invalid/prova");
  mudar(texto("Staff"), "Staff Falso");
}
// o Ban só prepara depois de a lista de motivos chegar
const temMotivoDoBan = () => screen.findByRole("combobox", { name: "Motivo do banimento" });
async function atePreparar(f: ReturnType<typeof falso>, acoes?: Record<string, string>) {
  abrir(f.cliente);
  await escolher();
  preencher(acoes);
  if (Object.values(acoes ?? {}).includes("ban")) await temMotivoDoBan();
  fireEvent.click(botao("Preparar")!);
}
async function ateConfirmar(f: ReturnType<typeof falso>) {
  await atePreparar(f);
  await screen.findByRole("region", { name: "Conferência" });
  fireEvent.click(botao(/^Gravar /)!);
}
const pausa = () => new Promise((r) => setTimeout(r, 20));
const corpoEsperado = {
  tipo: "toxi.punir", caso: ID1, decisao: { A: "2", B: "ban" }, letras: ["A", "B"],
  dados: { motivo_id: "5", prova: "https://exemplo.invalid/prova", descricao: "", staff: "Staff Falso", alerta: "", avisar_denunciante: "",
    motivo_ban: BANS[0] },
};

beforeEach(() => { ARMAR.ms = 0; });
beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Ação real: passo 1, preparar", () => {
  it("abrir e preencher não pede nada à ação", async () => {
    const f = falso();
    abrir(f.cliente);
    await escolher();
    preencher();
    expect(f.preparos()).toHaveLength(0);
    expect(f.agir).not.toHaveBeenCalled();
    expect(botao(/^Gravar /)).toBeNull();
    expect(secao().textContent).not.toMatch(/Falso Alfa|7000001/);
  });

  it("manda só o contrato: letras, decisão por letra e os 7 campos", async () => {
    const f = falso();
    await atePreparar(f, { B: "ban", A: "2" });
    await screen.findByRole("region", { name: "Conferência" });
    expect(f.preparos()).toEqual([["/api/acao/preparar", corpoEsperado]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each(["invalido", "insuficiente"])("%s manda a decisão do report, com todas as letras", async (valor) => {
    const f = falso();
    abrir(f.cliente);
    await escolher();
    mudar(lista("Tipo de alerta"), "padrao");
    mudar(texto("Staff"), "Staff Falso");
    mudar(lista("Report"), valor);
    expect(grupo("A")).toBeNull();
    fireEvent.click(botao("Preparar")!);
    await screen.findByRole("region", { name: "Conferência" });
    expect(f.preparos()[0][1]).toMatchObject({ decisao: valor, letras: ["A", "B"], dados: { alerta: "" } });
  });

  it("o tipo de alerta só vai quando há letra em alerta", async () => {
    const f = falso();
    abrir(f.cliente);
    await escolher();
    preencher({ A: "2" });
    mudar(lista("Tipo de alerta"), "padrao");
    fireEvent.click(botao("Preparar")!);
    acao("A", "alerta");
    fireEvent.click(botao("Preparar")!);
    expect(f.preparos().map(([, p]) => (p.dados as P).alerta)).toEqual(["", "padrao"]);
  });

  it("Preparar só liga com letra, staff, prova em link e motivo", async () => {
    const f = falso();
    abrir(f.cliente);
    await escolher();
    const ligado = () => !botao("Preparar")!.disabled;
    expect(ligado()).toBe(false);
    preencher();
    expect(ligado()).toBe(true);
    for (const [campo, ruim] of [[texto("Staff"), "  "], [texto("Prova"), ""], [texto("Prova"), "https://exemplo.invalid/a solto"],
                                 [lista("Motivo"), ""]] as const) {
      const antes = campo.value;
      mudar(campo, ruim);
      expect(ligado()).toBe(false);
      mudar(campo, antes);
      expect(ligado()).toBe(true);
    }
    acao("A", "");                 // todos "Fora": não há o que preparar
    expect(ligado()).toBe(false);
    acao("A", "ban");              // o ban não usa o motivo da punição, só o do banimento
    await temMotivoDoBan();
    expect(within(secao()).queryByRole("combobox", { name: "Motivo" })).toBeNull();   // só ban: sem motivo de cartão
    expect(ligado()).toBe(true);
  });

  it("desligado, o Preparar diz o que falta e vai tirando da lista", async () => {
    abrir(falso().cliente);
    await escolher();
    const dito = () => {
      const id = botao("Preparar")!.getAttribute("aria-describedby");
      return id ? document.getElementById(id)!.textContent : "";
    };
    expect(dito()).toBe("Falta: a ação de pelo menos um jogador, a prova (link), o staff.");
    acao("A", "2");
    expect(dito()).toBe("Falta: o motivo, a prova (link), o staff.");
    mudar(texto("Prova"), "solto");
    expect(dito()).toBe("Falta: o motivo, a prova só com links http:// ou https://, o staff.");
    acao("A", "ban");              // o ban não pede o motivo da punição
    await temMotivoDoBan();
    mudar(texto("Prova"), "https://exemplo.invalid/prova");
    expect(dito()).toBe("Falta: o staff.");
    mudar(texto("Staff"), "Staff Falso");
    expect(dito()).toBe("");
    expect(secao().textContent).not.toContain("Falta:");
    mudar(lista("Report"), "invalido");
    mudar(texto("Staff"), "");
    mudar(texto("Prova"), "");
    expect(dito()).toBe("Falta: o staff.");     // sem punição: só o staff
  });

  it("a ação de cada letra é um grupo próprio de botões, começando em Fora", async () => {
    abrir(falso().cliente);
    await escolher();
    const radios = (l: string) => within(grupo(l)!).getAllByRole("radio") as HTMLInputElement[];
    for (const l of ["A", "B"]) {
      expect(radios(l).map((r) => r.value)).toEqual(["", "alerta", "1", "2", "3", "4", "5", "ban"]);
      expect(radios(l).map((r) => r.closest("label")!.textContent)).toEqual(["Fora", "Alerta", "C1", "C2", "C3", "C4", "C5", "Ban"]);
      expect(marcado(l)).toBe("");
    }
    acao("A", "ban");
    expect([marcado("A"), marcado("B")]).toEqual(["ban", ""]);       // marcar uma letra não mexe na outra
    expect(radios("A")[0].name).not.toBe(radios("B")[0].name);
  });

  it.each(["alerta", "1", "2", "3", "4", "5", "ban"])("o botão %s manda esse mesmo valor ao preparar", async (valor) => {
    const f = falso({ preparar: () => new Promise(() => {}) });
    await atePreparar(f, { B: valor });
    expect(f.preparos()[0][1]).toMatchObject({ decisao: { B: valor }, letras: ["B"] });
  });

  it("dois cliques em Preparar pedem uma vez", async () => {
    const f = falso({ preparar: () => new Promise(() => {}) });
    await atePreparar(f);
    fireEvent.click(botao("Preparar")!);
    expect(f.preparos()).toHaveLength(1);
  });

  it("mostra por letra o salvo e a página ao vivo lado a lado", async () => {
    const f = falso();
    await atePreparar(f, { A: "2", B: "ban" });
    const c = await screen.findByRole("region", { name: "Conferência" });
    const linhas = within(c).getAllByRole("row").slice(1).map((l) => [...l.querySelectorAll("td")].map((x) => x.textContent));
    expect(linhas).toEqual([
      ["A", "C2", "Falso Alfa ID 7000001", "Falso Alfa ID 7000001", "Sim"],
      ["B", "Ban", "Falso Beta ID 7000002", "Falso Beta ID 7000002", "Sim"],
    ]);
    expect(c.textContent).toContain("Report salvo 9100001 · página ao vivo 9100001");
    expect(c.textContent).toContain("Staff: Staff Falso");
  });

  it.each([
    ["conta diferente", { letras: [linha("A", { pagina: { id: "7999999", nick: "Outro Falso" }, bate: false })] }],
    ["letra que a página não mostrou", { letras: [linha("A", { pagina: { id: "", nick: "" }, bate: false })] }],
    ["número diferente", { numero_na_pagina: "9199999" }],
    ["página sem número", { numero_na_pagina: "" }],
  ])("bloqueado mostra a diferença e não tem o que confirmar: %s", async (_n, extra) => {
    const f = falso({ preparar: (p) => ({ bloqueado: true, resumo: resumo(p, extra) }) });
    await atePreparar(f);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Bloqueado/);
    expect(conferencia()).toBeTruthy();
    expect(botao(/^Gravar /)).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Entendo que não pode ser desfeita" })).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("a linha diferente mostra o que a página mostrou e é marcada", async () => {
    const pagina = { id: "7999999", nick: "Outro Falso" };
    await atePreparar(falso({ preparar: (p) => ({ bloqueado: true, resumo: resumo(p, { letras: [linha("A", { pagina, bate: false })] }) }) }));
    const c = await screen.findByRole("region", { name: "Conferência" });
    expect([...within(c).getAllByRole("row")[1].querySelectorAll("td")].map((x) => x.textContent))
      .toEqual(["A", "C2", "Falso Alfa ID 7000001", "Outro Falso ID 7999999", "Diferente"]);
  });

  const com = (extraLinha: P) => (p: Corpo) => preparado(p, { resumo: resumo(p, { letras: [linha("A", extraLinha)] }) });
  const noResumo = (extra: P) => (p: Corpo) => preparado(p, { resumo: resumo(p, extra) });
  it.each<[string, (p: Corpo) => unknown]>([
    ["vazio", () => ({})],
    ["sem token", (p) => ({ resumo: resumo(p) })],
    ["token vazio", (p) => preparado(p, { token: "" })],
    ["campo a mais", (p) => preparado(p, { extra: 1 })],
    ["sem validade", (p) => preparado(p, { expira_em: "já" })],
    ["bloqueado com token", (p) => preparado(p, { bloqueado: true })],
    ["bloqueado sem diferença", (p) => ({ bloqueado: true, resumo: resumo(p) })],
    ["bloqueado com campo a mais", (p) => ({ bloqueado: true, resumo: resumo(p, { numero_na_pagina: "" }), extra: 1 })],
    ["número da página que não é número", (p) => ({ bloqueado: true, resumo: resumo(p, { numero_na_pagina: "Falso Alfa" }) })],
    ["bloqueado falso", (p) => ({ bloqueado: false, resumo: resumo(p, { numero_na_pagina: "" }) })],
    ["campo a mais no resumo", noResumo({ steam: "x" })],
    ["outro report", noResumo({ numero: "9199999", numero_na_pagina: "9199999" })],
    ["token com outro número na página", noResumo({ numero_na_pagina: "9199999" })],
    ["campo trocado nos dados", (p) => preparado(p, { resumo: resumo(p, { dados: { ...p.dados, staff: "Outro" } }) })],
    ["campo a mais nos dados", (p) => preparado(p, { resumo: resumo(p, { dados: { ...p.dados, extra: "" } }) })],
    ["letra a mais", noResumo({ letras: [linha("A"), linha("B")] })],
    ["sem letras", noResumo({ letras: [] })],
    ["outra letra", noResumo({ letras: [linha("B")] })],
    ["campo a mais na linha", com({ steam: "x" })],
    ["campo a mais na conta", com({ pagina: { ...contas.A, steam: "x" } })],
    ["ID que não é número", com({ salvo: { id: "abc", nick: "Falso Alfa" }, pagina: { id: "abc", nick: "Falso Alfa" } })],
    ["token com bate falso", com({ bate: false })],
    ["token com bate que não é booleano", com({ bate: "sim" })],
    ["token com ID diferente", com({ pagina: { id: "7999999", nick: "Falso Alfa" } })],
    ["token com nick diferente", com({ pagina: { id: "7000001", nick: "Outro Falso" } })],
    ["token sem ID", com({ salvo: { id: "", nick: "Falso Alfa" }, pagina: { id: "", nick: "Falso Alfa" } })],
  ])("resposta estranha é erro, sem confirmar: %s", async (_n, responder) => {
    const f = falso({ preparar: responder });
    await atePreparar(f);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(conferencia()).toBeNull();
    expect(botao(/^Gravar /)).toBeNull();
    expect(secao().textContent).not.toMatch(/Falso Alfa|7000001/);
  });

  it("nick que difere só em maiúscula e espaço confere, como no servidor", async () => {
    const f = falso({ preparar: com({ pagina: { id: "7000001", nick: "  falso   ALFA " } }) });
    await atePreparar(f);
    expect(await screen.findByRole("button", { name: /^Gravar / })).toBeTruthy();
  });

  it("501 diz só que não está ligado: sem campos, sem botão, sem conferência", async () => {
    const f = falso({ preparar: () => { throw new AcaoIndisponivel(); } });
    await atePreparar(f);
    await screen.findByText("Esta ação está indisponível neste PC: nada foi feito.");
    expect(secao().textContent).toBe("Ação realEsta ação está indisponível neste PC: nada foi feito.");
    expect(secao().querySelector("button, input, select")).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each([
    [new ErroApi(503, "leitura_indisponivel"), /Não consegui ler a página/],
    [new ErroApi(409, "conta_ja_punida_neste_report"), /já foi punida neste report/],
    [new ErroApi(500, "erro_interno"), /Não consegui preparar/],
    [new SemSessao(), /A sessão terminou/],
    [new TypeError("rede"), /Não consegui falar com o app/],
  ])("erro ao preparar aparece e não há o que confirmar", async (e, frase) => {
    const f = falso({ preparar: () => { throw e; } });
    await atePreparar(f);
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(botao(/^Gravar /)).toBeNull();
  });
});

describe("Ação real: passo 2, confirmar", () => {
  it("um clique, com o mesmo corpo, o texto exato e o token de ação", async () => {
    const f = falso();
    await atePreparar(f, { A: "2", B: "ban" });
    await screen.findByRole("region", { name: "Conferência" });
    fireEvent.click(botao(/^Gravar /)!);
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir.mock.calls).toEqual([["/api/acao/confirmar",
      { ...corpoEsperado, confirmacao: "Entendo que não pode ser desfeita" }, "t-acao"]]);
    expect(botao("Preparar")).toBeNull();
    expect(secao().textContent).not.toMatch(/Falso Alfa|7000001/);
  });

  it("cliques repetidos confirmam uma vez", async () => {
    const f = falso({ confirmar: () => new Promise(() => {}) });
    await atePreparar(f);
    await screen.findByRole("region", { name: "Conferência" });
    const b = botao(/^Gravar /)!;
    fireEvent.click(b); fireEvent.click(b); fireEvent.click(b);
    await pausa();
    expect(f.agir).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Confirmação enviada.*não repita/)).toBeTruthy();
    expect(botao("Preparar")).toBeNull();
  });

  it("dois cliques antes do próximo desenho confirmam uma vez", async () => {
    const f = falso({ confirmar: () => new Promise(() => {}) });
    await atePreparar(f);
    await screen.findByRole("region", { name: "Conferência" });
    const b = botao(/^Gravar /)!;
    act(() => { b.click(); b.click(); });
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it.each<[string, () => void]>([
    ["ação da letra", () => acao("A", "3")],
    ["outra letra", () => acao("B", "ban")],
    ["Report", () => mudar(lista("Report"), "invalido")],
    ["motivo", () => mudar(lista("Motivo"), "4")],
    ["prova", () => mudar(texto("Prova"), "https://exemplo.invalid/outra")],
    ["descrição", () => mudar(texto("Descrição"), "x")],
    ["staff", () => mudar(texto("Staff"), "Outro Staff")],
    ["alerta", () => mudar(lista("Tipo de alerta"), "padrao")],
  ])("mudar %s descarta o preparado", async (_n, alterar) => {
    const f = falso();
    await atePreparar(f);
    await screen.findByRole("region", { name: "Conferência" });
    alterar();
    expect(conferencia()).toBeNull();
    expect(botao(/^Gravar /)).toBeNull();
    if (!botao("Preparar")!.disabled) {
      fireEvent.click(botao("Preparar")!);
      await screen.findByRole("region", { name: "Conferência" });
    }
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("preparar que responde depois de um campo mudar é descartado", async () => {
    let soltar = () => {};
    const f = falso({ preparar: (p) => new Promise((ok) => { soltar = () => ok(preparado(p)); }) });
    await atePreparar(f);
    mudar(texto("Staff"), "Outro Staff");
    soltar();
    await pausa();
    expect(conferencia()).toBeNull();
    expect(botao("Preparar")!.disabled).toBe(false);
  });

  it("trocar de caso descarta o preparado e os campos", async () => {
    const f = falso();
    await atePreparar(f);
    await screen.findByRole("region", { name: "Conferência" });
    await escolher("9100002");
    await waitFor(() => expect(texto("Staff").value).toBe(""));
    expect(conferencia()).toBeNull();
    await escolher("9100001");
    expect(conferencia()).toBeNull();
  });

  it.each<[string, () => unknown]>([
    ["502", () => { throw new ErroApi(502, "resultado_incerto"); }],
    ["500", () => { throw new ErroApi(500, "erro_interno"); }],
    ["código desconhecido", () => { throw new ErroApi(409, "novidade"); }],
    ["500 com código conhecido", () => { throw new ErroApi(500, "nada_aplicado"); }],
    ["queda de rede", () => { throw new TypeError("rede"); }],
    ["resposta vazia", () => ({})],
    ["feito com campo a mais", () => ({ ...feito, extra: 1 })],
    ["executada sem feito", () => ({ executada: true, estado: "incerto" })],
    ["já em andamento", () => ({ executada: false, estado: "em_andamento", hora: "10:00" })],
    ["já incerta", () => ({ executada: false, estado: "incerto", hora: "10:00" })],
    ["estado desconhecido", () => ({ executada: false, estado: "?", hora: "10:00" })],
  ])("na dúvida (%s): confira no site, não repete e não oferece de novo", async (_n, responder) => {
    const f = falso({ confirmar: responder });
    await ateConfirmar(f);
    expect((await screen.findByRole("alert")).textContent).toBe("Resultado incerto: confira no site, não repita.");
    const semNada = () => {
      expect(botao("Preparar")).toBeNull();
      expect(botao(/^Gravar /)).toBeNull();
    };
    semNada();
    await escolher("9100002");
    await waitFor(() => expect(botao("Preparar")).toBeTruthy());      // o outro caso não é travado
    await escolher("9100001");
    await screen.findByText(/confira no site/);
    semNada();
    fireEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    await escolher("9100001");
    semNada();
    await pausa();
    expect(f.agir).toHaveBeenCalledTimes(1);
    expect(f.preparos()).toHaveLength(1);
  });

  it("já gravada em outro clique: diz que nada foi feito agora e não oferece de novo", async () => {
    await ateConfirmar(falso({ confirmar: () => ({ executada: false, estado: "feito", hora: "10:05" }) }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/já estava gravada desde 10:05/);
    expect(botao("Preparar")).toBeNull();
  });

  it.each([
    [409, "nada_aplicado", /Nada foi gravado/],
    [409, "ficha_mudou", /mudou/],
    [401, "pedido_vencido", /venceu/],
    [403, "pedido_diferente", /Prepare de novo/],
    [503, "leitura_indisponivel", /Não consegui ler a página/],
    [503, "registro_indisponivel", /registro de ações/],
  ])("erro %i %s: descarta o preparado, não repete e deixa preparar de novo", async (status, codigo, frase) => {
    const f = falso({ confirmar: () => { throw new ErroApi(status, codigo); } });
    await ateConfirmar(f);
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(conferencia()).toBeNull();
    expect(botao(/^Gravar /)).toBeNull();
    await pausa();
    expect(f.agir).toHaveBeenCalledTimes(1);
    expect(f.preparos()).toHaveLength(1);
    fireEvent.click(botao("Preparar")!);
    await screen.findByRole("region", { name: "Conferência" });
    fireEvent.click(botao(/^Gravar /)!);
    await waitFor(() => expect(f.agir).toHaveBeenCalledTimes(2));    // o segundo pedido preparado também pode ser confirmado
  });

  it("501 no confirmar: só a frase de indisponível", async () => {
    await ateConfirmar(falso({ confirmar: () => { throw new AcaoIndisponivel(); } }));
    await screen.findByText("Esta ação está indisponível neste PC: nada foi feito.");
    expect(secao().querySelector("button, input, select")).toBeNull();
  });
});

describe("Ação real: avisar o denunciante", () => {
  const caixa = () => within(secao()).queryByRole("checkbox", { name: "Avisar o denunciante" }) as HTMLInputElement | null;
  const R = { letra: "R", salvo: { id: "7000009", nick: "" }, pagina: { id: "7000009", nick: "Falso Relator" }, bate: true };
  const comR = (extra: P = {}) => (p: Corpo) => preparado(p, { resumo: resumo(p, { letras: [linha("A"), { ...R, ...extra }] }) });
  async function pedindo(f: ReturnType<typeof falso>) {
    abrir(f.cliente);
    await escolher();
    preencher();
    fireEvent.click(caixa()!);
    fireEvent.click(botao("Preparar")!);
  }
  const avisos = (f: ReturnType<typeof falso>) => f.preparos().map(([, p]) => (p.dados as P).avisar_denunciante);

  it("vem desmarcada; marcada manda 'sim', mostra o Denunciante e confirma com o mesmo corpo", async () => {
    const f = falso({ preparar: comR() });
    abrir(f.cliente);
    await escolher();
    expect(caixa()!.checked).toBe(false);
    preencher();
    fireEvent.click(caixa()!);
    fireEvent.click(botao("Preparar")!);
    const c = await screen.findByRole("region", { name: "Conferência" });
    expect(avisos(f)).toEqual(["sim"]);
    expect(f.preparos()[0][1].letras).toEqual(["A"]);
    expect([...within(c).getAllByRole("row")[2].querySelectorAll("td")].map((x) => x.textContent))
      .toEqual(["Denunciante", "Avisar", "Nick não salvo ID 7000009", "Falso Relator ID 7000009", "Sim"]);
    fireEvent.click(botao(/^Gravar /)!);
    await screen.findByText("Ação gravada.");
    expect(f.agir.mock.calls[0][1]).toMatchObject({ letras: ["A"], dados: { avisar_denunciante: "sim" } });
  });

  it.each(["invalido", "insuficiente"])("%s: sem a caixa, manda vazio, e voltar a punir começa desmarcada", async (valor) => {
    const f = falso();
    abrir(f.cliente);
    await escolher();
    preencher();
    fireEvent.click(caixa()!);
    mudar(lista("Report"), valor);
    expect(caixa()).toBeNull();
    fireEvent.click(botao("Preparar")!);
    await screen.findByRole("region", { name: "Conferência" });
    expect(avisos(f)).toEqual([""]);
    mudar(lista("Report"), "");
    expect(caixa()!.checked).toBe(false);
  });

  it("o corpo do Inválido nunca leva o aviso, mesmo que os dados o tragam", () => {
    const d = { motivo_id: "", prova: "", descricao: "", staff: "Staff Falso", alerta: "", avisar_denunciante: "sim" as const, motivo_ban: "" };
    expect(montarCorpo(casos[0] as Caso, "invalido", {}, d)!.dados.avisar_denunciante).toBe("");
  });

  it("sem nenhuma letra punida, marcar o aviso não libera o Preparar", async () => {
    abrir(falso().cliente);
    await escolher();
    preencher({});
    fireEvent.click(caixa()!);
    expect(botao("Preparar")!.disabled).toBe(true);
  });

  it("marcar ou desmarcar descarta o preparado", async () => {
    const f = falso();
    await atePreparar(f);
    await screen.findByRole("region", { name: "Conferência" });
    fireEvent.click(caixa()!);
    expect(conferencia()).toBeNull();
    expect(botao(/^Gravar /)).toBeNull();
  });

  it("Denunciante diferente na página: bloqueado, sem confirmar", async () => {
    const pagina = { id: "7999999", nick: "Outro Falso" };
    await pedindo(falso({ preparar: (p) => ({ bloqueado: true, resumo: comR({ pagina, bate: false })(p).resumo }) }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Bloqueado/);
    expect(botao(/^Gravar /)).toBeNull();
  });

  it.each<[string, (p: Corpo) => unknown]>([
    ["pediu e não veio", (p) => preparado(p)],
    ["R antes das letras", (p) => preparado(p, { resumo: resumo(p, { letras: [R, linha("A")] }) })],
    ["R no lugar da letra", (p) => preparado(p, { resumo: resumo(p, { letras: [R] }) })],
    ["R duas vezes", (p) => preparado(p, { resumo: resumo(p, { letras: [linha("A"), R, R] }) })],
    ["token com R que não confere", comR({ pagina: { id: "7999999", nick: "Falso Relator" } })],
    ["token com R sem ID", comR({ salvo: { id: "", nick: "" }, pagina: { id: "", nick: "" } })],
    ["token com R de bate falso", comR({ bate: false })],
    ["R com campo a mais", comR({ steam: "x" })],
  ])("pedindo o aviso, resposta estranha é erro: %s", async (_n, responder) => {
    await pedindo(falso({ preparar: responder }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao(/^Gravar /)).toBeNull();
  });

  it.each([
    ["denunciante_sem_punicao", /Desmarque o aviso/],
    ["denunciante_reportado", /também é um dos reportados/],
    ["denunciante_ja_avisado", /já foi avisado/],
  ])("409 %s: diz o que fazer, no preparar e no confirmar, sem travar o caso", async (codigo, frase) => {
    const falha = () => { throw new ErroApi(409, codigo); };
    await pedindo(falso({ preparar: falha }));
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(botao(/^Gravar /)).toBeNull();
    cleanup();
    const f = falso({ preparar: comR(), confirmar: falha });
    await pedindo(f);
    await screen.findByRole("region", { name: "Conferência" });
    fireEvent.click(botao(/^Gravar /)!);
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(botao("Preparar")).toBeTruthy();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });

  it("R sem ter pedido é erro", async () => {
    await atePreparar(falso({ preparar: comR() }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(botao(/^Gravar /)).toBeNull();
  });
});

describe("Ação real: o que nunca dispara e o que não vaza", () => {
  it("Enter, Ctrl+Enter e Ctrl+K não preparam nem confirmam", async () => {
    const f = falso();
    window.location.hash = "#/toxi/toxicidade";              // a ação real vive onde o report é resolvido
    render(<App cliente={f.cliente} />);
    fireEvent.click(await screen.findByRole("button", { name: "Resolver o report 9100001" }));
    await screen.findByRole("region", { name: "Ação real" });
    preencher();
    const teclar = () => {
      for (const el of [window, texto("Staff"), texto("Prova"), lista("Motivo"), ...within(grupo("A")!).getAllByRole("radio")]) {
        fireEvent.keyDown(el, { key: "Enter" }); fireEvent.keyDown(el, { key: "Enter", ctrlKey: true });
        fireEvent.keyUp(el, { key: "Enter" });
      }
      fireEvent.keyDown(window, { key: "k", ctrlKey: true });
      const busca = screen.getByRole("textbox", { name: "Ir para uma tela" });
      fireEvent.change(busca, { target: { value: "Limpar Toxi" } });
      fireEvent.keyDown(busca, { key: "Enter" });
    };
    teclar();
    expect(f.preparos()).toHaveLength(0);
    fireEvent.click(botao("Preparar")!);
    await screen.findByRole("region", { name: "Conferência" });
    teclar();
    expect(f.preparos()).toHaveLength(1);
    expect(f.agir).not.toHaveBeenCalled();
    expect(secao().querySelector("form")).toBeNull();
    for (const b of secao().querySelectorAll("button")) expect(b.getAttribute("type")).toBe("button");
  });

  it("nick e ID não vão para o localStorage nem para o console", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    const logs = (["log", "info", "warn", "error", "debug"] as const).map((n) => vi.spyOn(console, n).mockImplementation(() => {}));
    await ateConfirmar(falso());
    await screen.findByText("Ação gravada.");
    expect(grava).not.toHaveBeenCalled();
    const dito = logs.flatMap((l) => l.mock.calls).map((c) => c.join(" ")).join(" ");
    expect(dito).not.toMatch(/Falso Alfa|7000001/);
  });

  it("com o cliente real: rotas certas, token de ação só no confirmar e 401 dele não derruba a sessão", async () => {
    const pedidos: [string, string][] = [];
    const rede = vi.fn(async (url: RequestInfo | URL, op?: RequestInit) => {
      const p = JSON.parse(String(op!.body));
      if (String(url).includes("/presenca")) {
        return new Response(JSON.stringify({ caso: p.caso, aviso: "" }), { headers: { "Content-Type": "application/json" } });
      }
      pedidos.push([String(url), (op!.headers as Record<string, string>).Authorization]);
      const ok = (d: unknown, status = 200) => new Response(JSON.stringify(d), { status, headers: { "Content-Type": "application/json" } });
      if (String(url).endsWith("/casos")) return ok({ casos });
      if (String(url).endsWith("/caso")) return ok({ ...casos[0], decisoes: DECISOES.map(([valor, texto]) => ({ valor, texto })), quem_decide: quem });
      if (String(url).endsWith("/preparar")) return ok(preparado(p));
      return ok({ erro: "pedido_vencido" }, 401);
    });
    const guarda = { getItem: () => "t-ler", setItem: vi.fn(), removeItem: vi.fn() };
    const cliente = criarCliente({ fetch: rede as unknown as typeof fetch, armazenamento: guarda });
    abrir(cliente);
    await escolher();
    preencher();
    fireEvent.click(botao("Preparar")!);
    await screen.findByRole("region", { name: "Conferência" });
    fireEvent.click(botao(/^Gravar /)!);
    expect((await screen.findByRole("alert")).textContent).toMatch(/venceu/);
    expect(pedidos.slice(2)).toEqual([["/api/acao/preparar", "Bearer t-ler"], ["/api/acao/confirmar", "Bearer t-acao"]]);
    expect(cliente.temSessao()).toBe(true);
    expect(guarda.removeItem).not.toHaveBeenCalled();
  });

  it("o código não guarda, não registra, não usa atalho nem HTML cru", () => {
    const fontes = import.meta.glob(["../reports/acaoReal.ts", "../reports/PassosReais.tsx", "../reports/Escolha.tsx"],
      { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    expect(Object.keys(fontes)).toHaveLength(3);
    for (const t of Object.values(fontes)) {
      expect(t).not.toMatch(/localStorage|sessionStorage|indexedDB|console\.|innerHTML|dangerouslySetInnerHTML|\beval\(|onKey|addEventListener|accessKey|autoFocus|<form|setInterval|setTimeout|https?:\/\/[a-z]|\bfetch\(/i);
    }
    expect(MOTIVOS).toHaveLength(20);
    expect(ALERTAS).toHaveLength(13);
  });
});

describe("Ação real: as listas da tela são as do motor (CONTRATO_TOXI_F2_B4.md)", () => {
  const um = (glob: Record<string, unknown>) => Object.values(glob)[0] as string;
  const core = um(import.meta.glob("../../../../modulos/garga/core.py", { query: "?raw", import: "default", eager: true }));
  const alertas = um(import.meta.glob("../../../../modulos/garga/alertas.py", { query: "?raw", import: "default", eager: true }));

  it("motivos: mesmos valores, nomes e ordem de core.MOTIVOS_PUNICAO", () => {
    const bloco = /MOTIVOS_PUNICAO = \[([\s\S]*?)\n\]/.exec(core)![1];
    const doMotor = [...bloco.matchAll(/\("(\d+)", "([^"]*)"\)/g)].map((m) => [m[1], m[2]]);
    expect(doMotor.length).toBeGreaterThan(0);
    expect(MOTIVOS.map(([v, t]) => [v, t])).toEqual(doMotor);
  });

  it("alertas: mesmas chaves, nomes e ordem de alertas.ALERTAS", () => {
    const doMotor = [...alertas.matchAll(/"chave": "([^"]+)",\s*"nome": "([^"]*)"/g)].map((m) => [m[1], m[2]]);
    expect(doMotor.length).toBeGreaterThan(0);
    expect(ALERTAS.map(([v, t]) => [v, t])).toEqual(doMotor);
  });
});

describe("Motivo do banimento no Resolver", () => {
  const doBan = () => screen.queryByRole("combobox", { name: "Motivo do banimento" }) as HTMLSelectElement | null;
  const corpos = (f: ReturnType<typeof falso>) => f.preparos().map(([, p]) => (p as unknown as Corpo).dados);

  it("só com Ban a lista é lida; vem Comportamento Tóxico, vai o escolhido e aparece na conferência", async () => {
    const f = falso();
    abrir(f.cliente);
    await escolher();
    preencher({ A: "2" });
    expect(doBan()).toBeNull();
    expect(f.chamadas.some(([r]) => r === "/api/punir/catalogo")).toBe(false);
    acao("B", "ban");
    await waitFor(() => expect(doBan()!.value).toBe(BANS[0]));
    mudar(doBan()!, BANS[1]);
    fireEvent.click(botao("Preparar")!);
    await waitFor(() => expect(conferencia()).toBeTruthy());
    expect(corpos(f)[0].motivo_ban).toBe(BANS[1]);
    expect(conferencia()!.textContent).toContain(`Motivo do banimento: ${BANS[1]}`);
    mudar(doBan()!, BANS[0]);                      // trocar o motivo descarta o que foi conferido
    expect(conferencia()).toBeNull();
    acao("B", "1");
    expect(conferencia()).toBeNull();
    fireEvent.click(botao("Preparar")!);
    await waitFor(() => expect(corpos(f)).toHaveLength(2));
    expect(corpos(f)[1].motivo_ban).toBe("");
  });

  it("sem a lista, o Ban não pode ser preparado", async () => {
    const f = falso({ catalogo: () => { throw new ErroApi(503, "nao_consegui_ler"); } });
    abrir(f.cliente);
    await escolher();
    preencher({ A: "ban" });
    expect((await screen.findByRole("alert")).textContent).toMatch(/Não consegui ler/);
    expect(botao("Preparar")!.disabled).toBe(true);
    expect(secao().textContent).toContain("o motivo do banimento");
  });

  it("montarCorpo: Resultado nunca leva motivo de ban", () => {
    const caso = casos[0] as Caso;
    const d = { motivo_id: "5", prova: "https://exemplo.invalid/p", descricao: "", staff: "x", alerta: "", avisar_denunciante: "" as const,
      motivo_ban: BANS[0] };
    expect(montarCorpo(caso, "invalido", {}, d)!.dados.motivo_ban).toBe("");
    expect(montarCorpo(caso, "", { A: "1" }, d)!.dados.motivo_ban).toBe("");
    expect(montarCorpo(caso, "", { A: "ban" }, { ...d, motivo_ban: "" })).toBeNull();
  });
});

describe("Botão de gravar", () => {
  it("diz o que faz e, recém-aparecido, não aceita clique", async () => {
    ARMAR.ms = 60;
    const f = falso();
    await atePreparar(f, { A: "2", B: "ban" });
    const b = (await screen.findByRole("button", { name: /^Gravar / })) as HTMLButtonElement;
    expect(b.textContent).toMatch(/Falso Alfa: C2, Falso Beta: Ban/);
    expect(b.disabled).toBe(true);
    fireEvent.click(b);
    expect(f.agir).not.toHaveBeenCalled();
    await waitFor(() => expect(b.disabled).toBe(false));
    fireEvent.click(b);
    fireEvent.click(b);
    expect(await screen.findByText("Ação gravada.")).toBeTruthy();
    expect(f.agir).toHaveBeenCalledTimes(1);
  });
});
