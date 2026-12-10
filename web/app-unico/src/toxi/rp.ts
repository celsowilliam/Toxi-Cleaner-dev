import type { ClienteApi } from "../api";
import { CONFIRMACAO } from "../reports/acaoReal";

/** Dois pedidos: `preparar` (leitura) devolve o token `acao`, de uso único; `enviar` o usa. A confirmação vem antes, na tela. */
export async function enviarRpJogador(cliente: ClienteApi, corpo: Record<string, string | number>) {
  const p = await cliente.ler<{ token?: unknown }>("/api/devolver_rp/preparar_jogador", corpo);
  if (typeof p.token !== "string" || !p.token) throw new Error("sem_token");
  await cliente.agir("/api/devolver_rp/enviar_jogador", { ...corpo, confirmacao: CONFIRMACAO }, p.token);
}

export async function enviarRp(cliente: ClienteApi, corpo: { partida: string; quantidades: Record<string, number>; motivo: string }) {
  const p = await cliente.ler<{ token?: unknown }>("/api/devolver_rp/preparar", corpo);
  if (typeof p.token !== "string" || !p.token) throw new Error("sem_token");
  await cliente.agir("/api/devolver_rp/enviar", { ...corpo, confirmacao: CONFIRMACAO }, p.token);
}

type JogadorRp = { id: number; time: string; pontos: number | null; sugestao: number | null };
type EstadoRp = { fase: string; partida: number | null; jogadores: JogadorRp[]; erro: string | null; limite: number;
  resumo: { sucesso: number; erro: number; pulados: number } | null };
const dormir = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

async function ate(cliente: ClienteApi, fases: string[], limiteMs: number, passoMs: number): Promise<EstadoRp | null> {
  const fim = Date.now() + limiteMs;
  while (Date.now() < fim) {
    const e = await cliente.ler<EstadoRp>("/api/devolver_rp/estado", {});
    if (e && fases.includes(e.fase)) return e;
    await dormir(passoMs);
  }
  return null;
}

/** Devolver pontos depois do Concluir (10/12): lê a partida e devolve a sugestão do app a todos que perderam, MENOS `excluir`
 *  (os reportados que recebem punição). Sem tela de conferência: o texto devolvido diz o que foi feito ou o que parou. */
/** Lê a partida já ao ligar "Devolver pontos" (só leitura): no Concluir, só falta enviar. */
export function lerPartidaAntes(cliente: ClienteApi, partida: string): void {
  if (!/^\d{1,12}$/.test(partida)) return;
  cliente.ler("/api/devolver_rp/buscar", { partida }).catch(() => { /* o Concluir tenta de novo */ });
}

export async function devolverDaPartida(cliente: ClienteApi, partida: string, excluir: string[], reportante: string,
                                        passoMs = 700): Promise<{ ok: boolean; texto: string }> {
  try {
    const antes = await cliente.ler<EstadoRp>("/api/devolver_rp/estado", {}).catch(() => null);
    const jaLida = !!antes && antes.fase === "pronta" && String(antes.partida) === partida;     // lida ao ligar o botão
    if (!jaLida) await cliente.ler("/api/devolver_rp/buscar", { partida });
    const lida = await ate(cliente, ["pronta", "erro", "incerta"], 120_000, jaLida ? 0 : passoMs);
    if (!lida || lida.fase !== "pronta" || String(lida.partida) !== partida) {
      return { ok: false, texto: `Não devolvi os pontos: não consegui ler a partida ${partida}. Use Devolver RP.` };
    }
    // só se o time do reportante perdeu: o RP do reportante na partida caiu. Subiu, ou ele não aparece: não devolve nada
    const dele = lida.jogadores.find((j) => String(j.id) === reportante);
    if (!dele) return { ok: true, texto: "Pontos não devolvidos: o reportante não aparece nesta partida." };
    if (dele.pontos === null) return { ok: false, texto: "Pontos não devolvidos: não consegui ver o RP do reportante. Use Devolver RP." };
    if (dele.pontos >= 0) return { ok: true, texto: "Pontos não devolvidos: o time do reportante ganhou." };
    const quantidades: Record<string, number> = {};
    for (const j of lida.jogadores) {
      if (j.time === dele.time && j.sugestao && !excluir.includes(String(j.id)) && Number.isInteger(j.sugestao) && Math.abs(j.sugestao) <= lida.limite) quantidades[j.id] = j.sugestao;
    }
    if (!Object.keys(quantidades).length) return { ok: true, texto: "Pontos não devolvidos: ninguém do time do reportante a receber." };
    await enviarRp(cliente, { partida, quantidades, motivo: "" });
    const fim = await ate(cliente, ["terminou", "erro", "incerta"], 300_000, passoMs);
    if (fim?.fase === "terminou") {
      return { ok: true, texto: `Pontos da partida devolvidos (o time do reportante perdeu): ${fim.resumo?.sucesso ?? Object.keys(quantidades).length} jogador(es).` };
    }
    return { ok: false, texto: "Resultado incerto ao devolver os pontos: confira na GC antes de repetir." };
  } catch {
    return { ok: false, texto: "Não consegui devolver os pontos: confira na GC antes de repetir." };
  }
}
