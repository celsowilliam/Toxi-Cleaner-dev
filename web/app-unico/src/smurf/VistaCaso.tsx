import { useMemo, useState } from "react";
import { Gavel, KeyRound, Users } from "lucide-react";
import Faixas, { parDaFaixa } from "./Faixas";
import Ficha from "./Ficha";
import Escolha from "../reports/Escolha";
import { PUNICOES } from "../reports/acaoReal";
import VozCaso from "./VozCaso";
import { ehCompartilhamento, hwidForte, LETRAS, type FotoPar, type Voz } from "./dados";
import type { Faixas3 } from "./leitura";

// Um caso de smurf numa tela (passo 2): as contas em cima, as faixas Conta / Jogo / Voz lado a lado para o par
// escolhido (A×B, A×C... no Comparar contas), os destaques e as fichas. Só leitura: Punir desligado e sem Sim/Não.
type Props = { foto: FotoPar; faixas: Faixas3; voz?: Voz | null; compacto?: boolean };

export default function VistaCaso({ foto, faixas, voz, compacto = false }: Props) {
  const letras = useMemo(() => LETRAS.filter((L) => foto.contas?.[L]), [foto]);
  const pares = useMemo(() => letras.flatMap((x, i) => letras.slice(i + 1).map((y) => [x, y] as const)), [letras]);
  const [escolhido, setEscolhido] = useState(0);
  const [a, b] = pares[Math.min(escolhido, pares.length - 1)] ?? ["A", "B"];

  const conta = parDaFaixa(faixas.conta, a, b);
  const jogo = parDaFaixa(faixas.jogo, a, b);
  const compartilhamento = Boolean(jogo?.sinais.some(ehCompartilhamento));
  const abreCaso = hwidForte(conta);

  return (
    <div className={`vista-caso${compacto ? " compacto" : ""}`}>
      <div className="caso-topo">
        <div className="caso-contas" aria-label="Contas do caso">
          {letras.map((L) => (
            <span key={L} className="caso-conta">
              <span className="letra">{L}</span>
              <span className="caso-conta-nome">
                <b>{String(foto.contas?.[L]?.emac?.nick ?? "") || "Não consegui ler"}</b>
                <small className="mono">{foto.contas?.[L]?.steam || foto.steams?.[LETRAS.indexOf(L)]}</small>
              </span>
            </span>
          ))}
        </div>
        <span title="Use a janela Clássica por enquanto" className="caso-punir">
          <button className="botao perigo" disabled aria-describedby="punir-aviso"><Gavel size={15} aria-hidden="true" />Punir</button>
          <span id="punir-aviso" className="texto-3 pequeno">Use a janela Clássica por enquanto.</span>
        </span>
      </div>

      {!compacto && (
        <section className="caso-punicao" aria-label="Punição">
          {letras.map((L) => (
            <Escolha key={L} rotulo={`Conta ${L}`} nome={`Punição da conta ${L}`} valor="" opcoes={PUNICOES} desligado />
          ))}
        </section>
      )}

      {pares.length > 1 && (
        <div className="abas pares-escolha" role="tablist" aria-label="Par de contas">
          {pares.map(([x, y], i) => (
            <button key={`${x}${y}`} role="tab" aria-selected={i === escolhido} className={i === escolhido ? "aba atual" : "aba"}
                    onClick={() => setEscolhido(i)}>{x} × {y}</button>
          ))}
        </div>
      )}

      {abreCaso && (
        <p className="destaque destaque-acento" role="note">
          <KeyRound size={16} aria-hidden="true" />
          <span><b>HWID forte entre {a} e {b}.</b> Sozinho já basta para abrir o caso. Quem decide é você.</span>
        </p>
      )}
      {compartilhamento && (
        <p className="destaque destaque-aviso" role="note">
          <Users size={16} aria-hidden="true" />
          <span><b>Compartilhamento de conta, não smurf.</b> {a} e {b} jogaram ao mesmo tempo em partidas diferentes: são duas
            pessoas usando contas ligadas, e a decisão é outra.</span>
        </p>
      )}

      <Faixas faixas={faixas} a={a} b={b} />

      <section className="caso-voz" aria-label="Vozes">
        <h3>Vozes</h3>
        <VozCaso voz={voz} />
      </section>

      <Ficha foto={foto} />
    </div>
  );
}
