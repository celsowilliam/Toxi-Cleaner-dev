import { useMemo, useState } from "react";
import type { ClienteApi } from "../api";
import { useCliente } from "../contexto";
import { RespostaEstranha, mensagemErro, useLeituraDaChave } from "../reports/dados";
import Resolver from "../reports/Resolver";
import { smurf } from "../smurf/dados";
import { Atualizar, Erro, Lendo } from "../toxi/comum";
import { mensagemToxi, toxicidade, type CasoDaFila } from "../toxi/dados";

// Punir > Fila: todos os casos de toxicidade em revisão (de qualquer dia), cada um resolvido aqui mesmo (Resolver), e o
// caso de smurf aberto. A lista só mostra número do caso, data, letras e contagem de contas.

export default function TelaFila() {
  const cliente = useCliente();
  const [vez, setVez] = useState(0);
  if (!cliente) return <div className="tela-hist"><p className="aviso-fonte" role="status">Abra pelo app para ver a fila.</p></div>;
  return (
    <div className="tela-hist">
      <div><Atualizar aoClicar={() => setVez((v) => v + 1)} /></div>
      <section className="detalhe" aria-label="Toxicidade">
        <h3 className="hist-titulo">Toxicidade: casos em revisão manual</h3>
        <Toxicidade key={vez} cliente={cliente} />
      </section>
      <section className="detalhe" aria-label="Smurf">
        <h3 className="hist-titulo">Smurf</h3>
        <Smurf key={vez} cliente={cliente} />
        <p className="texto-2 pequeno"><a href="#/smurf/comparar">Ver o caso de smurf aberto</a> · <a href="#/smurf/pares">Pares do EMAC</a></p>
        <p className="texto-3 pequeno">Punir smurf está desligado no app novo: use o Clássico.</p>
      </section>
    </div>
  );
}

function Toxicidade({ cliente }: { cliente: ClienteApi }) {
  const api = useMemo(() => toxicidade(cliente), [cliente]);
  const lida = useLeituraDaChave(() => api.fila(), "fila", mensagemToxi);
  const [aberto, setAberto] = useState<CasoDaFila | null>(null);
  if (lida.carregando) return <Lendo />;
  if (lida.erro || !lida.dados) return <Erro texto={lida.erro ?? "Não consegui ler."} />;
  const { casos, semNumero } = lida.dados;
  // o texto que veio no lugar do número não é mostrado: só a contagem
  const foraDaLista = semNumero > 0 && <Erro texto={`${semNumero === 1 ? "1 caso ficou" : `${semNumero} casos ficaram`} fora da lista: não li o número do report. Confira no Clássico.`} />;
  if (!casos.length) return foraDaLista || <p className="texto-2" role="status">Nenhum caso em revisão manual.</p>;
  return (
    <>
      {foraDaLista}
      <table className="tabela">
        <thead><tr><th>Report</th><th>Data</th><th>Jogadores</th><th></th></tr></thead>
        <tbody>
          {casos.map((c) => (
            <tr key={c.caso}>
              <td className="mono">#{c.numero}</td>
              <td>{c.data.slice(0, 10) || "Sem data"}</td>
              <td>{c.estado === "ok" ? c.letras.join(", ") : "Não consegui ler os jogadores"}</td>
              <td>
                <button type="button" className="botao" aria-label={`Resolver o caso ${c.numero}`} aria-expanded={aberto?.caso === c.caso}
                        onClick={() => setAberto((a) => (a?.caso === c.caso ? null : c))}>Resolver</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {aberto && <Resolver key={aberto.caso} cliente={cliente} pedido={{ caso: aberto.caso, numero: aberto.numero }} aoFechar={() => setAberto(null)} />}
    </>
  );
}

/** Quantas contas tem o caso de smurf aberto (0 = nenhum). Estado que não se reconhece é erro, não "nenhum". */
async function lerCasoSmurf(cliente: ClienteApi): Promise<{ lendo: boolean; contas: number }> {
  const foto = await smurf(cliente).estadoPar();
  if (foto?.estado === "parado") return { lendo: false, contas: 0 };
  if (foto?.estado === "buscando") return { lendo: true, contas: 0 };
  if (foto?.estado !== "pronto" || !Array.isArray(foto.steams)) throw new RespostaEstranha();
  const contas = foto.steams.filter(Boolean).length;
  return { lendo: false, contas: contas >= 2 ? contas : 0 };
}

function Smurf({ cliente }: { cliente: ClienteApi }) {
  const lido = useLeituraDaChave(() => lerCasoSmurf(cliente), "smurf",
    (e) => `Não consegui ler o caso de smurf. ${mensagemErro(e)}`);
  if (lido.carregando) return <Lendo />;
  if (lido.erro || !lido.dados) return <Erro texto={lido.erro ?? "Não consegui ler o caso de smurf."} />;
  const { lendo, contas } = lido.dados;
  return (
    <p className="texto-2" role="status">
      {lendo ? "As contas do caso ainda estão sendo lidas."
        : contas ? `Há um caso de smurf aberto, com ${contas} contas.` : "Nenhum caso de smurf aberto."}
    </p>
  );
}
