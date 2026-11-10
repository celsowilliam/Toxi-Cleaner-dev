import React, { useMemo, useRef } from "react";
import Detalhe from "./Detalhe.jsx";
import { usePar } from "./usePar.js";

const DICA = "Steam, ID da GC ou URL (EMAC/GC)";
const LETRAS = ["A", "B", "C", "D", "E", "F"];
const MAXIMO = LETRAS.length;

// Aba "Comparar contas": de 2 a 6 contas digitadas à mão, no mesmo quadro do par. As entradas e a conta aberta ficam no
// App (só em memória), para não se perderem ao trocar de aba.
export default function Comparar({ entradas, setEntradas, comparado, setComparado, aoSemSessao, aoComparar }) {
  const { leitura, repetir } = usePar(comparado, aoSemSessao);
  const ocupado = leitura?.estado === "buscando";
  const focarEm = useRef(null);
  const textos = entradas.map((t) => t.trim());
  const preenchidos = textos.filter(Boolean);
  const repetidas = new Set(preenchidos.map((t) => t.toLowerCase())).size !== preenchidos.length;
  const pronto = textos.every(Boolean) && !repetidas && !ocupado;

  const enviar = (e) => {
    e.preventDefault();
    if (pronto) setComparado({ entradas: textos });   // objeto novo: clicar de novo lê de novo
  };
  const mudar = (i, v) => setEntradas(entradas.map((x, j) => (j === i ? v : x)));
  const remover = (i) => setEntradas(entradas.filter((_, j) => j !== i));
  const adicionar = () => {
    if (entradas.length >= MAXIMO) return;
    focarEm.current = entradas.length;
    setEntradas([...entradas, ""]);
  };

  // Steam achadas pelo app (vêm no GET, na ordem das entradas); enquanto não vêm, o quadro mostra "achando a conta..."
  const chaveSteams = leitura?.steams?.join(",") ?? "";
  const par = useMemo(() => (comparado ? {
    id: null, comparar: true, entradas: comparado.entradas, steams: leitura?.steams ?? null,
  } : null), [comparado, chaveSteams]);   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="comparar">
      <form className="cartao comparar-form" onSubmit={enviar}>
        <div className="comparar-campos">
          {entradas.map((valor, i) => (
            <label key={i}>
              <span className="comparar-rotulo">
                <span className="lado mini-lado">{LETRAS[i]}</span>Conta {i + 1}
                {i >= 2 && <button type="button" className="mini" title="Remover esta conta" onClick={() => remover(i)}>✕</button>}
              </span>
              <input value={valor} maxLength={300} placeholder={DICA} autoFocus={i === 0}
                     ref={(el) => { if (el && focarEm.current === i) { focarEm.current = null; el.focus(); } }}
                     onChange={(e) => mudar(i, e.target.value)} />
            </label>
          ))}
        </div>
        <div className="comparar-acoes">
          {entradas.length < MAXIMO && (
            <button type="button" className="botao secundario pequeno" onClick={adicionar}>+ Adicionar conta</button>
          )}
          {repetidas && <span className="erro-campo">Há contas repetidas.</span>}
          <div className="espaco" />
          <button type="submit" className="botao" disabled={!pronto}>Comparar</button>
        </div>
      </form>
      {par && (
        <Detalhe par={par} leitura={leitura} repetir={repetir} aoSemSessao={aoSemSessao} aoComparar={aoComparar}
                 fechar={() => setComparado(null)} />
      )}
    </div>
  );
}
