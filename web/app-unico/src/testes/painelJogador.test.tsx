import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import PainelDoJogador from "../replay/PainelDoJogador";

// Botões do topo do jogador na página do Replay: o painel vem preenchido e nada é gravado sem o clique. Dados inventados.

const jogador = { id_gc: "111", nick: "Falso", banido: false, partidas: [
  { id: "9000001", conferencia: [], reports: [{ por: "R1", id_reporter: "501" }] },
  { id: "9000002", conferencia: [], reports: [{ por: "R2", id_reporter: "502" }] }] };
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

  it("Banir abre preenchido com o que os vereditos dizem, sem gravar; Voltar fecha", async () => {
    const f = montar();
    f.mandar(pedido);
    await waitFor(() => expect((screen.getByLabelText("Link da prova") as HTMLInputElement).value).toBe("https://exemplo.invalid/p"));
    expect((screen.getByLabelText("Partida") as HTMLSelectElement).value).toBe("9000002");
    expect((screen.getByLabelText("Quem denunciou") as HTMLSelectElement).options.length).toBe(2);
    expect((screen.getByLabelText("Punição") as HTMLSelectElement).value).toBe("ban");
    fireEvent.change(screen.getByLabelText("Partida"), { target: { value: "9000001" } });
    expect((screen.getByLabelText("O que o jogador disse ou fez") as HTMLTextAreaElement).value).toBe("frase dois");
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
});
