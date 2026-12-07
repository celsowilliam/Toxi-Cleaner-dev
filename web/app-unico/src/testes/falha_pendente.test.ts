import { describe, expect, it } from "vitest";
import tela from "../toxi/TelaLimparToxi.tsx?raw";

describe("card de falha do Limpar Toxi", () => {
  it("só promete tentar de novo quando não há dúvida se gravou", () => {
    expect(tela).toContain('r.categoria === "erro" && !r.motivo.includes("Não sei se gravou") &&');
  });
});
