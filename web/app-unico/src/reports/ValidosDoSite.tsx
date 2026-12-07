import { useMemo, useState, type ReactNode } from "react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { Erro } from "../toxi/comum";
import { mensagemToxi, toxicidade, type CasoDaFila } from "../toxi/dados";
import { useLeituraDaChave } from "./dados";
import Resolver from "./Resolver";

// Reports por semana: os reports do SITE que o robô não decidiu sozinho entram como Válidos, com o motivo, um por número.
// São outra coisa que os reports do jogo (.report) da planilha, por isso ficam num bloco à parte. Nada vai para a planilha.

const dois = (n: number) => String(n).padStart(2, "0");
const curta = (d: Date) => `${dois(d.getDate())}/${dois(d.getMonth() + 1)}`;

/** "Semana de 30/11 a 06/12" (segunda a domingo) da data "dd/mm/aaaa" do report. */
export function semanaDe(data: string): string {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})/.exec(data);
  if (!m) return "Sem data";
  const dia = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  const desde = dia.getDate() - ((dia.getDay() + 6) % 7);
  const segunda = new Date(dia.getFullYear(), dia.getMonth(), desde);
  const domingo = new Date(dia.getFullYear(), dia.getMonth(), desde + 6);
  return `Semana de ${curta(segunda)} a ${curta(domingo)}`;
}

export default function ValidosDoSite() {
  const cliente = useCliente();
  return cliente ? <Bloco cliente={cliente} /> : null;
}

/** Sem nada para conferir o bloco não aparece; erro de leitura sempre aparece. */
function Bloco({ cliente }: { cliente: ClienteApi }) {
  const [vez, setVez] = useState(0);
  const api = useMemo(() => toxicidade(cliente), [cliente]);
  const lida = useLeituraDaChave(() => api.fila(), `fila|${vez}`, mensagemToxi);
  const [aberto, setAberto] = useState<CasoDaFila | null>(null);
  if (lida.carregando) return null;
  const caixa = (miolo: ReactNode) => (
    <section className="detalhe" aria-label="Reports do site válidos">
      <div className="detalhe-topo">
        <h3 className="hist-titulo">Reports do site: válidos para conferir</h3>
        <button type="button" className="botao" onClick={() => { setAberto(null); setVez((v) => v + 1); }}>Atualizar os do site</button>
      </div>
      {miolo}
    </section>
  );
  if (lida.erro || !lida.dados) return caixa(<Erro texto={lida.erro ?? "Não consegui ler."} />);
  const { casos, semNumero } = lida.dados;
  // o texto que veio no lugar do número não é mostrado: só a contagem
  const foraDaLista = semNumero > 0 && <Erro texto={`${semNumero === 1 ? "1 caso ficou" : `${semNumero} casos ficaram`} fora da lista: não li o número do report. Confira no site.`} />;
  if (!casos.length) return foraDaLista ? caixa(foraDaLista) : null;
  const semanas = [...new Set(casos.map((c) => semanaDe(c.data)))];       // já vêm do mais novo para o mais antigo
  return caixa(
    <>
      {foraDaLista}
      {semanas.map((s) => (
        <div key={s}>
          <h4>{s}</h4>
          <table className="tabela" aria-label={s}>
            <thead><tr><th>Report</th><th>Data</th><th>Resultado</th><th>Motivo</th><th></th></tr></thead>
            <tbody>
              {casos.filter((c) => semanaDe(c.data) === s).map((c) => (
                <tr key={c.caso}>
                  <td className="mono">#{c.numero}</td>
                  <td>{c.data.slice(0, 10) || "Sem data"}</td>
                  <td>Válido</td>
                  <td><span className="selo">{c.etiqueta}</span></td>
                  <td>
                    <button type="button" className="botao" aria-label={`Resolver o caso ${c.numero}`} aria-expanded={aberto?.caso === c.caso}
                            onClick={() => setAberto((a) => (a?.caso === c.caso ? null : c))}>Resolver</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      {aberto && <Resolver key={aberto.caso} cliente={cliente} pedido={{ caso: aberto.caso, numero: aberto.numero }} aoFechar={() => setAberto(null)} />}
    </>
  );
}
