import type { ClienteApi } from "../api";
import { RespostaEstranha } from "../reports/dados";

// Vozes do Smurf: app_unico/secoes/replay (smurf_estado / smurf_audio). Letras A a D na ordem dos perfis; o ID da GC não
// vem para a tela. A comparação de jogo e as coincidências são contas daqui, como no replay_modelo/smurf.html.

export type Jogo = Partial<Record<"mira" | "kit" | "faca" | "arma" | "ping" | "hs", string | number>>;
export type PartidaVoz = { partida: string; data: string; mapa: string; estado: string; msg: string; segundos: number; jogo: Jogo | null };
export type PerfilVoz = { letra: string; nick: string; estado: string; msg: string; tem_audio: boolean; partidas: PartidaVoz[] };
export type Comparacao = { id: string; quando: string; rodando: boolean; perfis: PerfilVoz[] };

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const textos = (o: Obj, campos: string[]) => campos.every((c) => typeof o[c] === "string");

const partidaOk = (x: unknown) => obj(x) && textos(x, ["partida", "data", "mapa", "estado", "msg"]) && typeof x.segundos === "number"
  && (x.jogo === null || obj(x.jogo));
const perfilOk = (p: unknown) => obj(p) && textos(p, ["letra", "nick", "estado", "msg"]) && /^[A-D]$/.test(p.letra as string)
  && typeof p.tem_audio === "boolean" && Array.isArray(p.partidas) && p.partidas.every(partidaOk);
const comparacaoOk = (c: unknown) => obj(c) && textos(c, ["id", "quando"]) && typeof c.rodando === "boolean"
  && Array.isArray(c.perfis) && c.perfis.every(perfilOk);

export function vozesSmurf(cliente: ClienteApi) {
  return {
    comparacoes: async (): Promise<Comparacao[]> => {
      const r = await cliente.ler<unknown>("/api/replay/smurf_estado", {});
      if (!obj(r) || !Array.isArray(r.comparacoes) || !r.comparacoes.every(comparacaoOk)) throw new RespostaEstranha();
      return r.comparacoes as Comparacao[];
    },
    /** `nome`: "perfil" (tudo) ou o número da partida. A URL tem de ser a de arquivos do próprio app. */
    audio: async (comparacao: string, letra: string, nome: string): Promise<string> => {
      const r = await cliente.ler<unknown>("/api/replay/smurf_audio", { comparacao, letra, nome });
      const url = obj(r) && typeof r.url === "string" ? r.url : "";
      if (!/^\/arquivo\/[A-Za-z0-9_-]{8,64}\?t=[A-Za-z0-9_.-]+$/.test(url)) throw new RespostaEstranha();
      return url;
    },
  };
}

// ------------------------------------------------------------------ como cada um joga (só fatos: quem decide é o staff)
export type Resumo = { mira: string; kit: string; faca: string; arma: string; ping: number; hs: number };

export function resumoJogo(p: PerfilVoz): Resumo | null {
  const jogos = p.partidas.map((x) => x.jogo).filter((j): j is Jogo => !!j);
  if (!jogos.length) return null;
  const moda = (campo: "mira" | "kit" | "faca" | "arma") => {
    const n = new Map<string, number>();
    for (const j of jogos) {
      const v = j[campo];
      if (v !== "" && v !== undefined && v !== null && v !== 0) n.set(String(v), (n.get(String(v)) ?? 0) + 1);
    }
    return [...n.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? "";
  };
  const media = (campo: "ping" | "hs") => Math.round(jogos.reduce((s, j) => s + (Number(j[campo]) || 0), 0) / jogos.length);
  return { mira: moda("mira"), kit: moda("kit"), faca: moda("faca"), arma: moda("arma"), ping: media("ping"), hs: media("hs") };
}

const SINAIS = [["mira", "Mesma mira"], ["kit", "Mesmo kit de música"], ["faca", "Mesma faca"]] as const;

/** O que é igual em duas ou mais contas, em frases. null = não há duas contas com jogo lido. */
export function emComum(c: Comparacao): string[] | null {
  const lidos = c.perfis.map((p) => ({ letra: p.letra, r: resumoJogo(p) })).filter((d) => d.r);
  if (lidos.length < 2) return null;
  return SINAIS.flatMap(([campo, rotulo]) => {
    const por = new Map<string, string[]>();
    for (const d of lidos) {
      const v = d.r![campo];
      if (v) por.set(v, [...(por.get(v) ?? []), d.letra]);
    }
    return [...por.values()].filter((l) => l.length > 1).map((l) => `${rotulo}: ${l.slice(0, -1).join(", ")} e ${l[l.length - 1]}`);
  });
}
