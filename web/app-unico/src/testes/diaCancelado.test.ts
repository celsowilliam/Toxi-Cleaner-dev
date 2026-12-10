import { describe, expect, it } from "vitest";
import type { ClienteApi } from "../api";
import { toxicidade } from "../toxi/dados";

// 10/12: um report "Cancelado" no dia fazia a tela inteira dizer "Erro de leitura" (o servidor o conta como erro).
describe("dia com report Cancelado", () => {
  it("é aceito e contado como erro, sem derrubar o dia", async () => {
    const r = { numero: "9100001", resultado: "x", grupo: "outros", categoria: "erro", situacao: "Cancelado 🛑", motivo: "", hora: "10:15", em_revisao: false, caso: null };
    const cliente = { ler: async () => ({ data: "08/12/2026", contagens: { total: 1, revisao: 0, por_categoria: { erro: 1 } }, reports: [r] }) } as unknown as ClienteApi;
    const d = await toxicidade(cliente).dia("08/12/2026");
    expect(d.reports).toHaveLength(1);
  });
});
