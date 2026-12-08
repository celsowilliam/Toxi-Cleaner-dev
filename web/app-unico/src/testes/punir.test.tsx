import { ESPERA } from "../punir/Simulacao";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { trocar } from "./trocar";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaPunir from "../punir/TelaPunir";
import { motivoBan } from "../punir/MotivoBan";
import type { Catalogo } from "../punir/dados";
import TelaComparar from "../smurf/TelaComparar";

// Servidor falso no formato de app_unico/CONTRATO_PUNIR.md. Só dados inventados.
type P = Record<string, unknown>;
type Rotas = Record<string, (p: P) => unknown>;

const M = (id: string, nome: string, tipo = "garga.punir") => ({ id, nome, explicacao: `${nome}.`, tipo, campos: [], campos_do_par: [] });
const catalogo = {
  modalidades: [M("smurf", "Smurf e punir a principal", "smurf.punir"), M("smurf_sem_punicao", "Smurf sem punir a principal", "smurf.punir"),
    M("inversao", "Inverter punição", "smurf.punir"), M("compartilhamento", "Compartilhamento de conta"), M("toxicidade", "Toxicidade"), M("alerta", "Alerta")],
  niveis: [{ valor: "1", rotulo: "1 (3 dias)" }, { valor: "2", rotulo: "2 (10 dias)" }], nivel_ban: "ban", nivel_padrao: "2",
  motivos: [{ valor: "23", rotulo: "Mau uso do chat (voice)" }],
  alertas: [{ chave: "padrao", nome: "Aviso padrão", assunto: "Assunto padrão", texto: "Texto padrão" }],
  admin_id: "123", max_contas: 3,
};
const CASO = "c_" + "a".repeat(24);
const BANS = ["Comportamento Tóxico", "Entrar em contato com a administração",
  "Usuário suspenso por uso de conta secundária ou smurf na Gamers Club"];
const SMURF = BANS[2];
const motivos = { motivos_ban: BANS.map((v) => ({ valor: v, rotulo: v })),
  motivo_ban_padrao: { smurf: SMURF, smurf_sem_punicao: SMURF, inversao: SMURF, toxicidade: BANS[0] } };
const simulado = (p: P, extra: P = {}) => ({
  caso: CASO, tipo: "smurf.punir", modalidade: p.so_observacao ? "smurf_sem_punicao" : p.modalidade, decisao: "aplicar", letras: ["A", "B"],
  contas: [{ letra: "A", papel: "smurf", entrada: "100002", acao: "Banir (permaban automático)" },
    { letra: "B", papel: "principal", entrada: "100001", acao: "Cartão 2 (10 dias)" }],
  textos: { obs_principal: "nota", ...(p.motivo_ban ? { motivo_ban: p.motivo_ban as string } : {}) }, avisos: [], validade_s: 1800, ...extra,
});

const salvo = (invisivel: boolean) => ({ invisivel, admin_id: "123", planilha: "Alfa", planilhas: ["Alfa"],
  equipe: { conectada: false, gcid: "", nome: "" } });

function falso(rotas: Rotas = {}) {
  const r: Rotas = { "punir/catalogo": () => ({ ...catalogo, ...motivos }), "punir/rascunho": (p) => simulado(p),
    "config_garga/ler": () => salvo(false),
    "ferramentas_scanner/estado": () => ({ estado: "parado", codigo: "", feitos: 0, total: 0, contas: 0, mensagem: "" }), ...rotas };
  const chamadas: [string, P][] = [];
  const agir = vi.fn(async () => { throw new Error("nada de ação"); });
  const cliente: ClienteApi = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {},
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/", "");
      if (nome !== "config_garga/ler" && nome !== "ferramentas_scanner/estado") chamadas.push([nome, params]);      // o modo fantasma salvo é lido à parte
      if (!r[nome]) throw new ErroApi(404, "nao_encontrado");
      return r[nome](params);
    }) as ClienteApi["ler"],
    agir: agir as unknown as ClienteApi["agir"],
  };
  const rascunhos = () => chamadas.filter(([n]) => n === "punir/rascunho").map(([, p]) => p);
  return { cliente, chamadas, rascunhos, agir };
}
const com = (c: ClienteApi, el: JSX.Element) => render(<ClienteContexto.Provider value={c}>{el}</ClienteContexto.Provider>);
const campo = (nome: string | RegExp) => screen.getByLabelText(nome) as HTMLInputElement;
const marcado = (nome: string) => campo(nome).querySelector<HTMLInputElement>("input:checked")?.value ?? "";
const mudar = (nome: string | RegExp, value: string) => {
  const el = campo(nome);
  if (el.getAttribute("role") === "radiogroup") fireEvent.click(el.querySelector(`input[value="${value}"]`)!);
  else trocar(el, value);
};
const ver = () => screen.getByRole("button", { name: /^(Aplicar punição|Enviar alerta)$/ }) as HTMLButtonElement;
const simulacao = () => screen.queryByRole("group", { name: "Pedido" });
const aba = (nome: string) => fireEvent.click(screen.getByRole("tab", { name: nome }));
const escolherRadio = (nome: RegExp) => fireEvent.click(screen.getByRole("radio", { name: nome }));
const erro = (status: number, codigo: string) => () => { throw new ErroApi(status, codigo); };

async function abrir(rotas: Rotas = {}) {
  const f = falso(rotas);
  com(f.cliente, <TelaPunir />);
  await screen.findByRole("tablist", { name: "Tipo de punição" });
  return f;
}
async function enviar(f: ReturnType<typeof falso>) {
  const antes = f.rascunhos().length;
  await waitFor(() => expect(f.rascunhos()).toHaveLength(antes + 1));
  return f.rascunhos()[antes];
}
const smurfPreenchido = () => { mudar(/^Conta principal/, " 100001 "); mudar(/^Smurfs/, "100002\n100003"); };

beforeEach(() => { localStorage.clear(); ESPERA.ms = 0; });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Punir: o pedido por modalidade (só simulação)", () => {
  it("abrir só lê o catálogo; os quatro tipos e as três opções de smurf aparecem; o ID de admin vem preenchido", async () => {
    const f = await abrir();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Smurf", "Compartilhamento", "Toxicidade", "Alerta"]);
    expect(within(screen.getByRole("radiogroup", { name: "O que fazer" })).getAllByRole("radio").map((r) => r.getAttribute("aria-label")))
      .toEqual(["Smurf e punir a principal", "Smurf sem punir a principal", "Inverter punição"]);
    expect(campo("Seu ID de admin").value).toBe("123");
    expect(ver().disabled).toBe(true);
    expect(f.chamadas.filter(([n]) => n !== "punir/ultimos")).toEqual([["punir/catalogo", {}]]);
  });

  it("smurf: manda só os campos do contrato, não repete as contas e nada a confirmar antes do preparar", async () => {
    const f = await abrir();
    smurfPreenchido();
    expect(await enviar(f)).toEqual({ modalidade: "smurf", admin_id: "123", principal: "100001", smurfs: "100002\n100003",
      obs_principal: "", obs_smurfs: "", nivel: "2", principal_inativa: false, motivo_ban: SMURF });
    const r = await screen.findByRole("group", { name: "Pedido" });
    expect(within(r).queryByRole("button", { name: "Fechar" })).toBeNull();
    expect(within(r).queryByRole("table")).toBeNull();                              // as contas só na conferência ao vivo
    expect(within(r).queryByRole("button", { name: "Confirmar e punir" })).toBeNull();      // antes do preparar não há o que confirmar
    expect(f.agir).not.toHaveBeenCalled();
    expect(f.chamadas.map(([n]) => n).filter((n) => n !== "acao/preparar" && n !== "punir/ultimos")).toEqual(["punir/catalogo", "punir/rascunho"]);
  });

  const escondido = () => screen.getByRole("checkbox", { name: "Navegador escondido" }) as HTMLInputElement;

  it("o navegador escondido começa no modo fantasma salvo; quando ele chega, a simulação anterior sai", async () => {
    let soltar!: (v: unknown) => void;
    const f = await abrir({ "config_garga/ler": () => new Promise((r) => { soltar = r; }) });
    smurfPreenchido();
    expect((await enviar(f)).invisivel).toBeUndefined();
    await screen.findByRole("group", { name: "Pedido" });
    ESPERA.ms = 100000;
    soltar(salvo(true));
    await waitFor(() => expect(escondido().checked).toBe(true));
    await waitFor(() => expect(simulacao()).toBeNull());
    ESPERA.ms = 0;
    mudar("Seu ID de admin", "124");
    expect((await enviar(f)).invisivel).toBe(true);
  });

  it("o que o staff marcou vale mais que o salvo que chega depois", async () => {
    let soltar!: (v: unknown) => void;
    await abrir({ "config_garga/ler": () => new Promise((r) => { soltar = r; }) });
    fireEvent.click(escondido()); fireEvent.click(escondido());
    await act(async () => { soltar(salvo(true)); });
    expect(escondido().checked).toBe(false);
  });

  it("sem ler o modo fantasma, a tela diz", async () => {
    await abrir({ "config_garga/ler": erro(503, "nao_consegui_ler") });
    expect(await screen.findByText("Não li o modo fantasma salvo.")).toBeTruthy();
  });

  const doBan = () => screen.queryByLabelText("Motivo do banimento") as HTMLSelectElement | null;

  it("smurf: a lista do app vem inteira, com Smurf pré-escolhido, e vai o que o staff escolher", async () => {
    const f = await abrir();
    expect(doBan()!.value).toBe(SMURF);
    fireEvent.click(doBan()!);
    expect([...doBan()!.parentElement!.querySelectorAll<HTMLElement>("[data-valor]")].map((o) => o.dataset.valor)).toEqual(BANS);
    fireEvent.click(doBan()!);
    smurfPreenchido();
    mudar("Motivo do banimento", BANS[1]);
    expect((await enviar(f)).motivo_ban).toBe(BANS[1]);
  });

  it("toxicidade: o motivo só aparece com Ban, em Comportamento Tóxico; sem Ban não vai", async () => {
    const f = await abrir();
    aba("Toxicidade");
    expect(doBan()).toBeNull();
    mudar("Jogador 1", "100001"); mudar("Motivo da punição", "23"); mudar("Link da prova", "https://exemplo.invalid/p");
    mudar("Quem denunciou", "100009"); mudar("O que o jogador disse ou fez", "xingou"); mudar("Punição do jogador 1", "ban");
    expect(doBan()!.value).toBe(BANS[0]);
    expect((await enviar(f)).motivo_ban).toBe(BANS[0]);
    mudar("Punição do jogador 1", "1");
    expect(doBan()).toBeNull();
    expect("motivo_ban" in (await enviar(f))).toBe(false);
  });

  it("valor fora da lista não é motivo", () => {
    const cat = { ...catalogo, ...motivos } as unknown as Catalogo;
    expect(motivoBan(cat, "smurf", "Inventado")).toBe("");
    expect(motivoBan(cat, "smurf", "")).toBe(SMURF);
    expect(motivoBan(undefined, "smurf", SMURF)).toBe("");
  });

  it("sem a lista do app não há ban: nada é pedido", async () => {
    await abrir({ "punir/catalogo": () => catalogo });
    smurfPreenchido();
    expect(screen.getByRole("alert").textContent).toMatch(/Não li os motivos de banimento/);
    expect(ver().disabled).toBe(true);
  });

  it.each<[string, P]>([["padrão fora da lista", { motivo_ban_padrao: { smurf: "Outro" } }], ["lista sem rótulo", { motivos_ban: BANS.map((v) => ({ valor: v })) }]])(
    "catálogo com %s é erro", async (_n, extra) => {
      const f = falso({ "punir/catalogo": () => ({ ...catalogo, ...motivos, ...extra }) });
      com(f.cliente, <TelaPunir />);
      expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    });

  it.each<[string, P]>([["outro motivo", { motivo_ban: BANS[0] }], ["sem o motivo", {}]])(
    "rascunho que volta com %s é erro", async (_n, textos) => {
      const f = await abrir({ "punir/rascunho": (p) => simulado(p, { textos }) });
      smurfPreenchido();
      await enviar(f);
      expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
      expect(simulacao()).toBeNull();
    });

  it("sem punir a principal: nem nível nem inativa vão; mudar de opção apaga o que estava digitado", async () => {
    const f = await abrir();
    smurfPreenchido();
    escolherRadio(/Smurf sem punir/);
    expect(campo(/^Conta principal/).value).toBe("");
    expect(screen.queryByLabelText("Nível da punição")).toBeNull();
    smurfPreenchido();
    expect(Object.keys(await enviar(f)).sort()).toEqual(["admin_id", "modalidade", "motivo_ban", "obs_principal", "obs_smurfs", "principal", "smurfs"]);
  });

  it("inverter e compartilhamento mandam os próprios campos", async () => {
    const f = await abrir();
    expect(screen.queryByLabelText("Nível da punição")).toBeNull();               // smurf é ban: a principal leva C2 fixo
    escolherRadio(/Inverter/);
    expect(screen.queryByLabelText("Nível da punição")).toBeNull();
    mudar(/^Conta punida hoje/, "100001"); mudar(/^Contas que serão banidas/, "100002");
    expect(await enviar(f)).toEqual({ modalidade: "inversao", admin_id: "123", conta_atual: "100001", contas_novas: "100002", observacao: "",
      nivel: "2", principal_inativa: false, motivo_ban: SMURF });
    aba("Compartilhamento");
    expect(screen.queryByLabelText("Motivo do banimento")).toBeNull();
    mudar("Contas que compartilharam", "100001 100002"); mudar("Nível da punição", "1");
    fireEvent.click(screen.getByRole("checkbox", { name: "Navegador escondido" }));
    expect(await enviar(f)).toEqual({ modalidade: "compartilhamento", admin_id: "123", invisivel: true, contas: "100001\n100002", observacao: "", nivel: "1" });
  });

  it("toxicidade: a punição de cada jogador não vem escolhida, aceita Ban e respeita o máximo", async () => {
    const f = await abrir();
    aba("Toxicidade");
    expect(marcado("Punição do jogador 1")).toBe("");
    const mais = screen.getByRole("button", { name: "Adicionar jogador" }) as HTMLButtonElement;
    fireEvent.click(mais); fireEvent.click(mais);
    expect(mais.disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Tirar jogador 3" }));
    mudar("Jogador 1", "100001"); mudar("Jogador 2", "100002"); mudar("Punição do jogador 1", "ban");
    mudar("Motivo da punição", "23"); mudar("Link da prova", "https://exemplo.invalid/p"); mudar("Quem denunciou", "100009");
    mudar("O que o jogador disse ou fez", "xingou");
    expect(ver().disabled).toBe(true);                                 // falta a punição do segundo
    mudar("Punição do jogador 2", "1");
    expect(await enviar(f)).toEqual({ modalidade: "toxicidade", admin_id: "123", reportante: "100009", partida: "", motivo_id: "23",
      descricao: "xingou", prova: "https://exemplo.invalid/p", jogadores: [{ conta: "100001", nivel: "ban" }, { conta: "100002", nivel: "1" }],
      motivo_ban: BANS[0] });
  });

  it("alerta: mensagem padrão vai vazia; editada vai com assunto e texto", async () => {
    const f = await abrir();
    aba("Alerta");
    mudar("Tipo de alerta", "padrao"); mudar("Jogadores que recebem", "100001");
    expect(ver().textContent).toBe("Enviar alerta");
    expect(screen.queryByRole("button", { name: "Aplicar punição" })).toBeNull();
    expect(campo("Assunto").value).toBe("Assunto padrão");
    expect(await enviar(f)).toEqual({ modalidade: "alerta", admin_id: "123", alerta: "padrao", assunto: "", texto: "", contas: "100001" });
    mudar("Texto da mensagem", "Outro texto");
    expect(await enviar(f)).toMatchObject({ assunto: "Assunto padrão", texto: "Outro texto" });
  });

  it("mudar um campo apaga a simulação e a resposta atrasada é descartada", async () => {
    let soltar: (v: unknown) => void = () => {};
    let vez = 0;
    await abrir({ "punir/rascunho": (p) => (++vez === 1 ? simulado(p) : new Promise((r) => { soltar = () => r(simulado(p)); })) });
    smurfPreenchido();
    await screen.findByRole("group", { name: "Pedido" });
    mudar("Seu ID de admin", "124");
    expect(simulacao()).toBeNull();
    await waitFor(() => expect(vez).toBe(2));
    mudar(/^Smurfs/, "100004");
    ESPERA.ms = 100000;
    soltar(null);
    await new Promise((r) => setTimeout(r, 20));
    expect(simulacao()).toBeNull();
  });

  it.each<[string, (p: P) => unknown, RegExp]>([
    ["erro do app", erro(400, "principal_e_smurf"), /principal e smurf/],
    ["outra modalidade", (p) => simulado(p, { modalidade: "alerta" }), /Erro de leitura/],
    ["letras que não batem", (p) => simulado(p, { letras: ["A"] }), /Erro de leitura/],
    ["sem contas", (p) => simulado(p, { contas: [], letras: [] }), /Erro de leitura/],
  ])("%s: erro, sem simulação", async (_n, rascunho, frase) => {
    await abrir({ "punir/rascunho": rascunho });
    smurfPreenchido();
    expect((await screen.findByRole("alert")).textContent).toMatch(frase);
    expect(simulacao()).toBeNull();
  });

  it("catálogo que não veio é erro, sem formulário; nada vai para o localStorage", async () => {
    const grava = vi.spyOn(Storage.prototype, "setItem");
    com(falso({ "punir/catalogo": () => ({ modalidades: [] }) }).cliente, <TelaPunir />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Erro de leitura/);
    expect(screen.queryByRole("form")).toBeNull();
    expect(grava).not.toHaveBeenCalled();
  });
});

describe("Punir a partir do par do Smurf", () => {
  const S = ["76561198000000001", "76561198000000002"];
  const conta = (nick: string) => ({ emac: { nick }, falhas: [] });
  const par: Rotas = {
    "smurf/par_estado": () => ({ estado: "pronto", id: 7, steams: S, marca: "marca-1", contas: { A: conta("Um"), B: conta("Dois") } }),
  };
  async function abrirPar() {
    const f = falso(par);
    com(f.cliente, <TelaComparar intervaloMs={5} />);
    fireEvent.click(await screen.findByRole("button", { name: "Punir" }));
    await screen.findByRole("form", { name: "Punir a partir do par" });
    return f;
  }
  const base = { origem: "par", admin_id: "123", marca: "marca-1", principal: "A", smurfs: ["B"], motivo_ban: SMURF };

  it.each<[RegExp, P]>([
    [/punir a principal$/, { ...base, modalidade: "smurf", nivel: "2", principal_inativa: false }],
    [/só observação na principal/, { ...base, modalidade: "smurf", so_observacao: true }],
    [/^Sem punir a principal/, { ...base, modalidade: "smurf_sem_punicao" }],
  ])("%s: vai por letra e pela marca, sem Steam", async (opcao, corpo) => {
    const f = await abrirPar();
    expect(ver().disabled).toBe(true);
    expect(screen.getAllByRole("radio").some((r) => (r as HTMLInputElement).checked)).toBe(false);
    escolherRadio(opcao);
    mudar("Conta principal", "A");
    expect(screen.queryByRole("checkbox", { name: "Smurf A" })).toBeNull();      // a principal não pode ser smurf
    fireEvent.click(screen.getByRole("checkbox", { name: "Smurf B" }));
    const enviado = await enviar(f);
    expect(enviado).toEqual(corpo);
    expect(JSON.stringify(enviado)).not.toContain("7656");
    expect(await screen.findByRole("group", { name: "Pedido" })).toBeTruthy();
    expect(f.agir).not.toHaveBeenCalled();
  });

  it.each<[string, string, string]>([["Não punir (marcar Não)", "nao", "Não (não é smurf)"], ["Marcar Sim no EMAC", "sim", "Sim (é smurf)"]])(
    "%s: confere pela marca e só mostra o que marcaria", async (nome, resposta, rotulo) => {
      const f = falso({ ...par, "punir/rascunho_escrita": (p) => ({ caso: CASO, tipo: "emac.marcar", decisao: "aplicar", letras: ["A"],
        foto: { steam_a: S[0], steam_b: S[1], resposta: p.resposta, rotulo } }) });
      com(f.cliente, <TelaComparar intervaloMs={5} />);
      fireEvent.click(await screen.findByRole("button", { name: "Punir" }));
      fireEvent.click(await screen.findByRole("button", { name: nome }));
      const s = await screen.findByRole("region", { name: "O que vai mudar" });
      expect(s.textContent).toContain(rotulo);
      expect(within(s).queryByRole("button", { name: "Confirmar" })).toBeNull();
      expect(f.chamadas.filter(([n]) => n === "punir/rascunho_escrita").map(([, p]) => p))
        .toEqual([{ acao: "emac", marca: "marca-1", resposta, invisivel: false }]);
      expect(f.agir).not.toHaveBeenCalled();
    });

  it("no par, o modo fantasma salvo vai na simulação e na marcação do EMAC", async () => {
    const f = falso({ ...par, "config_garga/ler": () => salvo(true), "punir/rascunho_escrita": (p) => ({ caso: CASO, tipo: "emac.marcar",
      decisao: "aplicar", letras: ["A"], foto: { steam_a: S[0], steam_b: S[1], resposta: p.resposta, rotulo: "Não" } }) });
    com(f.cliente, <TelaComparar intervaloMs={5} />);
    fireEvent.click(await screen.findByRole("button", { name: "Punir" }));
    await waitFor(() => expect((screen.getByRole("checkbox", { name: "Navegador escondido" }) as HTMLInputElement).checked).toBe(true));
    escolherRadio(/^Sem punir a principal/);
    mudar("Conta principal", "A");
    fireEvent.click(screen.getByRole("checkbox", { name: "Smurf B" }));
    expect((await enviar(f)).invisivel).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Não punir (marcar Não)" }));
    await screen.findByRole("region", { name: "O que vai mudar" });
    expect(f.chamadas.filter(([n]) => n === "punir/rascunho_escrita")[0][1].invisivel).toBe(true);
  });

  it("par que não é da busca do EMAC: diz por quê, sem simulação", async () => {
    const f = falso({ ...par, "punir/rascunho_escrita": erro(409, "sem_par_do_emac") });
    com(f.cliente, <TelaComparar intervaloMs={5} />);
    fireEvent.click(await screen.findByRole("button", { name: "Punir" }));
    fireEvent.click(await screen.findByRole("button", { name: "Não punir (marcar Não)" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/par da busca/);
    expect(screen.queryByRole("region", { name: "O que vai mudar" })).toBeNull();
  });
});
