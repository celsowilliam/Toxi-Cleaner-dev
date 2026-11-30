import { useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { ErroApi, type ClienteApi } from "../api";
import { casoValido, soNumeroRuim, type Caso } from "../reports/casoAberto";
import { RespostaEstranha, mensagemErro } from "../reports/dados";

// Limpar em lote (B4) com Quantidade máxima (F2), app_unico/secoes/limpar_lote. Só o planejar existe de verdade: mostra
// a fila (reports em revisão, de todos os dias). Rodar o lote está DESLIGADO: o botão não faz nada e a tela não chama a
// rota de rodar nem a de ação. Um por um, é no "Resolver" de cada card.

export const LOTE_DESLIGADO = "Limpar em lote ainda está desligado no app novo: use o Clássico.";
const QUANTIDADE_MAXIMA = 1000;

type Linha = Pick<Caso, "caso" | "numero" | "letras">;
export type Plano = { quantidade: number | null; total: number; naoLidos: number; fila: Linha[]; semNumero: number };

type Obj = Record<string, unknown>;
const obj = (v: unknown): v is Obj => v !== null && typeof v === "object" && !Array.isArray(v);
const natural = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0;

export async function planejar(cliente: ClienteApi, quantidade: number | null): Promise<Plano> {
  const r = await cliente.ler<unknown>("/api/limpar_lote/planejar", { quantidade_maxima: quantidade });
  if (!obj(r) || r.quantidade_maxima !== quantidade || !natural(r.total) || !natural(r.nao_consegui_ler) || !Array.isArray(r.fila)
      // a fila é o total cortado pela quantidade: maior que o pedido nunca é mostrada
      || r.fila.length !== Math.min(r.total, quantidade ?? r.total)
      || !r.fila.every((x) => obj(x) && Object.keys(x).length === 3
        && (casoValido({ ...x, estado: "ok" }) || soNumeroRuim({ ...x, estado: "ok" })))
      || new Set(r.fila.map((x) => (x as Linha).caso)).size !== r.fila.length) throw new RespostaEstranha();
  const todos = r.fila as Linha[];
  const fila = todos.filter((x) => casoValido({ ...x, estado: "ok" }));
  return { quantidade, total: r.total, naoLidos: r.nao_consegui_ler, fila, semNumero: todos.length - fila.length };
}

function mensagemLote(e: unknown): string {
  if (e instanceof ErroApi) return e.codigo === "quantidade_invalida" ? "A quantidade vai de 1 a 1000." : "Não consegui ler a fila.";
  return mensagemErro(e);
}

export default function Lote({ cliente }: { cliente: ClienteApi | null }) {
  const [texto, setTexto] = useState("");
  const [estado, setEstado] = useState<{ lendo?: boolean; plano?: Plano; erro?: string }>({});
  const vez = useRef(0);
  const limpo = texto.trim();
  const numero = /^\d{1,4}$/.test(limpo) ? Number(limpo) : null;
  // vazio = todos; valor errado nunca vira "todos"
  const ruim = limpo !== "" && (numero === null || numero < 1 || numero > QUANTIDADE_MAXIMA);
  const ver = () => {
    if (!cliente || ruim) return;
    const n = ++vez.current;
    setEstado({ lendo: true });
    planejar(cliente, limpo === "" ? null : numero).then(
      (plano) => { if (n === vez.current) setEstado({ plano }); },
      (e) => { if (n === vez.current) setEstado({ erro: mensagemLote(e) }); });
  };
  const p = estado.plano;
  return (
    <section className="lote" aria-label="Limpar em lote">
      <form className="caso-decidir" onSubmit={(e) => { e.preventDefault(); ver(); }}>
        <label>Quantidade máxima
          <input className="campo mono" inputMode="numeric" maxLength={4} placeholder="todos" value={texto}
                 onChange={(e) => { vez.current += 1; setEstado({}); setTexto(e.target.value); }} />
        </label>
        <button type="submit" className="botao" disabled={!cliente || ruim || !!estado.lendo}>Ver a fila</button>
        <button type="button" className="botao primario" disabled>Limpar</button>
        <span className="texto-2">{LOTE_DESLIGADO}</span>
      </form>
      {ruim && <p className="texto-3 pequeno">Use um número de 1 a 1000, ou deixe vazio para todos.</p>}
      {estado.lendo && <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>}
      {estado.erro && <p className="faixa-erro" role="alert">{estado.erro}</p>}
      {p && (
        <div role="region" aria-label="Fila do lote">
          <p className="texto-2">{p.fila.length} de {p.total} reports em revisão (todos os dias).</p>
          {p.naoLidos > 0 && <p className="semana-aviso">{p.naoLidos} fora da fila: não li os jogadores.</p>}
          {p.semNumero > 0 && <p className="semana-aviso">{p.semNumero} fora da lista: não li o número.</p>}
          {p.fila.length > 0 && (
            <ol className="semana-provas mono">{p.fila.map((x) => <li key={x.caso}>#{x.numero} · {x.letras.join(", ")}</li>)}</ol>
          )}
        </div>
      )}
    </section>
  );
}
