import { useEffect, useRef, useState } from "react";
import { ErroApi, type ClienteApi } from "../api";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// config_garga (CONTRATO_PUNIR.md): preferências do Garga, pasta dos logs e conexão com a equipe. Tudo vale só neste PC.
// O código da equipe só vai; nunca volta nem fica guardado na tela.

export type Equipe = { conectada: boolean; gcid: string; nome: string };
export type Preferencias = { invisivel: boolean; admin_id: string; planilha: string; planilhas: string[] };
export type Config = Preferencias & { equipe: Equipe };

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const preferencias = (r: unknown): r is Preferencias => obj(r) && typeof r.invisivel === "boolean"
  && typeof r.admin_id === "string" && Array.isArray(r.planilhas) && r.planilhas.every((p) => typeof p === "string")
  && typeof r.planilha === "string" && r.planilhas.includes(r.planilha);
const equipe = (e: unknown): e is Equipe => obj(e) && typeof e.conectada === "boolean" && typeof e.gcid === "string"
  && typeof e.nome === "string";

export function configGarga(cliente: ClienteApi) {
  const ir = (rota: string, corpo: Obj = {}) => cliente.ler<unknown>(`/api/config_garga/${rota}`, corpo);
  const daEquipe = (r: unknown, conectada: boolean): Equipe => {
    if (!obj(r) || !equipe(r.equipe) || r.equipe.conectada !== conectada) throw new RespostaEstranha();
    return r.equipe;
  };
  return {
    ler: async (): Promise<Config> => {
      const r = await ir("ler");
      if (!preferencias(r) || !equipe((r as unknown as Obj).equipe)) throw new RespostaEstranha();
      return r as Config;
    },
    /** Só o que mudou. A resposta tem de mostrar o valor pedido: o que não voltou igual não foi salvo. */
    salvar: async (mudou: Partial<Pick<Preferencias, "invisivel" | "admin_id" | "planilha">>): Promise<Preferencias> => {
      const r = await ir("salvar", mudou);
      if (!preferencias(r) || !Object.entries(mudou).every(([k, v]) => (r as unknown as Obj)[k] === v)) throw new RespostaEstranha();
      return r;
    },
    abrirLogs: async (): Promise<void> => {
      const r = await ir("abrir_logs");
      if (!obj(r) || r.aberta !== true) throw new RespostaEstranha();
    },
    conectar: async (codigo: string, gcid: string, nome: string) => daEquipe(await ir("equipe_conectar", { codigo, gcid, nome }), true),
    desconectar: async () => daEquipe(await ir("equipe_desconectar", { confirmar: true }), false),
  };
}

const MENSAGENS: Record<string, string> = {
  nao_consegui_ler: "Não consegui ler as preferências deste PC.",
  nao_consegui_gravar: "Não consegui gravar: confira antes de contar com a mudança.",
  nao_consegui_abrir: "Não consegui abrir a pasta dos logs.",
  admin_invalido: "O ID de admin tem só números e não começa com zero.",
  planilha_invalida: "Escolha uma planilha da lista.",
  identidade_invalida: "Confira o GCID e o nome.",
  codigo_vazio: "Cole o código da equipe.",
  codigo_invalido: "O código não está no formato esperado.",
  codigo_recusado: "O servidor da equipe recusou o código.",
  servidor_nao_configurado: "O servidor da equipe não está configurado neste PC.",
  sem_internet: "Sem internet: não consegui conferir o código.",
  nao_consegui_conectar: "Não consegui conectar à equipe.",
};
export function mensagemConfig(e: unknown): string {
  if (e instanceof ErroApi) return MENSAGENS[e.codigo] ?? "Não consegui falar com o app.";
  return mensagemErro(e);
}

/** "Navegador escondido" das telas de punição: começa no Modo fantasma salvo, sem passar por cima do que o staff marcou. */
export function useFantasma(cliente: ClienteApi) {
  const [valor, setValor] = useState(false);
  const [erro, setErro] = useState(false);
  const mexeu = useRef(false);
  useEffect(() => {
    let vivo = true;
    configGarga(cliente).ler().then((c) => { if (vivo && !mexeu.current) setValor(c.invisivel); },
                                    () => { if (vivo) setErro(true); });
    return () => { vivo = false; };
  }, [cliente]);
  const mudar = (v: boolean) => { mexeu.current = true; setValor(v); };
  return { invisivel: valor, mudar, erro };
}

export const SEM_FANTASMA = "Não li o modo fantasma salvo.";
