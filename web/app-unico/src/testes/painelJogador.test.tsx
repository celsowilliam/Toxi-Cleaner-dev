import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import PainelDoJogador from "../replay/PainelDoJogador";

// Botões do topo do jogador na página do Replay: o painel vem preenchido e nada é gravado sem o clique. Dados inventados.

const jogador = { id_gc: "111", nick: "Falso", banido: false, partidas: [
  { id: "9000001", conferencia: [], reports: [{ por: "R1", id_reporter: "50100" }] },
  { id: "9000002", conferencia: [], reports: [{ por: "R2", id_reporter: "50200" }] }] };
const vereditos = { ok: true, semana: "Semana 16", finais: [], rascunhos: [], vereditos: [
  { id_gc: "111", partida: "9000002", decisao: "x", texto: "frase dois", provas: ["https://exemplo.invalid/p"], quando: "" }] };

function montar() {
  const janela = { postMessage: vi.fn() };
  const quadro = { current: { contentWindow: janela } } as never;
  const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {}, agir: vi.fn(),
    ler: vi.fn(async (rota: string) => rota.endsWith("linhas") ? { ok: true, semana: "Semana 16", jogadores: [jogador] }
      : rota.endsWith("vereditos") ? vereditos : rota.endsWith("catalogo")
        ? { modalidades: [], niveis: [{ valor: "1", rotulo: "1" }], nivel_ban: "ban", nivel_padrao: "1", motivos: [], alertas: [], admin_id: "7", max_contas: 12,
            motivos_ban: [{ valor: "T", rotulo: "T" }], motivo_ban_padrao: { toxicidade: "T" } }
        : { aplicados: [{ o_que: "Toxicidade · Banida", quando: "08/12 10:00" }] }) } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}><PainelDoJogador cliente={cliente} quadro={quadro} /></ClienteContexto.Provider>);
  const mandar = (data: unknown, origin = "http://127.0.0.1:8771", source: unknown = janela) =>
    act(() => { window.dispatchEvent(new MessageEvent("message", { data, origin, source: source as Window })); });
  return { cliente, janela, mandar };
}
const pedido = { tipo: "app-punir", acao: "banir", semana: "Semana 16", jogador: "111" };
afterEach(cleanup);

describe("painel do jogador", () => {
  it("pedido de outra origem ou janela é ignorado", () => {
    const f = montar();
    f.mandar(pedido, "http://exemplo.invalid");
    f.mandar(pedido, undefined, {});
    expect(screen.queryByRole("region")).toBeNull();
  });

  it("Banir abre preenchido, sem ler o site e sem gravar; Voltar fecha", async () => {
    const f = montar();
    f.mandar(pedido);
    await waitFor(() => expect((screen.getByLabelText("Link da prova") as HTMLInputElement).value).toBe("https://exemplo.invalid/p"));
    expect((screen.getByLabelText("Partida") as HTMLSelectElement).value).toBe("9000002");
    const um = screen.getByLabelText("Quem denunciou (um só)") as HTMLSelectElement;
    expect([um.value, um.options.length]).toEqual(["", 3]);                       // no ban ele escolhe um
    expect((screen.getByLabelText("Punição") as HTMLSelectElement).value).toBe("ban");
    expect((screen.getByLabelText("O que o jogador fez") as HTMLTextAreaElement).value).toBe("");
    expect((screen.getByLabelText(/Rascunho de consulta/) as HTMLTextAreaElement).value).toBe("https://exemplo.invalid/p\n\n9000002: frase dois\n\n(9000001, 9000002)\n\n50100, 50200");
    await new Promise((ok) => setTimeout(ok, 900));
    expect((f.cliente.ler as ReturnType<typeof vi.fn>).mock.calls.map(([r]) => r).filter((r) => /punir\/nick|acao\/preparar/.test(r))).toEqual([]);
    expect(f.cliente.agir).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Voltar ao jogador" }));
    expect(screen.queryByRole("region")).toBeNull();
  });

  it("ao mostrar um jogador, a página recebe o que já foi aplicado nele", async () => {
    const f = montar();
    f.mandar({ tipo: "app-jogador", jogador: "111" });
    await waitFor(() => expect(f.janela.postMessage).toHaveBeenCalledWith(
      expect.objectContaining({ tipo: "app-aplicados", jogador: "111" }), "http://127.0.0.1:8771"));
  });

  it("Punir (cartão) leva todos os IDs e .report", async () => {
    const f = montar();
    f.mandar({ ...pedido, acao: "punir" });
    await waitFor(() => expect((screen.getByLabelText("Link da prova") as HTMLInputElement).value).toBe(".report"));
    expect((screen.getByLabelText(/IDs separados/) as HTMLInputElement).value).toBe("50100, 50200");
    expect(screen.queryByLabelText("Partida")).toBeNull();
    const o = screen.getByLabelText("O que o jogador fez") as HTMLTextAreaElement;
    expect([o.value, o.selectionStart]).toEqual([" (9000001, 9000002)", 0]);
  });

  it("a punição escolhida ao finalizar vem marcada; Nada, Alerta ou valor fora da lista não marcam", async () => {
    const f = montar();
    f.mandar({ ...pedido, acao: "punir", decisao: "Cartão 1" });
    await waitFor(() => expect((screen.getByLabelText("Punição") as HTMLSelectElement).value).toBe("1"));
    cleanup();
    const g = montar();
    g.mandar({ ...pedido, acao: "punir", decisao: "Cartão 4" });                // o catálogo do teste só tem o 1
    await waitFor(() => expect(screen.getByLabelText("Punição")).toBeTruthy());
    expect((screen.getByLabelText("Punição") as HTMLSelectElement).value).toBe("");
    expect(g.cliente.agir).not.toHaveBeenCalled();                              // nada é enviado sozinho
  });

  it("Alerta abre com o ID do jogador já no campo e sem enviar nada", async () => {
    const f = montar();
    (f.cliente.ler as ReturnType<typeof vi.fn>).mockImplementation(async (rota: string) => rota.endsWith("catalogo")
      ? { modalidades: [{ id: "alerta", nome: "Alerta", explicacao: "x", tipo: "alerta" }], niveis: [], nivel_ban: "ban", nivel_padrao: "1", motivos: [],
          alertas: [{ chave: "a", nome: "A", assunto: "S", texto: "T" }], admin_id: "7", max_contas: 12, motivos_ban: [], motivo_ban_padrao: {} } : { aplicados: [] });
    f.mandar({ ...pedido, acao: "alerta" });
    await waitFor(() => expect(screen.getByRole("heading", { name: "Enviar alerta" })).toBeTruthy());
    await waitFor(() => expect(screen.getByTitle("111")).toBeTruthy());   // a linha do resumo só existe se o campo tem o ID
    expect(f.cliente.agir).not.toHaveBeenCalled();
  });

  it("trocar de jogador na lista fecha o painel", () => {
    const f = montar();
    f.mandar(pedido);
    f.mandar({ tipo: "app-jogador", jogador: "222" });
    expect(screen.queryByRole("region")).toBeNull();
  });
});
