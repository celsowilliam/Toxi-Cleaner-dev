/// <reference types="vite/client" />
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { ErroApi, SemSessao, criarCliente, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { TELAS } from "../Pagina";
import { DECISOES } from "../reports/casoAberto";
import TelaCasoAberto from "../reports/TelaCasoAberto";

// Servidor falso no formato do LEIAME de app_unico/secoes/caso_aberto. Só dados inventados.
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

const ID1 = "c_" + "a".repeat(22);
const ID2 = "c_" + "b".repeat(22);
const ID3 = "c_" + "c".repeat(22);
const c1 = { caso: ID1, numero: "9100001", estado: "ok", letras: ["A", "B"] };
const c2 = { caso: ID2, numero: "9100002", estado: "ok", letras: ["A", "B", "C"] };
const c3 = { caso: ID3, numero: "9100003", estado: "nao_consegui_ler", letras: [] as string[] };
const todos = [c1, c2, c3];
const quem = "Quem decide é o staff.";
const opcoes = DECISOES.map(([valor, texto]) => ({ valor, texto }));
const detalhe = (p: P, extra: P = {}) => ({ ...todos.find((c) => c.caso === p.caso)!, decisoes: opcoes, quem_decide: quem, ...extra });

const item = (letra: string, valor: string) => {
  const rotulo = DECISOES.find(([v]) => v === valor)![1];
  const sem = valor === "sem_decisao", nada = valor === "nada";
  return {
    letra, decidir: rotulo, punir: sem ? "não aplica nada (ainda sem decisão)" : nada ? "não pune" : `aplicaria ${rotulo}`,
    devolver_rp: sem ? "Sem decisão" : nada ? "Reportado" : "Punido", recebe_devolucao: nada,
  };
};
const simulada = (p: P, extra: P = {}) => {
  const c = todos.find((x) => x.caso === p.caso)!;
  const valor = p.decisao as string;
  return {
    caso: c.caso, numero: c.numero, executada: false, decisao: DECISOES.find(([v]) => v === valor)![1],
    itens: (p.letras as string[]).map((l) => item(l, valor)), aviso: "Simulação: nada foi punido.", quem_decide: quem, ...extra,
  };
};
const normais: Rotas = { casos: () => ({ casos: todos }), caso: (p) => detalhe(p), simular: (p) => simulada(p) };

function falso(rotas: Rotas = {}) {
  const r = { ...normais, ...rotas };
  const chamadas: [string, P][] = [];
  const presencas: [string, P][] = [];                    // a presença corre em paralelo: contada à parte
  const agir = vi.fn(async () => { throw new Error("nada de ação"); });
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      (rota.includes("/presenca") ? presencas : chamadas).push([rota, params]);
      const f = r[rota.replace("/api/caso_aberto/", "")];
      if (!f) throw new ErroApi(404, "nao_encontrado");
      return f(params);
    }) as ClienteApi["ler"],
    agir: agir as unknown as ClienteApi["agir"],
  };
  return { cliente, chamadas, presencas, agir, rotas: () => chamadas.map(([n]) => n) };
}

const abrirTela = (c: ClienteApi) => render(<ClienteContexto.Provider value={c}><TelaCasoAberto /></ClienteContexto.Provider>);
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };
const escolher = async (numero = "9100001") => fireEvent.click(await screen.findByRole("option", { name: new RegExp(numero) }));
const botaoDecidir = () => screen.getByRole("button", { name: "Decidir (simular)" }) as HTMLButtonElement;
const letra = (l: string) => screen.getByRole("checkbox", { name: `Jogador ${l}` }) as HTMLInputElement;
const grupo = () => screen.getByRole("radiogroup", { name: "Decisão" });
const radios = () => within(grupo()).getAllByRole("radio") as HTMLInputElement[];
const marcada = () => radios().find((r) => r.checked)?.value ?? "";
const decidir = (v: string) => fireEvent.click(radios().find((r) => r.value === v)!);
async function simularNoCaso(valor = "alerta", letras = ["A"]) {
  await screen.findByRole("radiogroup", { name: "Decisão" });
  letras.forEach((l) => fireEvent.click(letra(l)));
  decidir(valor);
  fireEvent.click(botaoDecidir());
}

beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Caso aberto: só lê e simula", () => {
  it("está no menu em ToxiCleaner > Revisão manual", () => {
    expect(TELAS["toxi/revisao"]).toBe(TelaCasoAberto);
  });

  it("abrir lê só a lista e escolher um caso lê só o detalhe", async () => {
    const f = falso();
    abrirTela(f.cliente);
    await screen.findByRole("option", { name: /9100001/ });
    expect(f.chamadas).toEqual([["/api/caso_aberto/casos", {}]]);
    expect(screen.queryByRole("radiogroup")).toBeNull();
    await escolher();
    await screen.findByRole("radiogroup", { name: "Decisão" });
    expect(f.chamadas.slice(1)).toEqual([["/api/caso_aberto/caso", { caso: ID1 }]]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("Ctrl+K leva à tela e só lê a lista", async () => {
    const f = falso();
    window.location.hash = "#/config";                    // parte de uma tela que não lê nada
    render(<App cliente={f.cliente} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "caso aberto" } });
    expect(f.chamadas).toEqual([]);
    fireEvent.keyDown(campo, { key: "Enter" });
    await screen.findByRole("option", { name: /9100001/ });
    expect(window.location.hash).toBe("#/toxi/revisao");
    expect(f.rotas()).toEqual(["/api/caso_aberto/casos"]);
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("Decidir chama só simular, com id opaco, decisão e letras, e diz que é simulação", async () => {
    const f = falso();
    abrirTela(f.cliente);
    await escolher();
    await simularNoCaso("alerta", ["B", "A"]);
    const regiao = await screen.findByRole("region", { name: "Simulação" });
    expect(f.chamadas.slice(2)).toEqual([["/api/caso_aberto/simular", { caso: ID1, decisao: "alerta", letras: ["A", "B"] }]]);
    expect(f.agir).not.toHaveBeenCalled();
    expect(within(regiao).getByText("Simulação: nada foi gravado.")).toBeTruthy();
    expect(within(regiao).getAllByText("aplicaria Alerta")).toHaveLength(2);
    expect(within(regiao).getAllByText("Punido: não recebe")).toHaveLength(2);
    expect(screen.getByText(/O real reconfere.*"ANALISANDO REPORT ID 9100001" antes de agir/)).toBeTruthy();
    expect(screen.getByText(quem)).toBeTruthy();
  });

  it("com o cliente real, nenhum pedido vai a /api/acao nem para fora da seção", async () => {
    const urls: string[] = [];
    const rede = vi.fn(async (url: RequestInfo | URL, op?: RequestInit) => {
      if (String(url) === "/api/caso_aberto/presenca" || String(url) === "/api/caso_aberto/presenca_sair") {
        expect((op!.headers as Record<string, string>).Authorization).toBe("Bearer sessao-falsa");   // token `ler`
        return new Response(JSON.stringify({ caso: ID1, aviso: "" }), { headers: { "Content-Type": "application/json" } });
      }
      urls.push(String(url));
      const nome = String(url).split("/").pop()!;
      return new Response(JSON.stringify(normais[nome](JSON.parse(String(op!.body)))), { headers: { "Content-Type": "application/json" } });
    });
    const guarda = { getItem: () => "sessao-falsa", setItem: vi.fn(), removeItem: vi.fn() };
    abrirTela(criarCliente({ fetch: rede as unknown as typeof fetch, armazenamento: guarda }));
    await escolher();
    await simularNoCaso();
    await screen.findByRole("region", { name: "Simulação" });
    expect(urls).toEqual(["/api/caso_aberto/casos", "/api/caso_aberto/caso", "/api/caso_aberto/simular"]);
    expect(guarda.setItem).not.toHaveBeenCalled();
  });

  it("Devolver RP está desligado, com o aviso do Clássico, e clicar não pede nada", async () => {
    const f = falso();
    abrirTela(f.cliente);
    for (const numero of ["9100001", "9100003"]) {
      await escolher(numero);
      const rp = (await screen.findByRole("button", { name: "Devolver RP" })) as HTMLButtonElement;
      expect(rp.disabled).toBe(true);
      expect(screen.getByText(/Use o Clássico/)).toBeTruthy();
      const antes = f.chamadas.length;
      fireEvent.click(rp);
      expect(f.chamadas).toHaveLength(antes);
    }
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("nada vem escolhido e Decidir só liga com letra e decisão", async () => {
    const f = falso();
    abrirTela(f.cliente);
    await escolher();
    await screen.findByRole("radiogroup", { name: "Decisão" });
    expect(marcada()).toBe("");
    expect(letra("A").checked || letra("B").checked).toBe(false);
    expect(botaoDecidir().disabled).toBe(true);
    fireEvent.click(letra("A"));
    expect(botaoDecidir().disabled).toBe(true);
    fireEvent.click(letra("A"));
    decidir("ban");
    expect(botaoDecidir().disabled).toBe(true);
    expect(f.rotas()).not.toContain("/api/caso_aberto/simular");
  });

  it("um clique repetido durante a simulação não pede duas vezes", async () => {
    const f = falso({ simular: () => new Promise(() => {}) });
    abrirTela(f.cliente);
    await escolher();
    await simularNoCaso();
    fireEvent.click(botaoDecidir());
    expect(f.rotas().filter((r) => r.endsWith("simular"))).toHaveLength(1);
  });

  it("Sem decisão não sugere punição nem devolução", async () => {
    abrirTela(falso().cliente);
    await escolher();
    await simularNoCaso("sem_decisao");
    const regiao = await screen.findByRole("region", { name: "Simulação" });
    expect(within(regiao).getByText("Sem decisão: sem sugestão")).toBeTruthy();
    expect(within(regiao).getByText("não aplica nada (ainda sem decisão)")).toBeTruthy();
    expect(regiao.textContent).not.toMatch(/aplicaria|receberia|Reportado|Punido/);
  });

  it("Nada: Reportado receberia a devolução", async () => {
    abrirTela(falso().cliente);
    await escolher();
    await simularNoCaso("nada");
    expect(await screen.findByText("Reportado: receberia a devolução")).toBeTruthy();
  });

  it("caso que não foi lido diz isso na lista e no detalhe, sem formulário", async () => {
    abrirTela(falso().cliente);
    const opcao = await screen.findByRole("option", { name: /9100003/ });
    expect(opcao.textContent).toContain("Não consegui ler os jogadores");
    fireEvent.click(opcao);
    expect(await screen.findByText(/Não consegui ler os jogadores deste caso/)).toBeTruthy();
    expect(screen.queryByRole("radiogroup")).toBeNull();
    expect(screen.queryByRole("button", { name: "Decidir (simular)" })).toBeNull();
  });

  it.each([
    [erro(503, "dados_ilegiveis"), /Não consegui ler o histórico/],
    [erro(503, "config_indisponivel"), /Não consegui ler a configuração/],
    [erro(500, "erro_interno"), /Erro de leitura/],
    [() => { throw new SemSessao(); }, /A sessão terminou/],
    [() => { throw new TypeError("rede"); }, /Não consegui falar com o app/],
  ])("erro na lista é erro, nunca lista vazia", async (casos, frase) => {
    abrirTela(falso({ casos }).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByText("Nenhum caso em revisão manual.")).toBeNull();
    expect(screen.getByRole("button", { name: "Atualizar" })).toBeTruthy();
  });

  it("lista vazia de verdade diz que não há caso", async () => {
    abrirTela(falso({ casos: () => ({ casos: [] }) }).cliente);
    expect(await screen.findByText("Nenhum caso em revisão manual.")).toBeTruthy();
  });

  it.each([
    ["sem a lista", {}],
    ["lista que não é lista", { casos: null }],
    ["campo a mais na resposta", { casos: [c1], extra: 1 }],
    ["nick junto do caso", { casos: [{ ...c1, nick: "Jogador Falso" }] }],
    ["id que não é opaco", { casos: [{ ...c1, caso: "9100001" }] }],
    ["letra que é um nome", { casos: [{ ...c1, letras: ["Jogador Falso"] }] }],
    ["ok sem letras", { casos: [{ ...c1, letras: [] }] }],
    ["não lido com letras", { casos: [{ ...c3, letras: ["A"] }] }],
    ["sete letras", { casos: [{ ...c1, letras: [..."ABCDEFG"] }] }],
    ["estado desconhecido", { casos: [{ ...c1, estado: "talvez" }] }],
    ["caso repetido", { casos: [c1, c1] }],
  ])("lista inesperada é erro: %s", async (_nome, resposta) => {
    abrirTela(falso({ casos: () => resposta }).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("option")).toBeNull();
    expect(document.body.textContent).not.toContain("Jogador Falso");
  });

  it.each([
    ["outro caso", { caso: ID2 }],
    ["outro número", { numero: "9100002" }],
    ["letras diferentes das da lista", { letras: ["A", "B", "C"] }],
    ["estado diferente", { estado: "nao_consegui_ler", letras: [] }],
    ["nick junto", { nick: "Jogador Falso" }],
    ["sugestão de IA", { sugestao: "ban" }],
    ["outra frase de quem decide", { quem_decide: "A IA sugere ban." }],
    ["rótulo de decisão trocado", { decisoes: [{ valor: "nada", texto: "IA sugere" }, ...opcoes.slice(1)] }],
    ["decisão a menos", { decisoes: opcoes.slice(0, -1) }],
  ])("detalhe inesperado é erro e não deixa simular: %s", async (_nome, extra) => {
    abrirTela(falso({ caso: (p) => detalhe(p, extra) }).cliente);
    await escolher();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("radiogroup")).toBeNull();
    expect(document.body.textContent).not.toMatch(/Jogador Falso|IA sugere/);
  });

  it.each([
    ["diz que executou", { executada: true }],
    ["sem dizer se executou", { executada: undefined }],
    ["outro caso", { caso: ID2 }],
    ["outro número", { numero: "9100002" }],
    ["outra decisão", { decisao: "Ban" }],
    ["outra letra", { itens: [item("B", "alerta")] }],
    ["letra a mais", { itens: [item("A", "alerta"), item("B", "alerta")] }],
    ["sem itens", { itens: [] }],
    ["punição de outra decisão", { itens: [{ ...item("A", "alerta"), punir: "aplicaria Ban" }] }],
    ["devolução para quem foi punido", { itens: [{ ...item("A", "alerta"), recebe_devolucao: true }] }],
    ["papel trocado", { itens: [{ ...item("A", "alerta"), devolver_rp: "Reportado" }] }],
    ["nick no item", { itens: [{ ...item("A", "alerta"), nick: "Jogador Falso" }] }],
    ["campo a mais", { alvo: "Jogador Falso" }],
    ["outra frase de quem decide", { quem_decide: "A IA decide." }],
  ])("simulação inesperada é erro, sem resultado: %s", async (_nome, extra) => {
    abrirTela(falso({ simular: (p) => simulada(p, extra) }).cliente);
    await escolher();
    await simularNoCaso();
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("region", { name: "Simulação" })).toBeNull();
    expect(document.body.textContent).not.toContain("Jogador Falso");
  });

  it.each([
    [erro(404, "caso_nao_encontrado"), /saiu da revisão ou o app foi reaberto/],
    [erro(409, "caso_nao_consegui_ler"), /não dá para simular/],
    [erro(400, "letra_invalida"), /não tem uma das letras/],
  ])("erro na simulação aparece, sem resultado", async (simular, frase) => {
    abrirTela(falso({ simular }).cliente);
    await escolher();
    await simularNoCaso();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(screen.queryByRole("region", { name: "Simulação" })).toBeNull();
  });

  it("mudar a decisão ou as letras apaga a simulação anterior", async () => {
    abrirTela(falso().cliente);
    await escolher();
    await simularNoCaso();
    await screen.findByRole("region", { name: "Simulação" });
    decidir("ban");
    expect(screen.queryByRole("region", { name: "Simulação" })).toBeNull();
    fireEvent.click(botaoDecidir());
    await screen.findByRole("region", { name: "Simulação" });
    fireEvent.click(letra("B"));
    expect(screen.queryByRole("region", { name: "Simulação" })).toBeNull();
  });

  it("resposta atrasada de uma escolha antiga é descartada", async () => {
    let soltar = () => {};
    const f = falso({ simular: (p) => new Promise((ok) => { soltar = () => ok(simulada(p)); }) });
    abrirTela(f.cliente);
    await escolher();
    await simularNoCaso("ban");
    decidir("nada");
    soltar();
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByRole("region", { name: "Simulação" })).toBeNull();
    expect(screen.queryByText("aplicaria Ban")).toBeNull();
  });

  it("trocar de caso zera decisão, letras e simulação", async () => {
    abrirTela(falso().cliente);
    await escolher();
    await simularNoCaso();
    await screen.findByRole("region", { name: "Simulação" });
    await escolher("9100002");
    await screen.findByRole("checkbox", { name: "Jogador C" });
    expect(screen.queryByRole("region", { name: "Simulação" })).toBeNull();
    expect(marcada()).toBe("");
    expect(letra("A").checked).toBe(false);
  });

  it("Atualizar lê de novo e fecha o caso aberto", async () => {
    const f = falso();
    abrirTela(f.cliente);
    await escolher();
    await screen.findByRole("radiogroup", { name: "Decisão" });
    fireEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    await screen.findByText("Escolha um caso.");
    expect(f.rotas().filter((r) => r.endsWith("/casos"))).toHaveLength(2);
    expect(screen.queryByRole("radiogroup")).toBeNull();
  });

  it("nada de caso vai para o localStorage", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    abrirTela(falso().cliente);
    await escolher();
    await simularNoCaso();
    await waitFor(() => expect(screen.getByRole("region", { name: "Simulação" })).toBeTruthy());
    expect(grava).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
  });

  it("o código da tela não tem ação, HTML cru, eval, armazenamento nem endereço de fora", () => {
    const fontes = import.meta.glob(["../reports/casoAberto.ts", "../reports/TelaCasoAberto.tsx", "../reports/Escolha.tsx"],
      { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    expect(Object.keys(fontes)).toHaveLength(3);
    for (const texto of Object.values(fontes)) {
      expect(texto).not.toMatch(/\.agir\b|\/api\/acao|innerHTML|dangerouslySetInnerHTML|\beval\(|new Function|localStorage|sessionStorage|indexedDB|https?:\/\/|\bfetch\(/i);
    }
  });
});

describe("Caso aberto: a decisão em botões", () => {
  it("são os 9 valores de sempre, num grupo só de radios, nenhum marcado, com a cor pela gravidade", async () => {
    abrirTela(falso().cliente);
    await escolher();
    await screen.findByRole("radiogroup", { name: "Decisão" });
    expect(radios().map((r) => r.value)).toEqual(DECISOES.map(([v]) => v));
    expect(radios().map((r) => r.closest("label")!.textContent)).toEqual(DECISOES.map(([, t]) => t));
    expect(new Set(radios().map((r) => r.name)).size).toBe(1);          // um grupo: as setas trocam dentro dele
    expect(radios().some((r) => r.checked || r.tabIndex < 0 || r.disabled)).toBe(false);
    expect(radios().map((r) => r.closest("label")!.className.replace("chip ", ""))).toEqual(
      ["tom-nada", "tom-alerta", "tom-cartao", "tom-cartao", "tom-cartao", "tom-cartao", "tom-cartao", "tom-ban", "tom-neutro"]);
    expect(screen.queryByRole("combobox", { name: "Decisão" })).toBeNull();
  });

  it.each(DECISOES.map(([v]) => v))("o botão %s manda esse mesmo valor na simulação", async (valor) => {
    const f = falso();
    abrirTela(f.cliente);
    await escolher();
    await simularNoCaso(valor);
    expect(f.chamadas[f.chamadas.length - 1]).toEqual(["/api/caso_aberto/simular", { caso: ID1, decisao: valor, letras: ["A"] }]);
  });
});

describe("Caso aberto: número de report não numérico", () => {
  const ruim = (numero: string) => ({ ...c2, numero });

  it.each(["abc-123", "Jogador Falso", "", "9100002 ", "1234567890123"])("a linha com número %j sai sozinha; as outras abrem", async (numero) => {
    const f = falso({ casos: () => ({ casos: [c1, ruim(numero), c3] }) });
    abrirTela(f.cliente);
    await screen.findByRole("option", { name: /9100001/ });
    expect(screen.getAllByRole("option").map((o) => o.querySelector(".item-titulo")!.textContent))
      .toEqual(["Caso 9100001", "Caso 9100003"]);
    expect(screen.getByRole("alert").textContent).toMatch(/^1 caso ficou fora da lista: não li o número do report/);
    expect(document.body.textContent).not.toMatch(/abc-123|Jogador Falso/);
    await escolher();
    await screen.findByRole("radiogroup", { name: "Decisão" });
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("só linhas ruins não vira 'Nenhum caso'", async () => {
    abrirTela(falso({ casos: () => ({ casos: [{ ...c1, numero: "x" }, ruim("y")] }) }).cliente);
    expect((await screen.findByRole("alert")).textContent).toMatch(/^2 casos ficaram fora da lista/);
    expect(screen.queryByText(/Nenhum caso/)).toBeNull();
    expect(screen.queryByRole("option")).toBeNull();
  });

  it.each([
    ["campo a mais", { ...c2, numero: "x", nick: "Inventado" }],
    ["id que não é opaco", { ...c2, numero: "x", caso: "9100002" }],
    ["letras fora da ordem", { ...c2, numero: "x", letras: ["B"] }],
    ["número que não é texto", { ...c2, numero: 9100002 }],
    ["id repetido", { ...c2, numero: "x", caso: ID1 }],
  ])("outro defeito (%s) continua recusando a lista inteira", async (_n, linha) => {
    abrirTela(falso({ casos: () => ({ casos: [c1, linha] }) }).cliente);
    await screen.findByRole("alert");
    expect(screen.queryByRole("option")).toBeNull();
    expect(screen.queryByText(/fora da lista/)).toBeNull();
  });
});

describe("Caso aberto: presença (só aviso)", () => {
  const outro = "Outro admin está neste report agora: Admin Falso.";
  const normal: Rotas = { presenca: (p) => ({ caso: p.caso, aviso: "" }), presenca_sair: (p) => ({ caso: p.caso }) };
  const bater = (id: string) => ["/api/caso_aberto/presenca", { caso: id }];
  const saida = (id: string) => ["/api/caso_aberto/presenca_sair", { caso: id }];
  const passar = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  const aviso = () => document.querySelector("[data-presenca]")?.textContent ?? null;
  afterEach(() => { cleanup(); vi.useRealTimers(); });

  async function abrirCaso(rotas: Rotas = {}) {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const f = falso({ ...normal, ...rotas });
    const tela = abrirTela(f.cliente);
    await screen.findByRole("option", { name: /9100001/ });
    expect(f.presencas).toEqual([]);
    await escolher();
    await passar(0);
    return { ...f, tela };
  }

  it("pede ao abrir o caso (só o id) e a cada 45 s", async () => {
    const f = await abrirCaso();
    expect(f.presencas).toEqual([bater(ID1)]);
    await passar(44_000);
    expect(f.presencas).toHaveLength(1);
    await passar(1_500);
    expect(f.presencas).toEqual([bater(ID1), bater(ID1)]);
    expect(aviso()).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it("mostra o aviso, não bloqueia nada e não guarda nem escreve o nome", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    const logs = (["log", "info", "warn", "error", "debug"] as const).map((n) => vi.spyOn(console, n).mockImplementation(() => {}));
    await abrirCaso({ presenca: (p) => ({ caso: p.caso, aviso: outro }) });
    expect(aviso()).toBe(outro);
    await simularNoCaso();
    expect(await screen.findByRole("region", { name: "Simulação" })).toBeTruthy();
    expect(grava).not.toHaveBeenCalled();
    expect(logs.flatMap((l) => l.mock.calls).join(" ")).not.toContain("Admin Falso");
  });

  it.each<[string, (p: P) => unknown]>([
    ["erro do app", erro(503, "dados_ilegiveis")],
    ["resposta sem aviso", (p) => ({ caso: p.caso })],
    ["aviso de outro caso", () => ({ caso: ID2, aviso: "" })],
    ["resposta que não volta", () => new Promise(() => {})],
  ])("%s nunca vira 'ninguém'", async (nome, presenca) => {
    await abrirCaso({ presenca });
    if (nome === "resposta que não volta") { expect(aviso()).toMatch(/^Conferindo/); await passar(45_000); }
    expect(aviso()).toMatch(/não deu para saber/);
    expect(await screen.findByRole("radiogroup", { name: "Decisão" })).toBeTruthy();
  });

  it("falha depois de 'ninguém' passa a avisar", async () => {
    let vez = 0;
    await abrirCaso({ presenca: (p) => { if (++vez > 1) throw new ErroApi(500, "x"); return { caso: p.caso, aviso: "" }; } });
    expect(aviso()).toBeNull();
    await passar(45_000);
    expect(aviso()).toMatch(/não deu para saber/);
  });

  it("trocar de caso sai do anterior e o aviso dele não passa para o outro", async () => {
    const f = await abrirCaso({ presenca: (p) => (p.caso === ID1 ? { caso: ID1, aviso: outro } : new Promise(() => {})) });
    await escolher("9100002");
    await passar(0);
    expect(f.presencas.slice(1).sort()).toEqual([bater(ID2), saida(ID1)].sort());
    expect(aviso()).toMatch(/^Conferindo/);
    await passar(90_000);
    expect(f.presencas.filter(([r, p]) => r.endsWith("/presenca") && p.caso === ID1)).toHaveLength(1);
  });

  it.each<[string, () => void]>([
    ["Atualizar", () => fireEvent.click(screen.getByRole("button", { name: "Atualizar" }))],
    ["trocar de tela", () => cleanup()],
  ])("%s sai e para de bater", async (_n, fazer) => {
    const f = await abrirCaso();
    fazer();
    await passar(100_000);
    expect(f.presencas).toEqual([bater(ID1), saida(ID1)]);
  });

  it("sair espera a batida pendente", async () => {
    let soltar: (v: unknown) => void = () => {};
    const f = await abrirCaso({ presenca: () => new Promise((r) => { soltar = r; }) });
    cleanup();
    await passar(0);
    expect(f.presencas).toEqual([bater(ID1)]);
    soltar({ caso: ID1, aviso: "" });
    await passar(0);
    expect(f.presencas).toEqual([bater(ID1), saida(ID1)]);
  });

  it("fechar a página sai (melhor esforço)", async () => {
    const f = await abrirCaso();
    window.dispatchEvent(new Event("pagehide"));
    expect(f.presencas).toEqual([bater(ID1), saida(ID1)]);
  });

  it("linha sem número de report não abre e não chama a presença", async () => {
    const f = falso({ ...normal, casos: () => ({ casos: [{ ...c1, numero: "" }] }) });
    abrirTela(f.cliente);
    await screen.findByRole("alert");
    expect(f.presencas).toEqual([]);
  });
});
