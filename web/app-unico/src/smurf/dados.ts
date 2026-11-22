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
};

export type Forca = "forte" | "medio" | "fraco" | "nenhum";
export type EstadoSinal = "sim" | "nao" | "nao_consegui_ler";
export type Sinal = { id: string; rotulo: string; estado: EstadoSinal; forca?: Forca; porque?: string };
export type FaixaDoPar = { a: string; b: string; faixa: string; forca?: Forca; porque?: string; sinais: Sinal[] };
export type Faixa = { estado: "pronto" | "nao_consegui_ler" | string; porque?: string; pares: FaixaDoPar[] };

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
