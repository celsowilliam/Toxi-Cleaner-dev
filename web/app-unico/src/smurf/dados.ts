import { ErroApi, type ClienteApi } from "../api";

// Formato das rotas de LEITURA do Smurf (Garga, app_unico/secoes/smurf/api.py). Tudo é POST /api/smurf/<rota> com o
// token `ler`. Nenhuma rota daqui pune ou marca: punir/marcar só no passo 8 (hoje 501).

export type Par = { id: number; steam_a: string; steam_b: string };
export type EstadoLeitura = "parado" | "buscando" | "pronto" | "erro";

export type FotoPares = {
  estado: EstadoLeitura; mensagem?: string; pagina?: number; lidos?: number; pares: Par[]; vistos?: string[];
};

export type Conta = {
  steam?: string;
  emac?: Record<string, unknown> | null;
  perfil_publico?: Record<string, unknown> | null;
  admin?: Record<string, unknown> | null;
  falhas?: string[];
  lido_em?: string;
};

export type FotoPar = {
  estado: EstadoLeitura; mensagem?: string; id?: number | null; steams?: string[]; contas?: Record<string, Conta>;
  marca?: string;               // identifica o par lido, sem Steam: é o que vai no pedido de punição
};

export type Forca = "forte" | "medio" | "fraco" | "nenhum";
export type EstadoSinal = "sim" | "nao" | "nao_consegui_ler";
export type Sinal = { id: string; rotulo: string; estado: EstadoSinal; forca?: Forca; porque?: string };
export type FaixaDoPar = { a: string; b: string; faixa: string; forca?: Forca; porque?: string; sinais: Sinal[] };
export type Faixa = { estado: "pronto" | "nao_consegui_ler" | string; porque?: string; pares: FaixaDoPar[] };

// Voz (Replay, app_unico/secoes/smurf_voz): comparações das contas da ficha aberta, por LETRA. Criar/baixar é ação
// (501 até o passo 8): esta tela só mostra o que já existe e toca o áudio pela URL que o servidor monta (token arquivo).
export type PartidaVoz = { lobby?: string; data?: string; mapa?: string; estado?: string; msg?: string; codigo?: string;
  segundos?: number; pode_estar_vencida?: boolean };
export type PerfilVoz = { letra: string; estado?: string; tem_audio?: boolean; msg?: string; partidas?: PartidaVoz[] };
export type ComparacaoVoz = { id: string; criada?: number; rodando?: boolean; expira_em_s?: number; expirada?: boolean; perfis: PerfilVoz[] };
export type Voz = { comparacoes: ComparacaoVoz[] } | { erro: string };

export const NOMES_FAIXA = { conta: "Conta", jogo: "Jogo", voz: "Voz" } as const;
export type NomeFaixa = keyof typeof NOMES_FAIXA;

export function smurf(cliente: ClienteApi) {
  const ler = <T>(rota: string, params: Record<string, unknown> = {}) => cliente.ler<T>(`/api/smurf/${rota}`, params);
  return {
    buscarPares: (p: { desde: string; ate: string; hwid: boolean; ip: boolean }) => ler("pares_buscar", p),
    estadoPares: () => ler<FotoPares>("pares_estado"),
    abrirPar: (par: Par) => ler("par_abrir", { id: par.id, steam_a: par.steam_a, steam_b: par.steam_b }),
    estadoPar: () => ler<FotoPar>("par_estado"),
    lerJogo: (steams: string[]) => ler("jogo_ler", { steams }),
    cancelar: () => ler("cancelar"),
    estadoJogo: () => ler<{ estado: EstadoLeitura; mensagem?: string }>("jogo_estado"),
    abrirComparar: (entradas: string[]) => ler("comparar_abrir", { entradas }),
    vozEstado: async (): Promise<Voz> => {
      try {
        const r = await cliente.ler<{ comparacoes?: ComparacaoVoz[] }>("/api/smurf_voz/estado", { da_ficha: true });
        return { comparacoes: Array.isArray(r.comparacoes) ? r.comparacoes : [] };
      } catch (e) {
        return { erro: e instanceof ErroApi ? e.codigo : "falhou" };
      }
    },
    /** URL do áudio (só /arquivo/<id>?t=...): o servidor emite o token `arquivo` preso ao caso, por 10 min. */
    vozAudio: async (comparacao: string, letra: string, nome = "perfil"): Promise<string> => {
      const r = await cliente.ler<{ url?: unknown }>("/api/smurf_voz/audio", { da_ficha: true, comparacao, letra, nome });
      const url = typeof r.url === "string" ? r.url : "";
      if (!/^\/arquivo\/[A-Za-z0-9_-]{8,64}\?t=[A-Za-z0-9_.-]+$/.test(url)) throw new Error("audio_sem_url");
      return url;
    },
    faixa: async (nome: NomeFaixa): Promise<Faixa> => {
      try {
        return await ler<Faixa>(`${nome}_faixa`);
      } catch (e) {
        // rota ainda não ligada: a faixa diz que não leu (nunca fica em branco nem vira "não")
        if (e instanceof ErroApi && e.status === 404) {
          return { estado: "nao_consegui_ler", porque: nome === "voz" ? "A voz chega no passo 2." : "Esta faixa ainda não está ligada.", pares: [] };
        }
        throw e;
      }
    },
  };
}

export const LETRAS = ["A", "B", "C", "D", "E", "F"];
export const MAX_CONTAS = 6;

/** Entradas do Comparar contas: 2 a 6, sem vazio nem repetida, até 300 caracteres cada. Devolve o problema ou "". */
export function problemaEntradas(entradas: string[]): string {
  const cheias = entradas.map((x) => x.trim()).filter(Boolean);
  if (cheias.length < 2) return "Preencha pelo menos 2 contas.";
  if (cheias.length > MAX_CONTAS) return "No máximo 6 contas.";
  if (cheias.some((x) => x.length > 300)) return "Uma das contas está longa demais.";
  if (new Set(cheias.map((x) => x.toLowerCase())).size !== cheias.length) return "Há conta repetida.";
  return "";
}

/** Sinal de horário sobreposto: duas pessoas numa conta (compartilhamento), decisão diferente de smurf. */
export function ehCompartilhamento(s: Sinal): boolean {
  return s.id.startsWith("mesmo_horario") && s.estado === "sim";
}

/** HWID forte basta para abrir o caso. */
export function hwidForte(f: FaixaDoPar | undefined): boolean {
  return Boolean(f?.sinais.some((s) => s.id === "hwid" && s.estado === "sim" && s.forca === "forte"));
}

/** A foto do servidor é deste par? (outra leitura pode ter assumido: nunca mostrar a ficha de outro par) */
export function ehDoPar(par: Par, foto: FotoPar): boolean {
  return foto.id === par.id && Array.isArray(foto.steams) && foto.steams[0] === par.steam_a && foto.steams[1] === par.steam_b;
}

export function forcaDoSinal(s: Sinal): Forca | "sem_leitura" {
  if (s.estado === "nao_consegui_ler") return "sem_leitura";
  return s.forca ?? (s.estado === "sim" ? "medio" : "nenhum");
}

export function forcaDaFaixa(f: FaixaDoPar | undefined): Forca | "sem_leitura" {
  if (!f) return "sem_leitura";
  if (f.forca) return f.forca;
  const ordem: Forca[] = ["forte", "medio", "fraco", "nenhum"];
  const lidas = f.sinais.map(forcaDoSinal).filter((x): x is Forca => x !== "sem_leitura");
  if (!lidas.length) return "sem_leitura";
  return ordem.find((o) => lidas.includes(o)) ?? "nenhum";
}

export const ROTULO_FORCA: Record<Forca | "sem_leitura", string> = {
  forte: "Forte", medio: "Médio", fraco: "Fraco", nenhum: "Nenhum", sem_leitura: "Não consegui ler",
};

/** Período padrão: as últimas 24 h, no formato que o EMAC aceita (AAAA-MM-DDTHH:MM, hora local). */
export function periodoPadrao(agora = new Date()): { desde: string; ate: string } {
  const f = (d: Date) => {
    const z = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`;
  };
  return { desde: f(new Date(agora.getTime() - 24 * 3600 * 1000)), ate: f(agora) };
}

export function periodoValido(desde: string, ate: string): string {
  const ok = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/;
  if (!ok.test(desde) || !ok.test(ate)) return "Preencha as duas datas.";
  if (desde >= ate) return "O começo tem de ser antes do fim.";
  return "";
}
