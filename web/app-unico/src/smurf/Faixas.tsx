import { LoaderCircle } from "lucide-react";
import { NOMES_FAIXA, ROTULO_FORCA, forcaDaFaixa, forcaDoSinal, type Faixa, type NomeFaixa } from "./dados";

// As três faixas do Smurf único (formato do Garga): Conta, Jogo e Voz, cada uma com a força (forte, médio, fraco,
// nenhum) e o porquê. A tela não decide: só mostra o que bateu. Sinal sem leitura diz "Não consegui ler", nunca branco.
type Props = { faixas: Partial<Record<NomeFaixa, Faixa | "lendo">> };

export default function Faixas({ faixas }: Props) {
  return (
    <section className="faixas" aria-label="Sinais">
      {(Object.keys(NOMES_FAIXA) as NomeFaixa[]).map((nome) => (
        <CartaoFaixa key={nome} nome={nome} faixa={faixas[nome]} />
      ))}
    </section>
  );
}

function CartaoFaixa({ nome, faixa }: { nome: NomeFaixa; faixa?: Faixa | "lendo" }) {
  const titulo = NOMES_FAIXA[nome];
  if (!faixa || faixa === "lendo") {
    return (
      <div className="faixa" aria-label={`Faixa ${titulo}`}>
        <div className="faixa-topo"><h3>{titulo}</h3></div>
        <p className="lendo pequeno"><LoaderCircle size={14} className="girando" aria-hidden="true" />Lendo...</p>
      </div>
    );
  }
  const par = faixa.pares[0];                       // par da lista: A x B (o Comparar contas com mais pares vem depois)
  const forca = faixa.estado === "pronto" ? forcaDaFaixa(par) : "sem_leitura";
  const porque = (faixa.estado === "pronto" ? par?.porque : faixa.porque) || (forca === "sem_leitura" ? faixa.porque || "Não consegui ler." : "");
  return (
    <div className={`faixa forca-${forca}`} aria-label={`Faixa ${titulo}`}>
      <div className="faixa-topo">
        <h3>{titulo}</h3>
        <span className={`forca forca-${forca}`}>{ROTULO_FORCA[forca]}</span>
      </div>
      {porque && <p className="faixa-porque">{porque}</p>}
      {faixa.estado === "pronto" && par && (
        <ul className="sinais">
          {par.sinais.map((s) => {
            const f = forcaDoSinal(s);
            return (
              <li key={s.id} className={`sinal estado-${s.estado}`}>
                <span className={`ponto forca-${f}`} aria-hidden="true" />
                <span className="sinal-rotulo">{s.rotulo}</span>
                <span className="sinal-valor">
                  {s.estado === "nao_consegui_ler" ? "Não consegui ler" : s.estado === "sim" ? ROTULO_FORCA[f] : "Não bateu"}
                </span>
                {s.porque && <span className="sinal-porque">{s.porque}</span>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
