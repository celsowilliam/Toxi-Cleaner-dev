import { LoaderCircle } from "lucide-react";
import { ErroApi, type ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { RespostaEstranha, mensagemErro, useLeituraDaChave } from "../reports/dados";

// Punir > Ações incertas (M1), SÓ LEITURA: app_unico/secoes/acoes_pendentes. Na tela, só número do report, letras, tipo
// e hora; resposta com qualquer outra coisa é erro. Resolver é ação real e está desligado: os botões não fazem nada.

// os tipos de toxigarga_core/acoes/donos.py. Tipo novo lá precisa entrar aqui: senão a tela recusa a lista.
const TIPOS: Record<string, string> = {
  "toxi.punir": "Punir (Toxi)", "toxi.resultado": "Resultado do report", "toxi.devolver_rp": "Devolver RP", "garga.punir": "Punir (Garga)", "smurf.punir": "Punir (Smurf)",
  "garga.placar": "Corrigir número do placar", "garga.planilha": "Enviar para a planilha", "emac.marcar": "Marcar Sim/Não no EMAC",
  "replay.planilha": "Gravar na planilha (Replay)", "replay.drive": "Enviar ao Drive (Replay)", "replay.apagar": "Apagar arquivos (Replay)",
};
// letras por tipo: no Toxi até 6 jogadores; no Garga e nos demais até 12 contas (A a L). R = denunciante
const letraDoTipo = (tipo: string) => (tipo.startsWith("toxi.") ? /^[A-FR]$/ : /^[A-LR]$/);

type Pendente = { id: number; tipo: string; numero: string; letras: string[]; desde: string };
const CHAVES = ["id", "tipo", "numero", "letras", "desde"];

/** Objeto com exatamente estas chaves. */
function exato(v: unknown, chaves: string[]): v is Record<string, unknown> {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
  const k = Object.keys(v);
  return k.length === chaves.length && chaves.every((c) => k.includes(c));
}

function valida(p: unknown): boolean {
  if (!exato(p, CHAVES)) return false;
  const { id, tipo, numero, letras, desde } = p;
  return Number.isInteger(id)
    && typeof tipo === "string" && Object.prototype.hasOwnProperty.call(TIPOS, tipo)
    && typeof numero === "string" && /^\d{0,12}$/.test(numero)
    && Array.isArray(letras) && letras.every((l, n) => typeof l === "string" && letraDoTipo(tipo).test(l) && (n === 0 || letras[n - 1] < l))
    && typeof desde === "string" && /^\d{2}\/\d{2} \d{2}:\d{2}$/.test(desde);
}

export async function lerPendentes(cliente: ClienteApi): Promise<Pendente[]> {
  const r = await cliente.ler<unknown>("/api/acoes_pendentes/lista", {});
  if (!exato(r, ["pendentes"]) || !Array.isArray(r.pendentes) || !r.pendentes.every(valida)) throw new RespostaEstranha();
  const lista = r.pendentes as Pendente[];
  if (new Set(lista.map((p) => p.id)).size !== lista.length) throw new RespostaEstranha();
  return lista;
}

function mensagem(e: unknown): string {
  if (e instanceof ErroApi) return e.status === 503 ? "Não consegui ler o registro. Confira no site." : "Erro de leitura.";
  return mensagemErro(e);
}

export default function TelaIncertas() {
  const cliente = useCliente();
  return (
    <div className="tela-hist">
      {cliente ? <Lista cliente={cliente} /> : <p className="aviso-fonte" role="status">Abra pelo app para ver as ações incertas.</p>}
    </div>
  );
}

function Lista({ cliente }: { cliente: ClienteApi }) {
  const lida = useLeituraDaChave(() => lerPendentes(cliente), "incertas", mensagem);
  if (lida.carregando) return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
  if (lida.erro || !lida.dados) return <p className="faixa-erro" role="alert">{lida.erro ?? "Erro de leitura."}</p>;
  if (!lida.dados.length) return <p className="aviso-fonte" role="status">Nenhuma ação incerta.</p>;
  return (
    <>
      <p className="texto-2 pequeno">Resolver ainda não está ligado; confira no site.</p>
      <article className="detalhe">
        <table className="tabela">
          <thead><tr><th>Report</th><th>Letras</th><th>Tipo</th><th>Hora</th><th>Resolver</th></tr></thead>
          <tbody>
            {lida.dados.map((p) => (
              <tr key={p.id}>
                <td>{p.numero || "Sem número"}</td>
                <td>{p.letras.map((l) => l === "R" ? "Denunciante" : l).join(", ") || "Não registradas"}</td>
                <td>{TIPOS[p.tipo]}</td>
                <td>{p.desde}</td>
                <td><button className="botao" disabled>Foi aplicada</button>{" "}<button className="botao" disabled>Não foi aplicada</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </article>
    </>
  );
}
