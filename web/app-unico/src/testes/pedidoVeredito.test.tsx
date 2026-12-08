import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { ClienteApi } from "../api";
import { usePedidoVeredito, pedidoValido } from "../replay/pedidoVeredito";

afterEach(() => vi.useRealTimers());

function Tela({ cliente, abrir }: { cliente: ClienteApi; abrir: () => void }) {
  const aviso = usePedidoVeredito(cliente, false, abrir);
  return <div className="principal"><textarea aria-label="rascunho" />{aviso && <button onClick={aviso}>Abrir veredito</button>}</div>;
}
const falso = () => {
  const ler = vi.fn().mockResolvedValue({ ok: true, pedido: { acao: "abrir", alvo: "100001:200002", n: 1 } });
  return { ler } as unknown as ClienteApi;
};

test("sem nada digitado, abre a tela da semana", async () => {
  vi.useFakeTimers();
  const abrir = vi.fn();
  render(<Tela cliente={falso()} abrir={abrir} />);
  await act(() => vi.advanceTimersByTimeAsync(1100));
  expect(abrir).toHaveBeenCalled();
});

test("com algo digitado noutra tela, não sai sozinho: mostra o botão", async () => {
  vi.useFakeTimers();
  const abrir = vi.fn();
  render(<Tela cliente={falso()} abrir={abrir} />);
  screen.getByLabelText("rascunho").dispatchEvent(new Event("input", { bubbles: true }));
  await act(() => vi.advanceTimersByTimeAsync(1100));
  expect(abrir).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Abrir veredito" })).toBeTruthy();
});

test("pedido fora do formato é ignorado", () => {
  expect(pedidoValido({ acao: "abrir", alvo: "x", n: 1 })).toBe(false);
  expect(pedidoValido({ acao: "punir", alvo: "1:2", n: 1 })).toBe(false);
});
