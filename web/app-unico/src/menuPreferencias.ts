import { MENU, type GrupoMenu, type ItemMenu } from "./secoes";

// Ordem e favoritos do menu, por PC (localStorage; a porta fixa mantém a origem). Só ids de itens do menu: nada de jogador.
// O que não existe mais é ignorado e item novo entra no fim do grupo, para uma atualização nunca esconder tela.
export type Preferencias = { grupos: string[]; itens: Record<string, string[]>; favoritos: string[] };

const CHAVE = "menu.v1";
export const MUDOU = "menu-preferencias";
export const PADRAO: Preferencias = { grupos: [], itens: {}, favoritos: [] };

const textos = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : []);

export function ler(): Preferencias {
  try {
    const bruto = JSON.parse(localStorage.getItem(CHAVE) ?? "null");
    if (!bruto || typeof bruto !== "object") return PADRAO;
    const itens = bruto.itens && typeof bruto.itens === "object" ? bruto.itens : {};
    return {
      grupos: textos(bruto.grupos), favoritos: textos(bruto.favoritos),
      itens: Object.fromEntries(Object.entries(itens).map(([k, v]) => [k, textos(v)])),
    };
  } catch { return PADRAO; }
}

export function gravar(p: Preferencias): void {
  try {
    if (p === PADRAO) localStorage.removeItem(CHAVE);
    else localStorage.setItem(CHAVE, JSON.stringify(p));
  } catch { /* sem armazenamento: vale só até fechar */ }
  window.dispatchEvent(new Event(MUDOU));      // o menu aberto se atualiza (Configurações > Aparência e menu)
}

function naOrdem<T extends { id: string }>(padrao: T[], salvos: string[] = []): T[] {
  const lugar = (x: T) => { const i = salvos.indexOf(x.id); return i < 0 ? salvos.length : i; };
  return [...padrao].sort((a, b) => lugar(a) - lugar(b));       // sort estável: os novos ficam na ordem padrão
}

export function gruposNaOrdem(p: Preferencias): GrupoMenu[] {
  return naOrdem(MENU.grupos, p.grupos).map((g) => ({ ...g, itens: naOrdem(g.itens, p.itens[g.id]) }));
}

export function favoritosDe(p: Preferencias): ItemMenu[] {
  const todos = MENU.grupos.flatMap((g) => g.itens).flatMap((m) => m.filhos ?? [m]);
  return p.favoritos.flatMap((id) => todos.find((m) => m.id === id) ?? []);
}

/** Leva `id` para o lugar de `alvo`; fora da lista, nada muda. */
export function mover(ids: string[], id: string, alvo: string): string[] {
  const de = ids.indexOf(id), para = ids.indexOf(alvo);
  if (de < 0 || para < 0 || de === para) return ids;
  const novo = ids.filter((x) => x !== id);
  novo.splice(para, 0, id);
  return novo;
}
