import { LoaderCircle } from "lucide-react";
import { NOMES_FAIXA, ROTULO_FORCA, ehCompartilhamento, forcaDaFaixa, forcaDoSinal, type Faixa, type NomeFaixa } from "./dados";
import type { Faixas3 } from "./leitura";

// As três faixas do Smurf único (formato do Garga): Conta, Jogo e Voz, cada uma com a força (forte, médio, fraco,
// nenhum) e o porquê, para o par de contas escolhido (A×B, A×C...). A tela não decide: só mostra o que bateu.
// Sinal sem leitura diz "Não consegui ler", nunca branco.
type Props = { faixas: Faixas3; a?: string; b?: string };

export default function Faixas({ faixas, a = "A", b = "B" }: Props) {
  return (
    <section className="faixas" aria-label="Sinais">
      {(Object.keys(NOMES_FAIXA) as NomeFaixa[]).map((nome) => (
        <CartaoFaixa key={nome} nome={nome} faixa={faixas[nome]} a={a} b={b} />
      ))}
    </section>
  );
}

export function parDaFaixa(faixa: Faixa | "lendo" | undefined, a: string, b: string) {
  if (!faixa || faixa === "lendo") return undefined;
  return faixa.pares.find((p) => (p.a === a && p.b === b) || (p.a === b && p.b === a));
}

function CartaoFaixa({ nome, faixa, a, b }: { nome: NomeFaixa; faixa?: Faixa | "lendo"; a: string; b: string }) {
  const titulo = NOMES_FAIXA[nome];
  if (!faixa || faixa === "lendo") {
    return (
      <div className="faixa" aria-label={`Faixa ${titulo}`}>
        <div className="faixa-topo"><h3>{titulo}</h3></div>
        <p className="lendo pequeno"><LoaderCircle size={14} className="girando" aria-hidden="true" />Lendo...</p>
      </div>
    );
  }
  const par = parDaFaixa(faixa, a, b);
  const forca = faixa.estado === "pronto" && par ? forcaDaFaixa(par) : "sem_leitura";
  const porque = (faixa.estado === "pronto" && par ? par.porque : faixa.porque) || (forca === "sem_leitura" ? "Não consegui ler." : "");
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
            const compart = ehCompartilhamento(s);
            return (
              <li key={s.id} className={`sinal estado-${s.estado}${compart ? " compartilhamento" : ""}`}>
                <span className={`ponto forca-${f}`} aria-hidden="true" />
                <span className="sinal-rotulo">{s.rotulo}{compart && <span className="etiqueta-aviso">Compartilhamento</span>}</span>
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
