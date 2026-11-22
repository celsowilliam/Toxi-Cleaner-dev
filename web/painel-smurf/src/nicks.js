import { useSyncExternalStore } from "react";

// Nick da GC de cada Steam já lida nesta sessão. SÓ EM MEMÓRIA (nunca localStorage): dado de conta não é guardado.
// A lista de pares mostra o nick ao lado do Steam assim que a conta foi aberta/lida.
const mapa = new Map();
const ouvintes = new Set();
let versao = 0;

export function lembrarNick(steam, nick) {
  const n = String(nick ?? "").trim();
  if (!steam || !n || mapa.get(steam) === n) return;
  mapa.set(steam, n);
  versao += 1;
  ouvintes.forEach((f) => f());
}

export function nickDe(steam) { return mapa.get(steam) || ""; }
export function esquecerNicks() { mapa.clear(); versao += 1; ouvintes.forEach((f) => f()); }

export function useNick(steam) {
  useSyncExternalStore(
    (f) => { ouvintes.add(f); return () => ouvintes.delete(f); },
    () => versao,
  );
  return mapa.get(steam) || "";
}
