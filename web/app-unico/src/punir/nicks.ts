import { useEffect, useState } from "react";
import { ErroApi, type ClienteApi } from "../api";

// O nick de quem vai ser punido (toxicidade), lido enquanto o formulário é preenchido. A chave é exatamente o que foi
// digitado: mudou o ID, o nick antigo nunca aparece no novo. O navegador do robô é um só: tudo passa pela mesma fila.

export const ESPERA_NICK = { ms: 600 };          // parar de digitar antes de ler

const filas = new WeakMap<ClienteApi, Promise<unknown>>();
export function naFila<T>(cliente: ClienteApi, passo: () => Promise<T>): Promise<T> {
  const vez = (filas.get(cliente) ?? Promise.resolve()).then(passo);
  filas.set(cliente, vez.catch(() => {}));
  return vez;
}

export type Nick = { lendo?: boolean; id?: string; nick?: string; erro?: string };
type Loja = { lidos: Map<string, Nick>; telas: Map<() => void, string[]> };
const lojas = new WeakMap<ClienteApi, Loja>();
function loja(cliente: ClienteApi): Loja {
  let l = lojas.get(cliente);
  if (!l) lojas.set(cliente, (l = { lidos: new Map(), telas: new Map() }));
  return l;
}
const avisar = (l: Loja) => [...l.telas.keys()].forEach((f) => f());
const querida = (l: Loja, conta: string) => [...l.telas.values()].some((c) => c.includes(conta));
export const parecoConta = (c: string) => /^\d{3,20}$/.test(c) || /^https?:\/\/\S*\d{3,}\/?$/.test(c) || /^STEAM_\d:\d:\d+$/i.test(c);

function ler(cliente: ClienteApi, conta: string) {
  const l = loja(cliente);
  if (l.lidos.has(conta)) return;
  l.lidos.set(conta, { lendo: true });
  avisar(l);
  naFila(cliente, async () => {
    if (!querida(l, conta)) { l.lidos.delete(conta); return; }          // o ID já mudou: nem abre o site
    try {
      const x = await cliente.ler<{ entrada?: unknown; id?: unknown; nick?: unknown }>("/api/punir/nick", { conta });
      if (typeof x?.id !== "string" || !/^\d{1,12}$/.test(x.id) || typeof x.nick !== "string" || typeof x.entrada !== "string"
          || (/^\d{1,12}$/.test(conta) && x.id !== conta)) throw new Error("estranha");
      const lido = { id: x.id, nick: x.nick };
      l.lidos.set(conta, lido); l.lidos.set(x.entrada, lido);
    } catch (e) {
      const c = e instanceof ErroApi ? e.codigo : "";
      l.lidos.set(conta, { erro: c === "outra_acao_em_andamento" ? "O robô está rodando: o nick não pôde ser lido." : "Não consegui ler o nick desta conta." });
    }
    avisar(l);
  });
}

export function useNicks(cliente: ClienteApi | null, contas: string[]) {
  const [, redesenhar] = useState(0);
  const chave = contas.map((c) => c.trim()).join("\n");
  useEffect(() => {
    if (!cliente) return;
    const l = loja(cliente), lista = chave.split("\n").filter(parecoConta);
    const tela = () => redesenhar((n) => n + 1);
    l.telas.set(tela, lista);
    const relogio = window.setTimeout(() => lista.forEach((c) => ler(cliente, c)), ESPERA_NICK.ms);
    return () => { window.clearTimeout(relogio); l.telas.delete(tela); };
  }, [cliente, chave]);
  const de = (conta: string): Nick => (cliente && loja(cliente).lidos.get(conta.trim())) || { lendo: true };
  const reler = () => {
    if (!cliente) return;
    const l = loja(cliente);
    chave.split("\n").forEach((c) => { if (l.lidos.get(c)?.erro) { l.lidos.delete(c); ler(cliente, c); } });
  };
  return { de, reler };
}
