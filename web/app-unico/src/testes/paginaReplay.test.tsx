import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi, type ClienteApi } from "../api";
import { ClienteContexto } from "../contexto";
import Pagina, { TELAS } from "../Pagina";
import { PAGINAS_DO_REPLAY } from "../replay/PaginaDoReplay";
import { SECOES } from "../secoes";

afterEach(() => { cleanup(); vi.useRealTimers(); });

function abrir(chave: string, estado: () => unknown) {
  const [s, x] = chave.split("/");
  const secao = SECOES.find((y) => y.id === s)!;
  const cliente = {
    ler: vi.fn(async (rota: string) => {
      if (rota === "/api/replay/estado") return estado();
      if (rota === "/api/toxicidade_dia/fila") return { casos: [{ caso: `c_${"A".repeat(16)}`, numero: "9100001", data: "01/12/2026", estado: "ok", letras: ["A"], etiqueta: "Drive não conferido" }] };
      throw new ErroApi(404, "nao_encontrado");
    }),
    agir: vi.fn(),
  } as unknown as ClienteApi;
  render(<ClienteContexto.Provider value={cliente}><Pagina secao={secao} sub={secao.subs.find((y) => y.id === x)!} aoEscolher={() => {}} /></ClienteContexto.Provider>);
  return cliente;
}

describe("páginas do Replay GC dentro do app", () => {
  it.each(Object.entries(PAGINAS_DO_REPLAY))("%s mostra a página %s do próprio Replay, presa no sandbox", async (chave, caminho) => {
    expect(TELAS[chave]).toBeTruthy();
    abrir(chave, () => ({ ok: true }));
    const quadro = (await screen.findByTitle(/^Replay GC: /)) as HTMLIFrameElement;
    expect(quadro.getAttribute("src")).toBe(`http://127.0.0.1:8771${caminho}`);
    expect(quadro.getAttribute("sandbox")).not.toContain("allow-top-navigation");
    // o Replay esconde a barra pelo nome do quadro (ferramenta: toda; grupo Replay GC: Voz, Chat e Smurf)
    expect(quadro.getAttribute("name")).toBe(["replay/semana", "replay/historico"].includes(chave) ? "app-replay" : "app-ferramenta");
  });

  it("Reports por semana é só a página original: nem bloco nem botão nosso em cima", async () => {
    abrir("replay/semana", () => ({ ok: true }));
    await screen.findByTitle(/^Replay GC: /);
    expect(screen.queryByRole("region", { name: "Reports do site válidos" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Tela do app" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Recarregar" })).toBeNull();
  });

  it("Tela do app troca para a tela de antes, e volta", async () => {
    abrir("replay/chat", () => ({ ok: true }));
    fireEvent.click(await screen.findByRole("button", { name: "Tela do app" }));
    expect(screen.queryByTitle(/^Replay GC: /)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Abrir a página do Replay GC" }));
    expect(await screen.findByTitle(/^Replay GC: /)).toBeTruthy();
  });

  it("quem responde não é o Replay: nada de iframe, fica a tela do app", async () => {
    abrir("replay/chat", () => { throw new ErroApi(502, "nao_e_o_replay"); });
    expect(await screen.findByText(/O Replay GC não respondeu/)).toBeTruthy();
    expect(screen.queryByTitle(/^Replay GC: /)).toBeNull();
  });

  it("Replay fechado: tenta de novo até ele subir", async () => {
    vi.useFakeTimers();
    let vezes = 0;
    abrir("replay/chat", () => { if (++vezes < 3) throw new ErroApi(503, "replay_fechado"); return { ok: true }; });
    await vi.advanceTimersByTimeAsync(4000);
    expect(screen.getByTitle(/^Replay GC: /)).toBeTruthy();
    expect(vezes).toBe(3);
  });
});
