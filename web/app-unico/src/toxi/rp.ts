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
