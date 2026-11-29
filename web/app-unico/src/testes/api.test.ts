import { describe, expect, it, vi } from "vitest";
import { AcaoIndisponivel, CONTRATO, criarCliente, ErroApi, LIMITE_CORPO, SemSessao } from "../api";

// Servidor falso no contrato do Atlas (app_unico/servidor.py): só POST com JSON, Bearer, /api/<secao>/<rota>.
function guarda(inicial: Record<string, string> = {}) {
  const dados: Record<string, string> = { ...inicial };
  return {
    dados,
    getItem: (k: string) => (k in dados ? dados[k] : null),
    setItem: vi.fn((k: string, v: string) => { dados[k] = v; }),
    removeItem: vi.fn((k: string) => { delete dados[k]; }),
  };
}
const resposta = (status: number, corpo: unknown = {}) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });
const local = (hash = "") => ({ hash, pathname: "/", search: "" });
type Chamada = [string, RequestInit];
const cab = (c: Chamada) => c[1].headers as Record<string, string>;

describe("cliente da API", () => {
  it("troca a chave do #k= uma vez, tira da URL antes do pedido e guarda só o token", async () => {
    const g = guarda();
    const ordem: string[] = [];
    const f = vi.fn(async () => { ordem.push("pedido"); return resposta(200, { token: "t-ler", expira_em: 1 }); });
    const c = criarCliente({ fetch: f as unknown as typeof fetch, armazenamento: g,
                             local: local("#k=chave-de-uso-unico-123"), trocarUrl: () => ordem.push("url") });
    const [a, b] = await Promise.all([c.abrirSessao(), c.abrirSessao()]);      // StrictMode chama duas vezes
    expect(a && b).toBe(true);
    expect(f).toHaveBeenCalledTimes(1);
    expect(ordem).toEqual(["url", "pedido"]);
    const [url, op] = f.mock.calls[0] as unknown as Chamada;
    expect(url).toBe(CONTRATO.rotaSessao);
    expect(JSON.parse(String(op.body))).toEqual({ chave: "chave-de-uso-unico-123" });
    expect(g.dados).toEqual({ [CONTRATO.chaveLocal]: "t-ler" });
  });

  it("chave recusada (403) não deixa sessão, nem a velha", async () => {
    const c = criarCliente({ fetch: (async () => resposta(403, { erro: "chave_invalida" })) as unknown as typeof fetch,
                             armazenamento: guarda({ [CONTRATO.chaveLocal]: "velha" }),
                             local: local("#k=chave-de-uso-unico-123"), trocarUrl: () => {} });
    expect(await c.abrirSessao()).toBe(false);
    expect(c.temSessao()).toBe(false);
  });

  it("ler é POST com JSON e Bearer do token de sessão", async () => {
    const f = vi.fn(async () => resposta(200, { pares: 3 }));
    const c = criarCliente({ fetch: f as unknown as typeof fetch, armazenamento: guarda({ [CONTRATO.chaveLocal]: "t-ler" }), local: local() });
    expect(await c.ler("/api/smurf/pares", { pagina: 1 })).toEqual({ pares: 3 });
    const ch = f.mock.calls[0] as unknown as Chamada;
    expect(ch[0]).toBe("/api/smurf/pares");
    expect(ch[1].method).toBe("POST");
    expect(cab(ch)["Content-Type"]).toBe("application/json");
    expect(cab(ch).Authorization).toBe("Bearer t-ler");
    expect(ch[1].cache).toBe("no-store");
  });

  it("agir usa o token de ação no lugar do de sessão e exige o token", async () => {
    const f = vi.fn(async () => resposta(200, {}));
    const g = guarda({ [CONTRATO.chaveLocal]: "t-ler" });
    const c = criarCliente({ fetch: f as unknown as typeof fetch, armazenamento: g, local: local() });
    await c.agir("/api/acao/confirmar", { letras: ["A"] }, "t-acao");
    expect(cab(f.mock.calls[0] as unknown as Chamada).Authorization).toBe("Bearer t-acao");
    await expect(c.agir("/api/acao/confirmar", {}, "")).rejects.toThrow("sem_token_acao");
    expect(f).toHaveBeenCalledTimes(1);
    expect(Object.values(g.dados)).not.toContain("t-acao");                  // token de ação nunca é guardado
  });

  it("nunca manda o token para fora de /api/<secao>/<rota> da própria origem", async () => {
    const f = vi.fn(async () => resposta(200));
    const c = criarCliente({ fetch: f as unknown as typeof fetch, armazenamento: guarda({ [CONTRATO.chaveLocal]: "t" }), local: local() });
    for (const ruim of ["https://evil.example/api/a/b", "//evil.example/api/a/b", "/api/../a/b", "/api/a", "/api/a/b/c",
                        "/arquivo/x", "api/a/b", "/api/A/b", "/api/a/b?x=1"]) {
      await expect(c.ler(ruim)).rejects.toThrow("rota_invalida");
      await expect(c.agir(ruim, {}, "t-acao")).rejects.toThrow("rota_invalida");
    }
    expect(f).not.toHaveBeenCalled();
  });

  it("401 apaga a sessão, 501 é ação desligada e 403 vira erro com o código", async () => {
    const g = guarda({ [CONTRATO.chaveLocal]: "t" });
    let status = 501;
    const corpo = () => ({ 501: { erro: "acao_real_desligada" }, 403: { erro: "escopo_invalido" }, 401: { erro: "nao_autenticado" } }[status]);
    const c = criarCliente({ fetch: (async () => resposta(status, corpo())) as unknown as typeof fetch, armazenamento: g, local: local() });
    await expect(c.agir("/api/acao/preparar", {}, "t-acao")).rejects.toBeInstanceOf(AcaoIndisponivel);
    status = 403;
    await expect(c.ler("/api/smurf/pares")).rejects.toMatchObject({ status: 403, codigo: "escopo_invalido" });
    await expect(c.ler("/api/smurf/pares")).rejects.toBeInstanceOf(ErroApi);
    expect(c.temSessao()).toBe(true);
    status = 401;
    await expect(c.ler("/api/smurf/pares")).rejects.toBeInstanceOf(SemSessao);
    expect(c.temSessao()).toBe(false);
    expect(g.dados[CONTRATO.chaveLocal]).toBeUndefined();
  });

  it("leitura pedida antes da sessão espera a troca da chave e nunca manda o token velho", async () => {
    const pedidos: [string, string | undefined][] = [];
    const g = guarda({ [CONTRATO.chaveLocal]: "velho" });
    let soltar!: () => void;
    const troca = new Promise<void>((r) => { soltar = r; });
    const f = (async (url: string, op: RequestInit) => {
      pedidos.push([url, (op.headers as Record<string, string>).Authorization]);
      if (url === CONTRATO.rotaSessao) { await troca; return resposta(200, { token: "novo" }); }
      return resposta(200, { ok: 1 });
    }) as unknown as typeof fetch;
    const c = criarCliente({ fetch: f, armazenamento: g, local: local("#k=chave-de-uso-unico-123"), trocarUrl: () => {} });
    const lida = c.ler("/api/toxicidade_dia/dias");                 // a tela lê primeiro
    const sessao = c.abrirSessao();                                 // o App pede a sessão depois
    await new Promise((r) => setTimeout(r, 10));
    expect(pedidos).toEqual([[CONTRATO.rotaSessao, undefined]]);
    soltar();
    expect(await lida).toEqual({ ok: 1 });
    expect(await sessao).toBe(true);
    expect(pedidos).toEqual([[CONTRATO.rotaSessao, undefined], ["/api/toxicidade_dia/dias", "Bearer novo"]]);
    expect(g.dados[CONTRATO.chaveLocal]).toBe("novo");
  });

  it("corpo acima de 64 KB nem sai", async () => {
    const f = vi.fn(async () => resposta(200));
    const c = criarCliente({ fetch: f as unknown as typeof fetch, armazenamento: guarda(), local: local() });
    await expect(c.ler("/api/smurf/pares", { t: "x".repeat(LIMITE_CORPO) })).rejects.toThrow("corpo_grande");
    expect(f).not.toHaveBeenCalled();
  });
});
