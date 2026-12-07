import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import App, { lerRota } from "../App";
import { buscarTelas } from "../Busca";
import Pagina, { TELAS } from "../Pagina";
import { ITENS_DO_MENU, ROTAS_ANTIGAS, SECOES, itemAtual } from "../secoes";
import TelaComparar from "../smurf/TelaComparar";
import TelaPares from "../smurf/TelaPares";
import TelaVozes from "../smurf/TelaVozes";
import TelaSemana from "../reports/TelaSemana";
import TelaPartidas from "../partida/TelaPartidas";
import TelaVoz from "../replay/TelaVoz";
import TelaChat from "../replay/TelaChat";
import { TelaArquivos, TelaDemos } from "../ferramentas/Telas";
import { TelaReplay } from "../historico/Telas";
import TelaMeuHistorico from "../historico/MeuHistorico";
import TelaInicio, { ATALHOS } from "../inicio/TelaInicio";
import { TelaAcessos } from "../config/Contas";
import { TelaAparencia, TelaConta, TelaEquipeConfig, TelaLogins, TelaSuporte } from "../config/Telas";
import TelaLimparToxi from "../toxi/TelaLimparToxi";
import TelaDevolverRp from "../toxi/TelaDevolverRp";
import TelaPunir from "../punir/TelaPunir";

const SECOES_ORDEM = ["Início", "ToxiCleaner", "Smurf", "Punir", "Configurações", "Replay GC"];
// o menu lateral na ordem padrão (plano de 07/12)
const LATERAL = ["Início", "ToxiCleaner", "Limpar Toxi", "Punir toxicidade", "Devolver RP", "Por partida", "Por jogador",
  "Replay GC", "Reports por semana", "Demos da semana", "Arquivos antigos",
  "Garga", "Painel de Smurf", "Comparar contas", "Vozes do Smurf", "Punir", "Smurf", "Compartilhamento",
  "Ferramentas", "Alerta", "Partida", "Chat", "Voz", "Histórico", "Configurações"];

beforeEach(() => { window.location.hash = ""; localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const menu = () => screen.getByRole("complementary", { name: "Menu" });
const link = (nome: string) => within(menu()).getByRole("link", { name: nome }) as HTMLAnchorElement;
const lateral = () => [...menu().querySelectorAll("nav li:not(.menu-espaco)")].map((li) => (li.querySelector(":scope > button") ?? li).textContent);
const grupo = (nome: string) => within(menu()).getByRole("button", { name: nome });
const subs = (id: string) => SECOES.find((s) => s.id === id)!.subs.map((x) => x.titulo);
const h2 = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

describe("menu do app único", () => {
  it("a barra lateral segue o plano: Início, os grupos e o rodapé com Histórico e Configurações", () => {
    render(<App />);
    expect(menu().querySelector(".marca")!.textContent).toBe("ToxiCleaner");
    expect(lateral()).toEqual(LATERAL);
    expect([...menu().querySelectorAll("li.menu-grupo")].map((g) => g.textContent)).toEqual(["ToxiCleaner", "Replay GC", "Garga", "Ferramentas"]);
    expect([...menu().querySelectorAll("button.menu-abre")].map((b) => [b.textContent, b.getAttribute("aria-expanded")]))
      .toEqual([["Devolver RP", "false"], ["Punir", "false"]]);                     // começam fechados
    expect(within(menu()).queryByRole("button", { name: "Restaurar padrão" })).toBeNull();
    expect(SECOES.map((s) => s.titulo)).toEqual(SECOES_ORDEM);
  });

  it("cada item do menu abre uma tela que existe, e o endereço guarda só secao/tela", () => {
    for (const m of ITENS_DO_MENU) {
      const sec = SECOES.find((s) => s.id === m.secao)!;
      const sub = sec.subs.find((x) => x.id === (m.sub ?? sec.subs[0].id))!;
      expect(sub, m.titulo).toBeTruthy();
      expect(TELAS[`${m.secao}/${sub.id}`], m.titulo).toBeTruthy();
      if (m.aba) expect(sub.abas!.some((a) => a.id === m.aba), m.titulo).toBe(true);
    }
    render(<App />);
    fireEvent.click(link("Painel de Smurf"));
    expect(window.location.hash).toBe("#/smurf/pares");
    expect(link("Painel de Smurf").getAttribute("aria-current")).toBe("page");
    fireEvent.click(link("Punir toxicidade"));
    expect(window.location.hash).toBe("#/punir/aplicar/toxicidade");
    expect(link("Punir toxicidade").getAttribute("aria-current")).toBe("page");
    expect(grupo("Punir").getAttribute("aria-expanded")).toBe("false");            // não é filho do Punir do Garga
    fireEvent.click(link("Configurações"));
    expect(window.location.hash).toBe("#/config");
    expect(h2()).toContain("Minha conta");
  });

  it("o item fica marcado também nas telas irmãs, e só um de cada vez", () => {
    const quem = (rota: string) => { const [s, x] = rota.split("/"); return itemAtual(s, x)?.titulo; };
    expect(quem("smurf/comparar")).toBe("Comparar contas");
    expect(quem("smurf/vozes")).toBe("Vozes do Smurf");
    expect(quem("replay/arquivos")).toBe("Arquivos antigos");
    expect(quem("replay/partida")).toBe("Partida");
    expect(quem("replay/historico")).toBe("Histórico");
    expect(quem("config/suporte")).toBe("Configurações");
    window.location.hash = "#/punir/aplicar";
    render(<App />);
    expect(menu().querySelectorAll("a[aria-current]")).toHaveLength(0);
    expect(grupo("Punir").getAttribute("aria-expanded")).toBe("true");
  });

  it("Devolver RP e Punir só abrem e fecham, e abrem sozinhos na tela de dentro", () => {
    render(<App />);
    const antes = window.location.hash;
    fireEvent.click(grupo("Punir"));
    expect(grupo("Punir").getAttribute("aria-expanded")).toBe("true");
    expect(window.location.hash).toBe(antes);                                      // não tem tela própria
    fireEvent.click(grupo("Punir"));
    expect(grupo("Punir").getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(link("Por jogador"));
    expect(grupo("Devolver RP").getAttribute("aria-expanded")).toBe("true");
    expect(link("Por jogador").getAttribute("aria-current")).toBe("page");
    fireEvent.click(grupo("Devolver RP"));                                        // dá para fechar mesmo estando dentro
    expect(grupo("Devolver RP").getAttribute("aria-expanded")).toBe("false");
  });

  it("cada grupo tem as telas decididas", () => {
    expect(subs("toxi")).toEqual(["Limpar Toxi", "Devolver RP", "Histórico"]);
    expect(SECOES[1].subs[2].abas!.map((a) => a.titulo)).toEqual(["Registros", "Meu trabalho", "Placar", "Limpezas por dia", "Hoje no Garga"]);
    expect(subs("smurf")).toEqual(["Pares do EMAC", "Comparar contas", "Vozes do Smurf"]);
    expect(subs("punir")).toEqual(["Punição"]);
    expect(subs("replay")).toEqual(["Semana", "Chat", "Voz", "Partida", "Demos da semana", "Arquivos antigos", "Histórico do Replay"]);
    expect(subs("config")).toEqual(["Minha conta", "Logins", "Aparência e menu", "Equipe", "Acessos", "Suporte"]);
  });

  it("o app abre no Limpar Toxi", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "ToxiCleaner" })).toBeTruthy();
    expect(h2()).toContain("Limpar Toxi");
    expect(link("Limpar Toxi").getAttribute("aria-current")).toBe("page");
    fireEvent.click(grupo("Devolver RP"));
    fireEvent.click(link("Por partida"));
    expect(window.location.hash).toBe("#/toxi/rp/partida");
    expect(h2()).toContain("Devolver RP");
    expect(link("Limpar Toxi").getAttribute("aria-current")).toBeNull();
  });

  it("nenhuma tela que já funcionava se perdeu, e cada uma abre pelo endereço", () => {
    expect(new Set(Object.values(TELAS))).toEqual(new Set([TelaInicio, TelaPares, TelaVozes, TelaComparar,
      TelaSemana, TelaPartidas, TelaArquivos, TelaDemos, TelaReplay, TelaMeuHistorico,
      TelaLimparToxi, TelaDevolverRp, TelaPunir, TelaVoz, TelaChat, TelaConta, TelaLogins, TelaAparencia, TelaEquipeConfig, TelaSuporte, TelaAcessos]));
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
    ["meu", "Meu trabalho", "meu"], ["dia", "Hoje no Garga", "dia"], ["placar", "Placar", "placar"],
    ["limpezas", "Limpezas por dia", "limpezas"], ["nao", "Registros", "aba desconhecida cai na primeira"],
  ])("Histórico: a aba %s abre %s (%s)", (aba, titulo) => {
    window.location.hash = `#/toxi/historico/${aba}`;
    render(<App />);
    const abas = screen.getByRole("tablist", { name: "Histórico" });
    expect(within(abas).getByRole("tab", { name: titulo }).getAttribute("aria-selected")).toBe("true");
  });

  it("Meu histórico: trocar de aba muda o endereço", () => {
    window.location.hash = "#/toxi/historico";
    render(<App />);
    fireEvent.click(within(screen.getByRole("tablist", { name: "Histórico" })).getByRole("tab", { name: "Placar" }));
    expect(window.location.hash).toBe("#/toxi/historico/placar");
  });

  it("o Ctrl+K segue abrindo qualquer tela, mesmo as que não estão na barra", () => {
    render(<App />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const campo = screen.getByRole("textbox", { name: "Ir para uma tela" });
    fireEvent.change(campo, { target: { value: "comparar contas" } });
    fireEvent.keyDown(campo, { key: "Enter" });
    expect(window.location.hash).toBe("#/smurf/comparar");
    expect(link("Comparar contas").getAttribute("aria-current")).toBe("page");
  });

  it("cada seção tem título e as abas das telas dela", () => {
    for (const s of SECOES) {
      window.location.hash = `#/${s.id}`;
      const { unmount } = render(<App />);
      expect(screen.getByRole("heading", { level: 1, name: s.titulo })).toBeTruthy();
      if (s.subs.length > 1) {
        const lista = screen.getByRole("navigation", { name: `Telas de ${s.titulo}` });
        expect(within(lista).getAllByRole("button")).toHaveLength(s.subs.filter((x) => !x.grupo).length);
      }
      expect(h2()).toContain(s.subs[0].titulo);
      unmount();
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

  it("escolher uma aba da página mostra a tela e marca o item do menu", () => {
    window.location.hash = "#/replay/chat";
    render(<App />);
    fireEvent.click(within(screen.getByRole("navigation", { name: "Telas de Ferramentas" })).getByRole("button", { name: "Partida" }));
    expect(h2()).toContain("Partida");
    expect(window.location.hash).toBe("#/replay/partida");
    expect(link("Partida").getAttribute("aria-current")).toBe("page");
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

  it("toda tela do menu existe: nada em construção e nada manda ao programa antigo", () => {
    for (const s of SECOES) for (const x of s.subs) expect(TELAS[`${s.id}/${x.id}`], `${s.id}/${x.id}`).toBeTruthy();
    expect(SECOES.some((s) => s.id === "classico")).toBe(false);
  });
});

describe("menu do jeito de cada PC", () => {
  const titulos = () => [...menu().querySelectorAll("li.menu-grupo")].map((g) => g.textContent);
  const de = (nome: string) => link(nome).closest("li")!;
  const arrastar = (a: Element, b: Element) => { fireEvent.dragStart(a); fireEvent.dragOver(b); fireEvent.drop(b); };
  const antes = (x: string, y: string) => lateral().indexOf(x) < lateral().indexOf(y);
  const cabecalho = (nome: string) => within(menu()).getByText(nome, { selector: "li.menu-grupo" });

  it("arrastar item dentro do grupo fica salvo; para outro grupo não vai", () => {
    render(<App />);
    arrastar(de("Punir toxicidade"), de("Limpar Toxi"));
    expect(antes("Punir toxicidade", "Limpar Toxi")).toBe(true);
    const como = lateral();
    arrastar(de("Chat"), de("Limpar Toxi"));
    expect(lateral()).toEqual(como);
    cleanup();
    render(<App />);                                                               // reabrir o app mantém
    expect(antes("Punir toxicidade", "Limpar Toxi")).toBe(true);
  });

  it("arrastar grupo leva os itens junto, e Restaurar padrão volta tudo", () => {
    render(<App />);
    arrastar(cabecalho("Ferramentas"), cabecalho("ToxiCleaner"));
    expect(titulos()).toEqual(["Ferramentas", "ToxiCleaner", "Replay GC", "Garga"]);
    expect(antes("Alerta", "Limpar Toxi")).toBe(true);
    fireEvent.click(within(menu()).getByRole("button", { name: "Restaurar padrão" }));
    expect(lateral()).toEqual(LATERAL);
    cleanup();
    render(<App />);
    expect(lateral()).toEqual(LATERAL);
  });

  it("arrastando: origem esmaecida e linha onde vai cair; ao soltar limpa", () => {
    vi.useFakeTimers();
    render(<App />);
    const li = (n: string) => de(n).closest("li")!;
    fireEvent.dragStart(li("Limpar Toxi"));
    act(() => { vi.runAllTimers(); });
    expect(li("Limpar Toxi").className).toContain("origem");
    fireEvent.dragOver(li("Punir toxicidade"));
    expect(li("Punir toxicidade").className).toContain("cai-depois");
    fireEvent.dragEnd(li("Limpar Toxi"));
    expect(document.querySelector(".origem, .cai-antes, .cai-depois")).toBeNull();
    vi.useRealTimers();
  });

  it("Alt + setas move pelo teclado", () => {
    render(<App />);
    fireEvent.keyDown(link("Limpar Toxi"), { key: "ArrowDown", altKey: true });
    expect(antes("Punir toxicidade", "Limpar Toxi")).toBe(true);
    fireEvent.keyDown(cabecalho("Garga"), { key: "ArrowUp", altKey: true });
    expect(titulos()).toEqual(["ToxiCleaner", "Garga", "Replay GC", "Ferramentas"]);
  });

  it("a estrela põe e tira dos Favoritos, sem tirar o item do grupo", () => {
    render(<App />);
    fireEvent.click(within(menu()).getByRole("button", { name: "Favoritar: Chat" }));
    expect(lateral().slice(0, 3)).toEqual(["Início", "Favoritos", "Chat"]);
    expect(within(menu()).getAllByRole("link", { name: "Chat" })).toHaveLength(2);
    cleanup();
    render(<App />);
    fireEvent.click(within(menu()).getAllByRole("button", { name: "Tirar dos favoritos: Chat" })[0]);
    expect(titulos()).not.toContain("Favoritos");
    expect(lateral()).toEqual(expect.arrayContaining(["Chat"]));
  });

  it("preferência estragada ou antiga não esconde tela nenhuma", () => {
    for (const lixo of ["{", "5", JSON.stringify({ grupos: ["sumiu"], itens: { toxi: ["rp", "naoexiste"] }, favoritos: ["naoexiste", 3] })]) {
      localStorage.setItem("menu.v1", lixo);
      render(<App />);
      expect(lateral().filter((x) => x !== "Restaurar padrão").sort(), lixo).toEqual([...LATERAL].sort());
      cleanup();
    }
  });
});

// todos os endereços que o menu anterior (commit df6432c) abria
const ANTIGAS: [string, string][] = [
  ["#/inicio", "#/inicio"], ["#/inicio/hoje", "#/inicio/hoje"], ["#/inicio/avisos", "#/inicio/avisos"],
  ["#/reports", "#/toxi"], ["#/reports/toxicidade", "#/toxi/toxicidade"], ["#/reports/semana", "#/replay/semana"],
  ["#/reports/caso", "#/replay/semana"], ["#/toxi/revisao", "#/replay/semana"], ["#/toxi/limpeza", "#/toxi/toxicidade"], ["#/partida", "#/replay/partida"], ["#/partida/replay", "#/replay/partida"],
  ["#/smurf/pares", "#/smurf/pares"], ["#/smurf/caso", "#/smurf/comparar"], ["#/smurf/comparar", "#/smurf/comparar"],
  ["#/punir/fila", "#/replay/semana"], ["#/punir/rp", "#/toxi/rp"], ["#/punir/incertas", "#/toxi/toxicidade"],
  ["#/historico", "#/toxi/historico"], ["#/historico/meu", "#/toxi/historico/meu"],
  ["#/historico/equipe", "#/toxi/historico"], ["#/historico/placar", "#/toxi/historico/placar"],
  ["#/historico/limpezas", "#/toxi/historico/limpezas"], ["#/historico/replay", "#/replay/historico"],
  ["#/ferramentas", "#/smurf/comparar"], ["#/ferramentas/scanner", "#/smurf/comparar"], ["#/smurf/scanner", "#/smurf/comparar"],
  ["#/ferramentas/arquivos", "#/replay/arquivos"], ["#/ferramentas/demos", "#/replay/demos"],
  ["#/ferramentas/diagnostico", "#/config/suporte"], ["#/config/garga", "#/config/conta"], ["#/punir/registros", "#/toxi/historico/dia"],
];

describe("endereços antigos", () => {
  it.each(ANTIGAS)("%s vai para %s", (antigo, novo) => {
    window.location.hash = antigo;
    render(<App />);
    const [secao, sub] = novo.slice(2).split("/");
    const s = SECOES.find((x) => x.id === secao)!;
    expect(screen.getByRole("heading", { level: 1, name: s.subs.find((x) => x.id === sub)?.grupo ?? s.titulo })).toBeTruthy();
    expect(h2()).toContain((s.subs.find((x) => x.id === sub) ?? s.subs[0]).titulo);
    expect(window.location.hash).toBe(novo);
  });

  it("mudar o endereço com o app aberto também redireciona", async () => {
    render(<App />);
    window.location.hash = "#/reports/caso";
    fireEvent(window, new HashChangeEvent("hashchange"));
    expect(await screen.findByRole("heading", { level: 2, name: "Semana" })).toBeTruthy();
    expect(window.location.hash).toBe("#/replay/semana");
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
    ["Caso aberto", "replay/semana"], ["Veredito", "replay/semana"], ["Revisão manual", "replay/semana"], ["Caso de smurf", "smurf/comparar"], ["Vozes do Smurf", "smurf/vozes"], ["Devolver RP", "toxi/rp"],
    ["Devolver RP por jogador", "toxi/rp/jogador"], ["RP partida", "toxi/rp/partida"], ["Limpeza", "toxi/toxicidade"], ["Histórico", "toxi/historico"],
    ["Meu trabalho", "toxi/historico/meu"], ["Reports GC", "toxi/historico/meu"], ["Equipe", "config/equipe"],
    ["Placar", "toxi/historico/placar"], ["Limpezas por dia", "toxi/historico/limpezas"], ["Histórico GC", "toxi/historico/limpezas"],
    ["Início", "inicio/painel"], ["Painel de Smurf", "smurf/pares"], ["OSINT", "smurf/comparar"], ["Ferramentas", "smurf/comparar"],
    ["Aplicar punições", "punir/aplicar"], ["Punição", "punir/aplicar"], ["Ações incertas", "toxi/toxicidade"], ["Semana", "replay/semana"], ["Partidas", "replay/partida"],
    ["Mapa 2D", "replay/partida"], ["Voz", "replay/voz"], ["Chat da partida", "replay/chat"], ["Limpar arquivos antigos", "replay/arquivos"], ["Limpar demos", "replay/demos"],
    ["Diagnóstico de voz", "config/suporte"], ["Quadro do time", "replay/historico"], ["Cofre", "config/equipe"],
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
  const NOMES = ["Válidos para conferir", "Pares de smurf na lista", "Ações incertas"];
  const pend = (id: number) => ({ id, tipo: "toxi.punir", numero: "9100001", letras: ["A"], desde: "01/01 10:00" });
  const bom: Rotas = {
    "toxicidade_dia/fila": () => ({ casos: [1, 2, 3].map((n) => (
      { caso: `c_${"A".repeat(15)}${n}`, numero: `910000${n}`, data: "20/11/2026", estado: "ok", letras: ["A"], etiqueta: "x" })) }),
    "smurf/pares_estado": () => ({ estado: "pronto", pares: [{}, {}] }),
    "acoes_pendentes/lista": () => ({ pendentes: [pend(1)] }),
  };

  it("tem atalho para as tarefas do dia e para o Replay, e cada um abre uma tela que existe", () => {
    const { c } = cliente(bom);
    const atalhos = ATALHOS.flatMap((g) => g.itens);
    expect(atalhos.map((a) => a.titulo)).toEqual(["Limpar Toxi", "Devolver RP", "Smurf", "Punir",
      "Reports da semana", "Partidas", "Meu histórico"]);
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
