import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import App, { lerRota } from "../App";
import { buscarTelas } from "../Busca";
import Pagina, { TELAS } from "../Pagina";
import { ROTAS_ANTIGAS, SECOES } from "../secoes";
import TelaComparar from "../smurf/TelaComparar";
import TelaPares from "../smurf/TelaPares";
import TelaVozes from "../smurf/TelaVozes";
import TelaSemana from "../reports/TelaSemana";
import TelaIncertas from "../punir/TelaIncertas";
import TelaPartidas from "../partida/TelaPartidas";
import TelaVoz from "../replay/TelaVoz";
import TelaChat from "../replay/TelaChat";
import { TelaArquivos, TelaDemos, TelaDiagnostico } from "../ferramentas/Telas";
import TelaScanner from "../ferramentas/TelaScanner";
import { TelaReplay } from "../historico/Telas";
import TelaMeuHistorico from "../historico/MeuHistorico";
import TelaInicio, { ATALHOS } from "../inicio/TelaInicio";
import TelaToxi from "../config/TelaToxi";
import TelaGarga from "../config/TelaGarga";
import TelaRegistros from "../punir/TelaRegistros";
import TelaLimparToxi from "../toxi/TelaLimparToxi";
import TelaDevolverRp from "../toxi/TelaDevolverRp";
import TelaFila from "../punir/TelaFila";
import TelaPunir from "../punir/TelaPunir";

const ORDEM = ["Início", "ToxiCleaner", "Smurf", "Punir", "Replay GC", "Configurações", "Clássico"];

beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const menu = () => screen.getByRole("complementary", { name: "Menu" });
const link = (nome: string) => menu().querySelector<HTMLAnchorElement>(`a[href="#/${SECOES.find((s) => s.titulo === nome)!.id}"]`)!;
const subs = (id: string) => SECOES.find((s) => s.id === id)!.subs.map((x) => x.titulo);
const h2 = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

describe("menu do app único", () => {
  it("tem as seções na ordem do uso, com Configurações e Clássico no rodapé", () => {
    render(<App />);
    const itens = [...menu().querySelectorAll("nav > ul > li > a")].map((a) => a.textContent);
    expect(itens).toEqual(ORDEM);
    expect(SECOES.map((s) => s.titulo)).toEqual(ORDEM);
    expect([...menu().querySelectorAll("ul.menu-rodape > li > a")].map((a) => a.textContent)).toEqual(["Configurações", "Clássico"]);
  });

  it("cada grupo tem as telas decididas", () => {
    expect(subs("toxi")).toEqual(["Limpar Toxi", "Devolver RP", "Meu histórico"]);
    expect(SECOES[1].subs[2].abas!.map((a) => a.titulo)).toEqual(["Meu trabalho", "Equipe", "Punições do Garga", "Placar", "Limpezas por dia"]);
    expect(subs("smurf")).toEqual(["Comparar contas", "Scanner", "Vozes do Smurf", "Pares do EMAC"]);
    expect(subs("punir")).toEqual(["Punição", "Fila", "Ações incertas", "Registros"]);
    expect(subs("replay")).toEqual(["Semana", "Partida", "Voz", "Chat", "Arquivos antigos", "Demos da semana", "Diagnóstico de voz", "Histórico do Replay"]);
  });

  it("o app abre no ToxiCleaner, com as telas dele direto no menu", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "ToxiCleaner" })).toBeTruthy();
    expect(h2()).toContain("Limpar Toxi");
    const atalhos = within(menu()).getByRole("list", { name: "Atalhos de ToxiCleaner" });
    expect(within(atalhos).getAllByRole("link").map((a) => a.textContent)).toEqual(subs("toxi"));
    fireEvent.click(within(atalhos).getByRole("link", { name: "Devolver RP" }));
    expect(window.location.hash).toBe("#/toxi/rp");
    expect(h2()).toContain("Devolver RP");
    expect(within(atalhos).getByRole("link", { name: "Devolver RP" }).getAttribute("aria-current")).toBe("true");
  });

  it("o destaque do menu não usa a classe .destaque das faixas de aviso (ela é flex e deitava os atalhos)", () => {
    render(<App />);
    expect(link("ToxiCleaner").closest("li")!.classList.contains("menu-destaque")).toBe(true);
    expect(menu().querySelector(".destaque")).toBeNull();
  });

  it("Replay GC e o rodapé ficam apagados", () => {
    render(<App />);
    expect(ORDEM.filter((n) => link(n).closest("li")!.classList.contains("discreto"))).toEqual(["Replay GC", "Configurações", "Clássico"]);
  });

  it("nenhuma tela que já funcionava se perdeu, e cada uma abre pelo endereço", () => {
    expect(new Set(Object.values(TELAS))).toEqual(new Set([TelaInicio, TelaPares, TelaVozes, TelaComparar, TelaScanner,
      TelaIncertas, TelaSemana, TelaPartidas, TelaArquivos, TelaDemos, TelaDiagnostico, TelaReplay, TelaMeuHistorico,
      TelaLimparToxi, TelaDevolverRp, TelaFila, TelaPunir, TelaVoz, TelaChat, TelaToxi, TelaGarga, TelaRegistros]));
    for (const chave of Object.keys(TELAS)) {
      const [s, x] = chave.split("/");
      const sec = SECOES.find((y) => y.id === s)!;
      expect(sec?.subs.some((y) => y.id === x), chave).toBe(true);
      expect(lerRota(`#/${chave}`)).toEqual({ secao: s, sub: x });
      window.location.hash = `#/${chave}`;
      render(<App />);
      expect(screen.getByRole("main").querySelector("section.pagina.larga"), chave).toBeTruthy();   // tela pronta, não o mapa
      cleanup();
    }
  });

  it.each<[string, string, string]>([
    ["meu", "Meu trabalho", "meu"], ["equipe", "Equipe", "equipe"], ["placar", "Placar", "placar"],
    ["limpezas", "Limpezas por dia", "limpezas"], ["nao", "Meu trabalho", "aba desconhecida cai na primeira"],
  ])("Meu histórico: a aba %s abre %s (%s)", (aba, titulo) => {
    window.location.hash = `#/toxi/historico/${aba}`;
    render(<App />);
    const abas = screen.getByRole("tablist", { name: "Meu histórico" });
    expect(within(abas).getByRole("tab", { name: titulo }).getAttribute("aria-selected")).toBe("true");
  });

  it("Meu histórico: trocar de aba muda o endereço", () => {
    window.location.hash = "#/toxi/historico";
    render(<App />);
    fireEvent.click(within(screen.getByRole("tablist", { name: "Meu histórico" })).getByRole("tab", { name: "Placar" }));
    expect(window.location.hash).toBe("#/toxi/historico/placar");
  });

  it("clicar numa seção abre a página dela e marca o item atual", () => {
    render(<App />);
    fireEvent.click(link("Smurf"));
    expect(screen.getByRole("heading", { level: 1, name: "Smurf" })).toBeTruthy();
    expect(link("Smurf").getAttribute("aria-current")).toBe("page");
    expect(window.location.hash).toBe("#/smurf");
  });

  it("cada seção tem título e as telas dela", () => {
    render(<App />);
    for (const s of SECOES) {
      fireEvent.click(link(s.titulo));
      expect(screen.getByRole("heading", { level: 1, name: s.titulo })).toBeTruthy();
      if (s.subs.length > 1) {
        const lista = screen.getByRole("navigation", { name: `Telas de ${s.titulo}` });
        expect(within(lista).getAllByRole("button")).toHaveLength(s.subs.length);
      }
      expect(h2()).toContain(s.subs[0].titulo);
    }
  });

  it("nenhuma tela mostra etiqueta de desenvolvimento (passo da migração ou Só leitura)", () => {
    const etiqueta = /passo \d|só leitura/i;
    for (const s of SECOES) {
      for (const x of s.subs) {
        const { container, unmount } = render(<Pagina secao={s} sub={x} aoEscolher={() => {}} />);
        const onde = `${s.id}/${x.id}`;
        expect(container.querySelector(".pagina-topo .selo"), onde).toBeNull();
        // tela pronta: o topo; em construção e Clássico: a página inteira (lista e detalhe)
        const parte = TELAS[onde] ? container.querySelector(".pagina-topo")! : container;
        expect(parte.textContent, onde).not.toMatch(etiqueta);
        if (!TELAS[onde]) expect(container.querySelector(".selo, .item-passo"), onde).toBeNull();
        unmount();
      }
    }
  });

  it("escolher uma tela na lista mostra o detalhe dela", () => {
    render(<App />);
    fireEvent.click(link("Replay GC"));
    fireEvent.click(screen.getByRole("button", { name: /Partida/ }));
    expect(h2()).toContain("Partida");
    expect(window.location.hash).toBe("#/replay/partida");
  });

  it("rota desconhecida ou com dado estranho cai no ToxiCleaner", () => {
    expect(lerRota("#/smurf/pares")).toEqual({ secao: "smurf", sub: "pares" });
    for (const h of ["", "#/naoexiste", "#/smurf/76561198000000001", "#k=abc", "#/smurf/../x", "#/constructor"]) {
      expect(lerRota(h)).toEqual({ secao: "toxi" });
    }
  });

  it("nenhuma tela do ToxiCleaner nem do Punir está em construção", () => {
    for (const s of SECOES.filter((x) => x.id === "toxi" || x.id === "punir")) {
      for (const x of s.subs) expect(TELAS[`${s.id}/${x.id}`], `${s.id}/${x.id}`).toBeTruthy();
    }
  });

  it("as telas por construir não têm botão de ação", () => {
    window.location.hash = "#/config/logins";
    render(<App />);
    const pagina = screen.getByRole("main");
    expect(within(pagina).getByText(/ainda está sendo construída/)).toBeTruthy();
    expect(within(pagina).getAllByRole("button")).toHaveLength(subs("config").length);     // só a lista de telas
  });
});

// todos os endereços que o menu anterior (commit df6432c) abria
const ANTIGAS: [string, string][] = [
  ["#/inicio", "#/inicio"], ["#/inicio/hoje", "#/inicio/hoje"], ["#/inicio/avisos", "#/inicio/avisos"],
  ["#/reports", "#/toxi"], ["#/reports/toxicidade", "#/toxi/toxicidade"], ["#/reports/semana", "#/replay/semana"],
  ["#/reports/caso", "#/punir/fila"], ["#/toxi/revisao", "#/punir/fila"], ["#/toxi/limpeza", "#/toxi/toxicidade"], ["#/partida", "#/replay/partida"], ["#/partida/replay", "#/replay/partida"],
  ["#/smurf/pares", "#/smurf/pares"], ["#/smurf/caso", "#/smurf/comparar"], ["#/smurf/comparar", "#/smurf/comparar"],
  ["#/punir/fila", "#/punir/fila"], ["#/punir/rp", "#/toxi/rp"], ["#/punir/incertas", "#/punir/incertas"],
  ["#/historico", "#/toxi/historico"], ["#/historico/meu", "#/toxi/historico/meu"],
  ["#/historico/equipe", "#/toxi/historico/equipe"], ["#/historico/placar", "#/toxi/historico/placar"],
  ["#/historico/limpezas", "#/toxi/historico/limpezas"], ["#/historico/replay", "#/replay/historico"],
  ["#/ferramentas", "#/smurf/scanner"], ["#/ferramentas/scanner", "#/smurf/scanner"],
  ["#/ferramentas/arquivos", "#/replay/arquivos"], ["#/ferramentas/demos", "#/replay/demos"],
  ["#/ferramentas/diagnostico", "#/replay/diagnostico"], ["#/config/equipe", "#/config/equipe"], ["#/classico/replay", "#/classico/replay"],
];

describe("endereços antigos", () => {
  it.each(ANTIGAS)("%s vai para %s", (antigo, novo) => {
    window.location.hash = antigo;
    render(<App />);
    const [secao, sub] = novo.slice(2).split("/");
    const s = SECOES.find((x) => x.id === secao)!;
    expect(screen.getByRole("heading", { level: 1, name: s.titulo })).toBeTruthy();
    expect(h2()).toContain((s.subs.find((x) => x.id === sub) ?? s.subs[0]).titulo);
    expect(window.location.hash).toBe(novo);
  });

  it("mudar o endereço com o app aberto também redireciona", async () => {
    render(<App />);
    window.location.hash = "#/reports/caso";
    fireEvent(window, new HashChangeEvent("hashchange"));
    expect(await screen.findByRole("heading", { level: 2, name: "Fila" })).toBeTruthy();
    expect(window.location.hash).toBe("#/punir/fila");
  });

  it("todo destino de redirecionamento existe", () => {
    for (const destino of Object.values(ROTAS_ANTIGAS)) {
      const [s, x, a] = destino.split("/");
      const sec = SECOES.find((y) => y.id === s)!;
      expect(sec, destino).toBeTruthy();
      if (x) expect(sec.subs.find((y) => y.id === x), destino).toBeTruthy();
      if (a) expect(sec.subs.find((y) => y.id === x)!.abas!.some((y) => y.id === a), destino).toBe(true);
    }
  });

  it("a chave de abertura (#k=) não é mexida pelo redirecionamento", () => {
    window.location.hash = "#k=abc";
    const troca = vi.spyOn(window.history, "replaceState");
    render(<App />);
    expect(troca).not.toHaveBeenCalled();
    expect(window.location.hash).toBe("#k=abc");
  });
});

describe("o Ctrl+K acha pelos nomes antigos", () => {
  const primeiro = (q: string) => { const r = buscarTelas(q)[0]; return r && [r.secao.id, r.sub.id, r.aba?.id].filter(Boolean).join("/"); };

  it.each<[string, string]>([
    ["Limpar Toxi", "toxi/toxicidade"], ["Toxicidade do dia", "toxi/toxicidade"], ["Reports", "toxi/toxicidade"],
    ["Caso aberto", "punir/fila"], ["Veredito", "punir/fila"], ["Revisão manual", "punir/fila"], ["Caso de smurf", "smurf/comparar"], ["Vozes do Smurf", "smurf/vozes"], ["Devolver RP", "toxi/rp"],
    ["Devolver RP por jogador", "toxi/rp/jogador"], ["RP partida", "toxi/rp/partida"], ["Limpeza", "toxi/toxicidade"], ["Histórico", "toxi/historico"],
    ["Meu trabalho", "toxi/historico/meu"], ["Reports GC", "toxi/historico/meu"], ["Equipe", "toxi/historico/equipe"],
    ["Placar", "toxi/historico/placar"], ["Limpezas por dia", "toxi/historico/limpezas"], ["Histórico GC", "toxi/historico/limpezas"],
    ["Início", "inicio/painel"], ["Painel de Smurf", "smurf/pares"], ["OSINT", "smurf/scanner"], ["Ferramentas", "smurf/scanner"],
    ["Aplicar punições", "punir/aplicar"], ["Punição", "punir/aplicar"], ["Ações incertas", "punir/incertas"], ["Semana", "replay/semana"], ["Partidas", "replay/partida"],
    ["Mapa 2D", "replay/partida"], ["Voz", "replay/voz"], ["Chat da partida", "replay/chat"], ["Limpar arquivos antigos", "replay/arquivos"], ["Limpar demos", "replay/demos"],
    ["Diagnóstico de voz", "replay/diagnostico"], ["Quadro do time", "replay/historico"], ["Cofre", "config/equipe"],
  ])("%s leva a %s", (q, destino) => { expect(primeiro(q)).toBe(destino); });

  it("o nome antigo de uma aba leva à aba", () => {
    render(<App />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "placar" } });
    fireEvent.keyDown(campo, { key: "Enter" });
    expect(window.location.hash).toBe("#/toxi/historico/placar");
  });
});

describe("Início: contagens", () => {
  type Rotas = Record<string, () => unknown>;
  const cliente = (rotas: Rotas) => {
    const chamadas: string[] = [];
    const c = {
      abrirSessao: async () => true, temSessao: () => true, sair: () => {},
      ler: vi.fn(async (rota: string) => {
        chamadas.push(rota);
        const f = rotas[rota.replace("/api/", "")];
        if (!f) throw new ErroApi(404, "nao_encontrado");
        return f();
      }),
      agir: vi.fn(),
    } as unknown as ClienteApi;
    window.location.hash = "#/inicio";
    render(<App cliente={c} />);
    return { c, chamadas };
  };
  const cartao = (nome: string) => screen.getByRole("link", { name: nome });
  const NOMES = ["Reports em revisão manual", "Pares de smurf na lista", "Ações incertas"];
  const pend = (id: number) => ({ id, tipo: "toxi.punir", numero: "9100001", letras: ["A"], desde: "01/01 10:00" });
  const bom: Rotas = {
    "toxicidade_dia/fila": () => ({ casos: [1, 2, 3].map((n) => (
      { caso: `c_${"A".repeat(15)}${n}`, numero: `910000${n}`, data: "20/11/2026", estado: "ok", letras: ["A"] })) }),
    "smurf/pares_estado": () => ({ estado: "pronto", pares: [{}, {}] }),
    "acoes_pendentes/lista": () => ({ pendentes: [pend(1)] }),
  };

  it("tem atalho para as tarefas do dia e para o Replay, e cada um abre uma tela que existe", () => {
    const { c } = cliente(bom);
    const atalhos = ATALHOS.flatMap((g) => g.itens);
    expect(atalhos.map((a) => a.titulo)).toEqual(["Limpar Toxi", "Devolver RP", "Smurf", "Punir",
      "Reports da semana", "Partidas", "Scanner", "Meu histórico"]);
    for (const g of ATALHOS) {
      const links = within(within(screen.getByRole("main")).getByRole("navigation", { name: g.grupo })).getAllByRole("link");
      expect(links.map((l) => l.getAttribute("href"))).toEqual(g.itens.map((a) => a.href));
    }
    for (const a of atalhos) {
      const rota = lerRota(a.href);
      expect(TELAS[`${rota.secao}/${rota.sub}`], a.titulo).toBeTruthy();
      expect(ROTAS_ANTIGAS[`${rota.secao}/${rota.sub}`], a.titulo).toBeUndefined();
    }
    expect(c.agir).not.toHaveBeenCalled();
  });

  it("clicar num atalho abre a tela", async () => {
    cliente(bom);
    const grupo = within(screen.getByRole("main")).getByRole("navigation", { name: "Trabalho do dia" });
    window.location.hash = within(grupo).getByRole("link", { name: /Devolver RP/ }).getAttribute("href")!;
    fireEvent(window, new HashChangeEvent("hashchange"));
    expect(await screen.findByRole("heading", { level: 2, name: "Devolver RP" })).toBeTruthy();
  });

  it("mostra os três números, só com leituras", async () => {
    const { c, chamadas } = cliente(bom);
    for (const [n, v] of [[NOMES[0], "3"], [NOMES[1], "2"], [NOMES[2], "1"]]) {
      expect(await within(cartao(n)).findByText(v)).toBeTruthy();
    }
    expect([...chamadas].sort()).toEqual(["/api/acoes_pendentes/lista", "/api/smurf/pares_estado", "/api/toxicidade_dia/fila"]);
    expect(c.agir).not.toHaveBeenCalled();
  });

  it("zero lido é zero", async () => {
    cliente({ ...bom, "acoes_pendentes/lista": () => ({ pendentes: [] }) });
    expect(await within(cartao(NOMES[2])).findByText("0")).toBeTruthy();
  });

  it.each<[string, Rotas]>([
    ["rota que falta", {}],
    ["erro do servidor", Object.fromEntries(Object.keys(bom).map((k) => [k, () => { throw new ErroApi(503, "nao_consegui_ler"); }]))],
    ["resposta estranha", Object.fromEntries(Object.keys(bom).map((k) => [k, () => ({})]))],
    ["sem busca de pares", { "smurf/pares_estado": () => ({ estado: "parado", pares: [] }),
      "toxicidade_dia/fila": () => ({ casos: null }), "acoes_pendentes/lista": () => ({ pendentes: [{}] }) }],
    ["busca em andamento ou com erro", { "smurf/pares_estado": () => ({ estado: "buscando", pares: [] }) }],
  ])("%s: diz que não conseguiu ler e nunca mostra zero", async (_n, rotas) => {
    cliente(rotas);
    for (const n of NOMES) {
      expect(await within(cartao(n)).findByText("Não consegui ler")).toBeTruthy();
      expect(cartao(n).querySelector("b")).toBeNull();
    }
  });

  it("sem o app, não inventa número", async () => {
    window.location.hash = "#/inicio";
    render(<App />);
    for (const n of NOMES) expect(await within(cartao(n)).findByText("Não consegui ler")).toBeTruthy();
  });
});
