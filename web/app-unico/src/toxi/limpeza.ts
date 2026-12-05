import { useCallback, useEffect, useState } from "react";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { CONFIRMACAO } from "../reports/acaoReal";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Limpar Toxi de verdade (CONTRATO_TOXI_F2_B4.md, seção `limpar_toxi`): iniciar, estado e parar. Quem limpa é o motor,
// no Python, um report por vez; a tela só pede, acompanha e para. Nunca repete sozinha.

const ESTADOS = ["parado", "rodando", "parando", "terminou", "parou", "incerta", "erro"] as const;
export type Limpeza = {
  estado: (typeof ESTADOS)[number]; data: string | null; feitos: number; parou_em: string | null; motivo: string | null;
  ultimo_dia_gravado: boolean | null;
};
export const emCurso = (l: Limpeza) => l.estado === "rodando" || l.estado === "parando";
export const INTERVALO_LIMPEZA_MS = 2000;

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const DATA = /^\d{2}\/\d{2}\/\d{4}$/;

async function lerEstado(cliente: ClienteApi): Promise<Limpeza> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/estado", {});
  if (!obj(r) || !(ESTADOS as readonly string[]).includes(r.estado as string)
      || !(r.data === null || (typeof r.data === "string" && DATA.test(r.data)))
      || !Number.isInteger(r.feitos) || (r.feitos as number) < 0
      || !(r.parou_em === null || (typeof r.parou_em === "string" && /^c_[A-Za-z0-9_-]{16,64}$/.test(r.parou_em)))
      || !(r.motivo === null || typeof r.motivo === "string")
      || !(r.ultimo_dia_gravado === null || typeof r.ultimo_dia_gravado === "boolean")
      || (r.estado !== "parado" && r.data === null)) throw new RespostaEstranha();
  return r as unknown as Limpeza;
}

/** Começa a limpar `data` (dd/mm/aaaa). A confirmação vai a cada início, e só depois de o staff marcar. */
export async function iniciar(cliente: ClienteApi, data: string): Promise<void> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/iniciar", { data, quantidade_maxima: null, confirmacao: CONFIRMACAO });
  if (!obj(r) || r.iniciado !== true) throw new RespostaEstranha();
}

export async function parar(cliente: ClienteApi): Promise<void> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/parar", {});
  if (!obj(r) || r.parando !== true) throw new RespostaEstranha();
}

const MENSAGENS: Record<string, string> = {
  ja_rodando: "Já há uma limpeza rodando.",
  motor_indisponivel: "O motor de limpeza não está disponível: nada foi feito.",
  data_invalida: "Data inválida: nada foi feito.",
  campos_invalidos: "O pedido foi recusado: nada foi feito.",
  quantidade_invalida: "O pedido foi recusado: nada foi feito.",
  confirmacao_ausente: "O pedido foi recusado: faltou a confirmação. Nada foi feito.",
  nada_rodando: "Não há limpeza rodando.",
};

/** Recusa conhecida do app = nada começou. Qualquer outra falha: não dá para jurar, manda conferir o andamento. */
export function mensagemIniciar(e: unknown): string {
  if (e instanceof AcaoIndisponivel) return "A limpeza está indisponível neste PC: nada foi feito.";
  if (e instanceof ErroApi && e.status < 500) return MENSAGENS[e.codigo] ?? "O pedido foi recusado: nada foi feito.";
  if (e instanceof ErroApi && MENSAGENS[e.codigo]) return MENSAGENS[e.codigo];
  if (e instanceof ErroApi || e instanceof RespostaEstranha) return "Não sei se a limpeza começou: veja o andamento antes de pedir de novo.";
  return `${mensagemErro(e)} Veja o andamento antes de pedir de novo.`;
}

export function mensagemParar(e: unknown): string {
  if (e instanceof ErroApi) return MENSAGENS[e.codigo] ?? "Não consegui pedir a parada.";
  return "Não consegui pedir a parada.";
}

/** O andamento: lê ao abrir e repete enquanto a limpeza roda (ou enquanto não conseguir ler). */
export function useLimpeza(cliente: ClienteApi, intervaloMs = INTERVALO_LIMPEZA_MS) {
  const [lido, setLido] = useState<{ dados?: Limpeza; erro?: boolean }>({});
  const [vez, setVez] = useState(0);
  useEffect(() => {
    let vivo = true;
    let relogio: number | undefined;
    const ler = () => {
      lerEstado(cliente).then((dados) => {
        if (!vivo) return;
        setLido({ dados });
        if (emCurso(dados)) relogio = window.setTimeout(ler, intervaloMs);
      }, () => {
        if (!vivo) return;
        setLido({ erro: true });
        relogio = window.setTimeout(ler, intervaloMs);
      });
    };
    setLido({});                                     // depois de um pedido, o estado velho não vale
    ler();
    return () => { vivo = false; window.clearTimeout(relogio); };
  }, [cliente, intervaloMs, vez]);
  const reler = useCallback(() => setVez((v) => v + 1), []);
  return { ...lido, vez, reler };
}
