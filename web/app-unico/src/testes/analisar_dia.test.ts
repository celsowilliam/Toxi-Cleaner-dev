import { describe, expect, it, vi } from "vitest";
import type { ClienteApi } from "../api";
import { analisarDia } from "../toxi/limpeza";

describe("Analisar o dia", () => {
  it("é só leitura: nunca usa token de ação nem a rota de limpar", async () => {
    const ler = vi.fn(async () => ({ iniciado: true }));
    const agir = vi.fn();
    await analisarDia({ ler, agir } as unknown as ClienteApi, "04/12/2026");
    expect(ler.mock.calls).toEqual([["/api/limpar_toxi/analisar", { data: "04/12/2026" }]]);
    expect(agir).not.toHaveBeenCalled();
  });
});
