import { AcaoIndisponivel, ErroApi, SemSessao, type ClienteApi } from "../api";

// Ferramentas do Replay (passo 4): app_unico/secoes/ferramentas_replay/LEIAME.md. Prévia e diagnóstico são leitura;
// apagar é AÇÃO (token `acao` de uso único, pedido em /api/acao/preparar; até o passo 8 tudo responde 501 e nada é
// apagado). A tela nunca manda caminho: só os ids da prévia e o `previa_id`; o servidor recalcula tudo.

export type EstadoReplay = "fechado" | "aberto" | "ilegivel";
export type ItemDemo = { id: string; nome?: string; mb: number; motivo: string };
export type ItemPartida = { id: string; mb: number; motivo: string };
export type PreviaAntigos = { replay_classico: EstadoReplay; previa_id: string; total_mb: number; demos: ItemDemo[];
  partidas: ItemPartida[]; bloqueadas_sem_resumo: string[] };
export type PartidaSemana = { id: string; decidida: boolean; ocupada: boolean; demo_mb: number; replay_mb: number; apagara: boolean };
export type PreviaSemana = { replay_classico: EstadoReplay; semana: string; previa_id: string; mb_total: number; partidas: PartidaSemana[];
  bloqueadas_sem_resumo: string[]; sem_veredito: number; ocupadas: number; mb_decididas: number; mb_sem_veredito: number;
  soltas: number; mb_soltas: number; com_sem_veredito: boolean; com_soltas: boolean };
export type Diagnostico = { partida: string; texto: string; linhas: string[] };

export function ferramentas(cliente: ClienteApi) {
  const ler = <T>(rota: string, p: Record<string, unknown> = {}) => cliente.ler<T>(`/api/ferramentas_replay/${rota}`, p);
  /** Ação em dois passos: pede o token de uso único e só então chama a rota de ação. Hoje: 501 (AcaoIndisponivel). */
  const agir = async <T>(rota: string, params: Record<string, unknown>) => {
    const prep = await cliente.ler<{ token?: unknown }>("/api/acao/preparar", { secao: "ferramentas_replay", rota, params });
    if (typeof prep.token !== "string" || !prep.token) throw new AcaoIndisponivel();
    return cliente.agir<T>(`/api/ferramentas_replay/${rota}`, params, prep.token);
  };
  return {
    estado: () => ler<{ replay_classico: EstadoReplay; ocupadas: string[] }>("estado"),
    antigosPrevia: () => ler<PreviaAntigos>("antigos_previa"),
    antigosApagar: (demos: string[], partidas: string[], previa_id: string) => agir("antigos_apagar", { demos, partidas, previa_id }),
    semanaPrevia: (semana: string, com_sem_veredito: boolean, com_soltas: boolean) =>
      ler<PreviaSemana>("semana_previa", { semana, com_sem_veredito, com_soltas }),
    semanaLimpar: (semana: string, com_sem_veredito: boolean, com_soltas: boolean, previa_id: string) =>
      agir("semana_limpar", { semana, com_sem_veredito, com_soltas, previa_id }),
    diagnostico: (partida: string) => ler<Diagnostico>("diagnostico", { partida }),
  };
}

export function mensagemFerramenta(e: unknown): string {
  if (e instanceof AcaoIndisponivel) return "Apagar ainda não está ligado no app novo (passo 8). Nada foi apagado. Use a limpeza do Replay clássico por enquanto.";
  if (e instanceof SemSessao) return "A sessão terminou. Abra o app de novo pelo atalho.";
  if (e instanceof ErroApi) {
    const m: Record<string, string> = {
      previa_mudou: "Os arquivos mudaram desde a prévia. Veja a prévia de novo antes de apagar.",
      item_fora_da_previa: "Algum item não está mais na prévia. Veja a prévia de novo.",
      nada_selecionado: "Escolha pelo menos um item.",
      replay_classico_ilegivel: "Não consegui saber se o Replay clássico está gerando algo. Por segurança, nada foi apagado.",
      replay_ausente: "O Replay não está neste PC.",
      semana_invalida: "Semana inválida.",
      semana_nao_encontrada: "Não achei essa semana.",
      partida_invalida: "Digite o número da partida.",
      partida_ilegivel: "Não consegui ler essa partida.",
      escopo_invalido: "Esta ação não foi liberada. Nada foi apagado.",
    };
    return m[e.codigo] ?? "Não consegui fazer isso agora. Nada foi apagado.";
  }
  return "Não consegui falar com o app.";
}

export const mb = (n: number) => `${(Number(n) || 0).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;
