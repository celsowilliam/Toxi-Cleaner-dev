import { useCallback, useEffect, useRef, useState } from "react";
import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Replay GC pelo app: app_unico/secoes/replay (contrato no LEIAME.md de lá). O app pede ao Replay GC aberto neste PC.
// Nada aqui pune, grava na planilha, manda ao Drive ou apaga demo.

export type Andamento = {
  id: string; tipo: string; etapa: string; pct: number; pronto: boolean; fim: boolean; erro: string | null; aviso: string | null;
};
export type Estado = {
  pausada: boolean; atual: Andamento | null; fila: { id: string; tipo: string }[]; feitas: Andamento[];
  prontas: Record<string, { com_falas: boolean; sem_log?: boolean }>;
};

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const item = (v: unknown): v is Obj => obj(v) && typeof v.id === "string" && typeof v.tipo === "string";
const andamento = (v: unknown) => item(v) && typeof v.etapa === "string" && typeof v.pct === "number"
  && (v.erro === null || typeof v.erro === "string") && (v.aviso === null || typeof v.aviso === "string");

export function replay(cliente: ClienteApi) {
  return {
    estado: async (): Promise<Estado> => {
      const r = await cliente.ler<unknown>("/api/replay/estado", {});
      if (!obj(r) || r.ok !== true || typeof r.pausada !== "boolean" || !(r.atual === null || andamento(r.atual))
          || !Array.isArray(r.fila) || !r.fila.every(item) || !Array.isArray(r.feitas) || !r.feitas.every(andamento)
          || !obj(r.prontas)) throw new RespostaEstranha();
      return r as unknown as Estado;
    },
    /** Escrita só neste PC (menos o veredito, que também vai para o quadro do time). Só vale se o app responder `ok: true`. */
    mandar: async (rota: string, corpo: Obj): Promise<Obj> => {
      const r = await cliente.ler<unknown>(`/api/replay/${rota}`, corpo);
      if (!obj(r) || r.ok !== true) throw new RespostaEstranha();
      return r;
    },
  };
}
export type ApiReplay = ReturnType<typeof replay>;

const MENSAGENS: Record<string, string> = {
  replay_fechado: "O Replay GC está fechado. Abra pelo atalho do Replay GC e tente de novo.",
  motor_sem_resposta: "O Replay GC não respondeu: não dá para saber se foi feito. Confira a fila antes de repetir.",
  nao_e_o_replay: "Quem respondeu não foi o Replay GC. Feche o outro programa e abra o Replay GC.",
  replay_falhou: "O Replay GC falhou ao fazer isso. Confira a fila antes de repetir.",
  replay_recusou: "O Replay GC recusou o pedido.",
  perfis_repetidos: "Há um perfil repetido.",
  semana_ja_gravada: "Esta semana já foi gravada na planilha.",
  semana_nao_extraida: "Esta semana ainda não foi extraída.",
  semana_na_fila: "A semana está na fila do Replay GC. Espere terminar.",
  semana_vazia: "A semana não tem ninguém para gravar.",
  semana_inexistente: "O Replay GC não tem essa semana.",
  drive_fechado: "Não achei o Google Drive aberto neste PC.",
  sem_voz_pronta: "Nenhuma voz pronta para enviar.",
  comparacao_rodando: "A comparação ainda está rodando.",
  item_na_fila: "Este item está na fila do Replay GC. Espere terminar.",
  item_inexistente: "Este item não existe mais no Replay GC.",
  comparacao_inexistente: "Esta comparação não existe mais.",
  nada_para_apagar: "Não há nada para apagar com essas opções.",
  replay_desatualizado: "Atualize o Replay GC deste PC para usar isto.",
  mensagem_de_outro_jogador: "Há uma mensagem marcada que não é deste jogador.",
  sem_link: "Não achei um link do Drive para esta prova.",
  alvo_invalido: "O pedido foi recusado.",
  navegador_nao_abriu: "Não consegui abrir o navegador deste PC.",
  planilha_desconhecida: "O Replay GC não sabe qual é a planilha dos reports.",
  tela_desatualizada: "O que está na tela mudou no Replay GC. Leia de novo e marque outra vez.",
  jogador_inexistente: "Este jogador não está mais na lista. Leia de novo.",
  nao_existe: "O Replay GC não tem isso. Confira o número ou gere a partida antes.",
  replay_ausente: "O Replay não está neste PC.",
};

export function mensagemReplay(e: unknown): string {
  if (e instanceof ErroApi) {
    return MENSAGENS[e.codigo] ?? (/_invalid[oa]s?$|^campo/.test(e.codigo) ? "O pedido foi recusado: confira os campos." : "Não consegui falar com o Replay GC.");
  }
  return mensagemErro(e);
}

export const INTERVALO_FILA_MS = 2000;

/** Estado da fila do Replay: lê ao montar e repete enquanto houver trabalho. Erro para de repetir (o staff tenta de novo). */
export function useFila(api: ApiReplay | null, intervaloMs = INTERVALO_FILA_MS) {
  const [dados, setDados] = useState<Estado | null>(null);
  const [erro, setErro] = useState("");
  const [vez, setVez] = useState(0);
  const relogio = useRef<number>();
  useEffect(() => {
    if (!api) return undefined;
    let vivo = true;
    const ler = () => {
      api.estado().then((e) => {
        if (!vivo) return;
        setDados(e); setErro("");
        if (e.atual || e.fila.length) relogio.current = window.setTimeout(ler, intervaloMs);
      }, (x) => { if (vivo) { setDados(null); setErro(mensagemReplay(x)); } });
    };
    ler();
    return () => { vivo = false; window.clearTimeout(relogio.current); };
  }, [api, vez, intervaloMs]);
  const reler = useCallback(() => setVez((v) => v + 1), []);
  return { dados, erro, reler };
}

/** Um pedido de escrita por vez: enquanto um não responde, outro clique não sai. */
export function usePedido(depois?: () => void) {
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<{ texto: string; erro: boolean } | null>(null);
  const voando = useRef(false);
  const pedir = useCallback((fazer: () => Promise<unknown>, feito = "") => {
    if (voando.current) return;
    voando.current = true; setOcupado(true); setAviso(null);
    fazer().then(() => { if (feito) setAviso({ texto: feito, erro: false }); },
                 (e) => setAviso({ texto: mensagemReplay(e), erro: true }))
      .finally(() => { voando.current = false; setOcupado(false); depois?.(); });
  }, [depois]);
  return { ocupado, aviso, pedir };
}
