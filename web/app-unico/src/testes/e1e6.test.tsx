import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import { AbrirDrive } from "../replay/Abrir";
import { lerMomentos } from "../replay/MarcarProva";
import PunirDali from "../replay/PunirDali";
import Quadro, { arrumar } from "../replay/Quadro";
import TelaChat from "../replay/TelaChat";
import TelaVoz from "../replay/TelaVoz";
import type { Jogador, Vereditos } from "../reports/dados";

// E1 e E6: telas novas. Servidor falso no formato de CONTRATO_E1_E6.md. Só dados inventados.
type P = Record<string, unknown>;
const CASO = "c_" + "a".repeat(24);
const REF = "abcdefabcdef";
const LINK = "https://drive.google.com/file/d/abcdefghij/view";
const previa = (foto: P) => ({ ok: true, caso: CASO, tipo: "replay.drive", decisao: "executar", letras: ["A"], foto });

function abrir(el: JSX.Element, rotas: Record<string, (p: P) => unknown>) {
  const chamadas: [string, P][] = [];
  const agir = vi.fn();
  const cliente = {
    abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir,
    ler: vi.fn(async (rota: string, params: P = {}) => {
      const nome = rota.replace("/api/", "");
      chamadas.push([nome, params]);
      if (nome === "replay/preparar_tudo") return { ok: true, voz: "pronta", chat: "lido" };
      if (nome === "replay/estado") return { ok: true, pausada: false, atual: null, fila: [], feitas: [], prontas: {} };
      if (!rotas[nome]) throw new ErroApi(404, "nao_encontrado");
      return rotas[nome](params);
    }),
  } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}>{el}</ClienteContexto.Provider>);
  const pedidos = (nome: string) => chamadas.filter(([n]) => n === nome).map(([, p]) => p);
  return { chamadas, pedidos, agir };
}
const botao = (nome: string | RegExp) => screen.getByRole("button", { name: nome }) as HTMLButtonElement;
const mudar = (nome: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(nome), { target: { value } });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

async function semAcao(f: { agir: ReturnType<typeof vi.fn>; chamadas: [string, P][] }, regiao: string) {
  const r = await screen.findByRole("region", { name: regiao });
  expect(within(r).queryByRole("button", { name: "Confirmar" })).toBeNull();
  expect(f.agir).not.toHaveBeenCalled();
  expect(f.chamadas.some(([n]) => n === "acao/confirmar")).toBe(false);
  return r;
}

describe("Nome no quadro do time", () => {
  it("só lê quando aberto; publicar manda o texto arrumado e fica só na prévia", async () => {
    const f = abrir(<Quadro />, {
      "replay/quadro": () => ({ ok: true, nome: "", nick: "", conectado: true }),
      "replay/rascunho": (p) => previa({ nome: p.nome, nick: p.nick }),
    });
    expect(f.chamadas).toEqual([]);
    fireEvent.click(botao("Nome no quadro do time"));
    await screen.findByText(/ainda não definiu/);
    expect(screen.queryByRole("button", { name: "Publicar meu nome" })).toBeNull();
    mudar("Seu nome", "  Pessoa   Falsa ");
    mudar("Seu nick", "Nick");
    fireEvent.click(botao("Publicar meu nome"));
    expect((await semAcao(f, "Prévia: Publicar meu nome")).textContent).toContain("Pessoa Falsa");
    expect(f.pedidos("replay/rascunho")).toEqual([{ acao: "nome", nome: "Pessoa Falsa", nick: "Nick" }]);
    mudar("Seu nick", "Outro");
    expect(screen.queryByRole("region", { name: "Prévia: Publicar meu nome" })).toBeNull();
    expect(arrumar("a".repeat(50))).toHaveLength(40);
  });

  it("resposta estranha vira erro", async () => {
    abrir(<Quadro />, { "replay/quadro": () => ({ ok: true }) });
    fireEvent.click(botao("Nome no quadro do time"));
    expect((await screen.findByRole("alert")).textContent).toBeTruthy();
    expect(screen.queryByLabelText("Seu nome")).toBeNull();
  });
});

describe("Abrir a prova no Drive", () => {
  it("só existe com link do Drive e não manda o endereço", async () => {
    const alvo = { semana: "Semana 16", jogador: "111", partida: "9000001" };
    abrir(<AbrirDrive {...alvo} provas={["https://exemplo.invalid/x", "https://drive.google.com.exemplo.invalid/x"]} />, {});
    expect(screen.queryByRole("button")).toBeNull();
    cleanup();
    const f = abrir(<AbrirDrive {...alvo} provas={[LINK]} />, { "replay/abrir_drive": () => ({ ok: true }) });
    fireEvent.click(botao("Abrir a prova no Drive"));
    await waitFor(() => expect(f.pedidos("replay/abrir_drive")).toEqual([alvo]));
  });
});

const partida = (id: string, quem: string) => ({ id, reports: [{ por: `R${quem}`, id_reporter: quem, motivo: "x", round: "1", hora: "10:00" }] });
const JOGADOR = { id_gc: "111", nick: "Fulano", banido: false, partidas: [partida("9000001", "501"), partida("9000002", "502")] } as unknown as Jogador;
const VEREDITOS = {
  semana: "Semana 16", finais: [],
  vereditos: [{ id_gc: "111", partida: "9000001", decisao: "Cartão 1", texto: "Voice: frase", provas: [LINK], quando: "01/01" }],
  rascunhos: [{ id_gc: "222", partida: "9000002", nome: "Outro", texto: "de outro", provas: ["https://drive.google.com/file/d/deoutro0000/view"] }],
} as unknown as Vereditos;
const catalogo = {
  modalidades: [], niveis: [{ valor: "1", rotulo: "1 (3 dias)" }], nivel_ban: "ban", nivel_padrao: "1",
  motivos: [{ valor: "23", rotulo: "Voz" }], alertas: [], admin_id: "7", max_contas: 12,
  motivos_ban: [{ valor: "Comportamento Tóxico", rotulo: "Comportamento Tóxico" }, { valor: "Outro motivo", rotulo: "Outro motivo" }],
  motivo_ban_padrao: { toxicidade: "Comportamento Tóxico" },
};

describe("Punir a partir da semana", () => {
  it("preenche pelo report, não escolhe punição nem motivo e só simula", async () => {
    const f = abrir(<PunirDali jogador={JOGADOR} vereditos={VEREDITOS} />, {
      "punir/catalogo": () => catalogo,
      "punir/rascunho": () => ({ caso: CASO, modalidade: "toxicidade", decisao: "aplicar", letras: ["A"],
        contas: [{ letra: "A", papel: "jogador", entrada: "111", acao: "Cartão 1" }], textos: {}, avisos: [] }),
    });
    expect(f.chamadas).toEqual([]);
    fireEvent.click(botao("Punir este jogador"));
    await screen.findByRole("form", { name: "Punir a partir da semana" });
    expect((screen.getByLabelText("Punição") as HTMLSelectElement).value).toBe("");
    expect((screen.getByLabelText("Motivo") as HTMLSelectElement).value).toBe("");
    expect(botao("Ver o que vai acontecer").disabled).toBe(true);
    mudar("Punição", "1");
    mudar("Motivo", "23");
    fireEvent.click(botao("Ver o que vai acontecer"));
    await screen.findByRole("region", { name: "O que vai acontecer" });
    expect(f.pedidos("punir/rascunho")).toEqual([{ modalidade: "toxicidade", admin_id: "7", reportante: "501", partida: "9000001",
      motivo_id: "23", descricao: "Voice: frase", prova: LINK, jogadores: [{ conta: "111", nivel: "1" }] }]);
    expect(screen.queryByRole("button", { name: /Confirmar e punir/ })).toBeNull();       // só depois do Preparar
    expect(screen.queryByRole("button", { name: "Confirmar e punir" })).toBeNull();
    expect(f.agir).not.toHaveBeenCalled();
    // outra partida: nada da anterior, nem o texto e a prova de outro jogador
    mudar("Partida", "9000002");
    expect(screen.queryByRole("region", { name: "O que vai acontecer" })).toBeNull();
    expect((screen.getByLabelText("Link da prova") as HTMLInputElement).value).toBe("");
    expect((screen.getByLabelText("O que o jogador disse ou fez") as HTMLTextAreaElement).value).toBe("");
    expect((screen.getByLabelText("Punição") as HTMLSelectElement).value).toBe("");
    expect((screen.getByLabelText("Quem denunciou") as HTMLSelectElement).value).toBe("502");
  });

  it("ban leva o motivo, com o padrão da toxicidade; sem ban o campo não vai", async () => {
    const f = abrir(<PunirDali jogador={JOGADOR} vereditos={VEREDITOS} />, {
      "punir/catalogo": () => catalogo,
      "punir/rascunho": (p) => ({ caso: CASO, modalidade: "toxicidade", decisao: "aplicar", letras: ["A"],
        contas: [{ letra: "A", papel: "jogador", entrada: "111", acao: "Ban" }],
        textos: p.motivo_ban ? { motivo_ban: p.motivo_ban } : {}, avisos: [] }),
    });
    fireEvent.click(botao("Punir este jogador"));
    await screen.findByRole("form", { name: "Punir a partir da semana" });
    expect(screen.queryByLabelText("Motivo do banimento")).toBeNull();
    mudar("Punição", "ban");
    expect(screen.queryByLabelText("Motivo")).toBeNull();   // só ban: sem motivo de cartão
    expect((screen.getByLabelText("Motivo do banimento") as HTMLSelectElement).value).toBe("Comportamento Tóxico");
    mudar("Motivo do banimento", "Outro motivo");
    fireEvent.click(botao("Ver o que vai acontecer"));
    await screen.findByRole("region", { name: "O que vai acontecer" });
    mudar("Punição", "1");
    mudar("Motivo", "23");
    expect(screen.queryByLabelText("Motivo do banimento")).toBeNull();
    fireEvent.click(botao("Ver o que vai acontecer"));
    await screen.findByRole("region", { name: "O que vai acontecer" });
    expect(f.pedidos("punir/rascunho").map((p) => p.motivo_ban)).toEqual(["Outro motivo", undefined]);
    expect("motivo_ban" in f.pedidos("punir/rascunho")[1]).toBe(false);
  });

  it("sem a lista de motivos não dá para pedir ban", async () => {
    abrir(<PunirDali jogador={JOGADOR} vereditos={VEREDITOS} />, { "punir/catalogo": () => ({ ...catalogo, motivos_ban: [], motivo_ban_padrao: {} }) });
    fireEvent.click(botao("Punir este jogador"));
    await screen.findByRole("form", { name: "Punir a partir da semana" });
    mudar("Punição", "ban");
    expect(screen.getByRole("alert").textContent).toMatch(/não dá para pedir um ban/);
    expect(botao("Ver o que vai acontecer").disabled).toBe(true);
  });

  it("jogador banido não tem o botão", () => {
    abrir(<PunirDali jogador={{ ...JOGADOR, banido: true }} vereditos={VEREDITOS} />, {});
    expect(screen.queryByRole("button")).toBeNull();
  });
});

const chat = {
  ok: true, estado: "lido", quando: "01/01", times: [{ nome: "A" }], log: [],
  mensagens: [{ i: 0, hora: "10:00", nome: "Fulano", texto: "minha", time: 0, reportado: true, comando: false },
    { i: 1, hora: "10:01", nome: "Outro", texto: "alheia", time: 0, reportado: false, comando: false }],
};
const vozes = {
  "replay/vozes": () => ({ ok: true, vozes: [] }),
  "replay/arquivos": () => ({ ok: true, arquivos: [] }),
  "replay/voz_partida": () => ({ ok: true, partida: "9000001", jogadores: [
    { ref: REF, nome: "Fulano", id_gc: "111", tem_audio: false, frases: [{ i: 0, ini: 1, fim: 2, texto: "frase" }] }] }),
  "replay/chat_partida": () => chat,
};

describe("Marcar a prova (voz, chat e momentos)", () => {
  it("lê os momentos", () => {
    expect(lerMomentos("00:05\n12:30\n")).toEqual([5, 750]);
    for (const ruim of ["", "5", "1:75", "a:10", Array(51).fill("1:00").join("\n")]) expect(lerMomentos(ruim), ruim).toBeNull();
  });

  it("junta as frases com as mensagens só do jogador, salva momentos e o Drive é só prévia", async () => {
    const f = abrir(<TelaVoz />, {
      ...vozes,
      "replay/prova_partida": () => ({ ok: true, titulo: "Fulano - 9000001", texto: "Voice: frase - Chat: minha", faltando: 0, erro: null }),
      "replay/prova_momentos": () => ({ ok: true, salvos: 1 }),
      "replay/rascunho": () => previa({ partida: "9000001", nome: "Fulano", pasta: "Provas Replay GC" }),
    });
    mudar("Partida", "9000001");
    fireEvent.click(botao("Abrir"));
    fireEvent.click(await screen.findByRole("option", { name: /Fulano/ }));
    expect(f.pedidos("replay/chat_partida")).toEqual([]);
    fireEvent.click(within(screen.getByRole("list", { name: "Frases" })).getByRole("checkbox"));
    const detalhes = screen.getByText("Voz e chat na mesma prova, e momentos do áudio").closest("details")!;
    detalhes.open = true;                                       // abrir já lê as mensagens
    fireEvent(detalhes, new Event("toggle"));
    const lista = await screen.findByRole("list", { name: "Mensagens do jogador" });
    expect(lista.textContent).toContain("minha");
    expect(lista.textContent).not.toContain("alheia");
    fireEvent.click(within(lista).getByRole("checkbox"));
    fireEvent.click(botao("Juntar voz e chat (1 de voz, 1 de chat)"));
    await screen.findByRole("region", { name: "Prova junta" });
    expect(f.pedidos("replay/prova_partida")).toEqual([{ partida: "9000001", ref: REF, frases: [{ i: 0, ini: 1 }], mensagens: [{ i: 0, hora: "10:00" }] }]);
    fireEvent.click(within(screen.getByRole("region", { name: "Prova junta" })).getByRole("button", { name: "Enviar ao Drive" }));
    await semAcao(f, "Prévia: Enviar ao Drive");
    // marcou diferente: a prova anterior some
    fireEvent.click(within(lista).getByRole("checkbox"));
    expect(screen.queryByRole("region", { name: "Prova junta" })).toBeNull();
    mudar(/Momentos/, "12:05");
    fireEvent.click(botao("Salvar os áudios"));
    expect(await screen.findByText(/Áudios salvos neste PC/)).toBeTruthy();
    expect(f.pedidos("replay/prova_momentos")).toEqual([{ partida: "9000001", momentos: [{ t: 725, refs: [REF] }] }]);
  });

  it("prova de chat pronta ganha a prévia do envio ao Drive", async () => {
    const titulo = "Fulano - 9000001";
    const f = abrir(<TelaChat />, {
      "replay/chat_partida": () => chat,
      "replay/chat_prova": () => ({ ok: true, jogadores: [{ nome: "Fulano", titulo, erro: null }] }),
      "replay/rascunho": (p) => previa({ tipo: p.tipo, ref: p.ref, titulo: p.titulo, pasta: "Provas Replay GC" }),
    });
    mudar("Partida", "9000001");
    fireEvent.click(botao("Abrir"));
    fireEvent.click((await screen.findAllByRole("checkbox"))[1]);
    fireEvent.click(botao("Gerar a prova (1)"));
    fireEvent.click(await screen.findByRole("button", { name: "Enviar ao Drive" }));
    expect((await semAcao(f, "Prévia: Enviar ao Drive")).textContent).toContain("de chat");
    expect(f.pedidos("replay/rascunho")).toEqual([{ acao: "drive_prova_pronta", tipo: "chat", ref: "9000001", titulo }]);
  });
});
