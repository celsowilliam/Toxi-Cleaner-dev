import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import TelaPunir from "../punir/TelaPunir";

afterEach(cleanup);
type P = Record<string, unknown>;
const M = (id: string, nome: string) => ({ id, nome, explicacao: `${nome}.`, tipo: "garga.punir", campos: [], campos_do_par: [] });
const catalogo = {
  modalidades: [M("toxicidade", "Toxicidade"), M("alerta", "Alerta")],
  niveis: [{ valor: "1", rotulo: "1 (3 dias)" }], nivel_ban: "ban", nivel_padrao: "1", motivos: [{ valor: "23", rotulo: "Mau uso do chat (voice)" }],
  alertas: [{ chave: "padrao", nome: "Aviso padrão", assunto: "Assunto", texto: "Texto" }], admin_id: "123", max_contas: 3,
  motivos_ban: [{ valor: "Comportamento Tóxico", rotulo: "Comportamento Tóxico" }], motivo_ban_padrao: { toxicidade: "Comportamento Tóxico" },
};
const cliente = { abrirSessao: async () => true, temSessao: () => true, sair: () => {},
  ler: async (rota: string, _p: P = {}) => {
    if (rota.endsWith("punir/catalogo")) return catalogo;
    if (rota.endsWith("config_garga/ler")) return { invisivel: false, admin_id: "123", planilha: "Alfa", planilhas: ["Alfa"], equipe: { conectada: false, gcid: "", nome: "" } };
    return { estado: "parado", codigo: "", feitos: 0, total: 0, contas: 0, mensagem: "" };
  }, agir: async () => ({}) } as unknown as ClienteApi;

describe("jogador extra do report", () => {
  it("pode receber só um alerta: dentro do report há as abas Toxicidade e Alerta", async () => {
    render(<ClienteContexto.Provider value={cliente}><TelaPunir aba="toxicidade" inicial={{ reportante: "10", partida: "20", prova: "https://x.y/z" }} /></ClienteContexto.Provider>);
    const abas = await screen.findAllByRole("tab");
    expect(abas.map((a) => a.textContent)).toEqual(["Toxicidade", "Alerta"]);
    fireEvent.click(screen.getByRole("tab", { name: "Alerta" }));
    expect(await screen.findByText(/Jogadores que recebem/)).toBeTruthy();
  });
});
