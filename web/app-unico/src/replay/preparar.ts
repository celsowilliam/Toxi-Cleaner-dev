import type { ClienteApi } from "../api";
import { RespostaEstranha } from "../reports/dados";

// "Abrir sem segunda etapa" (app_unico/secoes/replay/LEIAME.md): um pedido ao abrir a partida faz o Replay ler o chat no
// admin e gerar a voz no que faltar. Pede-se UMA vez; depois é só acompanhar pelas leituras.

export type OQue = "chat" | "voz";
const CHAT = ["lido", "lendo", "erro"] as const;
const VOZ = ["pronta", "na_fila", "gerando", "erro", "parada", "limpa"] as const;
export type Preparo = { chat?: (typeof CHAT)[number]; voz?: (typeof VOZ)[number] };

/** O Replay não tem campo próprio de login: o texto do andamento é que diz. */
export const pedeLogin = (msg: string | null | undefined) => /login/i.test(msg ?? "");

export async function prepararTudo(cliente: ClienteApi, partida: string, oQue: OQue[], deNovo = false): Promise<Preparo> {
  const r = await cliente.ler<Record<string, unknown>>("/api/replay/preparar_tudo",
    { partida, o_que: oQue, ...(deNovo ? { de_novo: true } : {}) });
  if (!r || r.ok !== true || (oQue.includes("chat") && !(CHAT as readonly unknown[]).includes(r.chat))
      || (oQue.includes("voz") && !(VOZ as readonly unknown[]).includes(r.voz))) throw new RespostaEstranha();
  return r as Preparo;
}
