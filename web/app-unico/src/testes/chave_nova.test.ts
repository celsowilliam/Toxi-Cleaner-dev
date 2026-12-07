import { describe, expect, it, vi } from "vitest";
import { vigiarChaveNova } from "../api";

describe("2ª abertura do app (chave nova só no #)", () => {
  it("recarrega quando chega a chave, e nunca na troca de tela", () => {
    let ouvir = () => {};
    const location = { hash: "", reload: vi.fn() };
    vigiarChaveNova({ location, addEventListener: (_t: string, f: unknown) => { ouvir = f as () => void; } });
    location.hash = "#/toxi/rp"; ouvir();
    expect(location.reload).not.toHaveBeenCalled();
    location.hash = "#k=abcdefghijklmnopqrstuvwx"; ouvir();
    expect(location.reload).toHaveBeenCalledTimes(1);
  });
});
