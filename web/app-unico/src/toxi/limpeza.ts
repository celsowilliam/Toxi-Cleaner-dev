import { useCallback, useEffect, useState } from "react";
import { AcaoIndisponivel, ErroApi, type ClienteApi } from "../api";
import { CONFIRMACAO } from "../reports/acaoReal";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Limpar Toxi de verdade (CONTRATO_TOXI_F2_B4.md, seção `limpar_toxi`): iniciar, estado e parar. Quem limpa é o motor,
// no Python, um report por vez; a tela só pede, acompanha e para. Nunca repete sozinha.

const ESTADOS = ["parado", "rodando", "pausado", "parando", "terminou", "parou", "incerta", "erro"] as const;
export type Limpeza = {
  estado: (typeof ESTADOS)[number]; data: string | null; feitos: number; parou_em: string | null; motivo: string | null;
  ultimo_dia_gravado: boolean | null; reports?: string[]; drive_sem_login?: boolean; analise?: boolean; cards?: CardAnalise[];
};
export type CardAnalise = { numero: string; grupo: "valido" | "invalido" | "revisao"; motivo: string; caso?: string; partida?: string; sem_demo?: boolean };
export const emCurso = (l: Limpeza) => l.estado === "rodando" || l.estado === "pausado" || l.estado === "parando";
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
      || !(r.reports === undefined || (Array.isArray(r.reports) && r.reports.every((n) => typeof n === "string" && /^\d{1,12}$/.test(n))))
      || (r.estado !== "parado" && r.data === null)) throw new RespostaEstranha();
  return r as unknown as Limpeza;
}

/**
 * A inicial do staff (1 a 8 letras), tirada do nome que já está guardado: o da equipe em Configurações > Garga e, sem ele,
 * o do quadro do time. Nunca se pergunta; sem nome guardado devolve "".
 */
/** Quem assina o report, como no antigo: o nome salvo na equipe (o primeiro nome), nunca a sigla. */
export async function nomeStaff(cliente: ClienteApi): Promise<string> {
  const primeiro = (n: unknown) => (typeof n === "string" ? n.trim().split(/\s+/)[0] ?? "" : "");
  try {
    const c = await cliente.ler<{ equipe?: { conectada?: unknown; nome?: unknown } }>("/api/config_garga/ler", {});
    if (c?.equipe?.conectada === true && primeiro(c.equipe.nome)) return primeiro(c.equipe.nome);
  } catch { /* tenta o quadro */ }
  try { return primeiro((await cliente.ler<{ nome?: unknown }>("/api/replay/quadro", {}))?.nome); } catch { return ""; }
}

export async function staffGuardado(cliente: ClienteApi): Promise<string> {
  const nomes: string[] = [];
  try {
    const c = await cliente.ler<{ equipe?: { conectada?: unknown; nome?: unknown } }>("/api/config_garga/ler", {});
    if (c?.equipe?.conectada === true && typeof c.equipe.nome === "string") nomes.push(c.equipe.nome);
  } catch { /* tenta o quadro */ }
  try {
    const q = await cliente.ler<{ nome?: unknown }>("/api/replay/quadro", {});
    if (typeof q?.nome === "string") nomes.push(q.nome);
  } catch { /* sem nome */ }
  for (const nome of nomes) {
    const palavras = nome.split(/\s+/).map((p) => p.replace(/[^A-Za-zÀ-ÿ]/g, "")).filter(Boolean);
    const sigla = (palavras.length > 1 ? palavras.slice(0, 8).map((p) => p[0]).join("") : (palavras[0] ?? "").slice(0, 2)).toUpperCase();
    if (/^[A-Za-zÀ-ÿ]{1,8}$/.test(sigla)) return sigla;
  }
  return "";
}

/**
 * Começa a limpar `data` (dd/mm/aaaa) em dois pedidos do servidor: `preparar` (leitura) devolve o token `acao`, de uso único,
 * preso a este pedido; `iniciar` (ação) o usa, com a confirmação. A confirmação do staff vem antes, na tela.
 */
export async function iniciar(cliente: ClienteApi, data: string, staff: string): Promise<void> {
  const corpo = { data, quantidade_maxima: null, staff };
  const p = await cliente.ler<unknown>("/api/limpar_toxi/preparar", corpo);
  if (!obj(p) || typeof p.token !== "string" || !p.token || typeof p.expira_em !== "number" || p.data !== data
      || p.quantidade_maxima !== null || p.confirmacao_exigida !== CONFIRMACAO) throw new RespostaEstranha();
  const r = await cliente.agir<unknown>("/api/limpar_toxi/iniciar", { ...corpo, confirmacao: CONFIRMACAO }, p.token);
  if (!obj(r) || r.iniciado !== true) throw new RespostaEstranha();
}

export async function parar(cliente: ClienteApi): Promise<void> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/parar", {});
  if (!obj(r) || r.parando !== true) throw new RespostaEstranha();
}

export async function pausar(cliente: ClienteApi, retomar: boolean): Promise<void> {
  const r = await cliente.ler<unknown>(`/api/limpar_toxi/${retomar ? "retomar" : "pausar"}`, {});
  if (!obj(r) || r[retomar ? "retomado" : "pausado"] !== true) throw new RespostaEstranha();
}

/** Só lê e classifica os reports do site daquele dia: nada é gravado nem notificado. */
export async function analisarDia(cliente: ClienteApi, data: string): Promise<void> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/analisar", { data });
  if (!obj(r) || r.iniciado !== true) throw new RespostaEstranha();
}

export async function abrirReport(cliente: ClienteApi, numero: string): Promise<void> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/abrir_report", { numero });
  if (!obj(r) || r.aberto !== true) throw new RespostaEstranha();
}

export async function loginDrive(cliente: ClienteApi): Promise<void> {
  const r = await cliente.ler<unknown>("/api/limpar_toxi/login_drive", {});
  if (!obj(r) || r.aberto !== true) throw new RespostaEstranha();
}

const MENSAGENS: Record<string, string> = {
  ja_rodando: "Já há uma limpeza rodando.",
  motor_indisponivel: "O motor de limpeza não está disponível: nada foi feito.",
  data_invalida: "Data inválida: nada foi feito.",
  campos_invalidos: "O pedido foi recusado: nada foi feito.",
  quantidade_invalida: "O pedido foi recusado: nada foi feito.",
  confirmacao_ausente: "O pedido foi recusado: faltou a confirmação. Nada foi feito.",
  staff_invalido: "A inicial do staff não é válida: nada foi feito.",
  pedido_vencido: "O pedido venceu: nada foi feito. Clique em Limpar de novo.",
  pedido_diferente: "O pedido mudou: nada foi feito. Clique em Limpar de novo.",
  token_ja_usado: "Este pedido já foi usado: veja o andamento antes de pedir de novo.",
  registro_indisponivel: "Não consegui ler o registro de ações: nada foi feito.",
  nada_rodando: "Não há limpeza rodando.",
  login_drive_aberto: "Feche a janela de login do Google antes de limpar: nada foi feito.",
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
