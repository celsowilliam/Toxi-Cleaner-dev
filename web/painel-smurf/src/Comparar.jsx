import React, { useMemo } from "react";
import Detalhe from "./Detalhe.jsx";
import { usePar } from "./usePar.js";

const DICA = "Steam, ID da GC ou URL (EMAC/GC)";

// Aba "Comparar contas": duas contas digitadas à mão, no mesmo quadro do par. As entradas e a conta aberta ficam no App
// (só em memória), para não se perderem ao trocar de aba.
export default function Comparar({ entradas, setEntradas, comparado, setComparado, aoSemSessao, aoComparar }) {
  const { leitura, repetir } = usePar(comparado, aoSemSessao);
  const ocupado = leitura?.estado === "buscando";
  const a = entradas.a.trim(), b = entradas.b.trim();

  const enviar = (e) => {
    e.preventDefault();
    if (!a || !b || ocupado) return;
    setComparado({ entrada_a: a, entrada_b: b });   // objeto novo: clicar de novo lê de novo
  };

  // Steam achadas pelo app (vêm no GET); enquanto não vêm, o quadro mostra "achando a conta..."
  const par = useMemo(() => (comparado ? {
    id: null, comparar: true, entrada_a: comparado.entrada_a, entrada_b: comparado.entrada_b,
    steam_a: leitura?.steam_a ?? null, steam_b: leitura?.steam_b ?? null,
  } : null), [comparado, leitura?.steam_a, leitura?.steam_b]);

  return (
    <div className="comparar">
      <form className="cartao comparar-form" onSubmit={enviar}>
        <label>Conta 1
          <input value={entradas.a} maxLength={300} placeholder={DICA} autoFocus
                 onChange={(e) => setEntradas({ ...entradas, a: e.target.value })} />
        </label>
        <label>Conta 2
          <input value={entradas.b} maxLength={300} placeholder={DICA}
                 onChange={(e) => setEntradas({ ...entradas, b: e.target.value })} />
        </label>
        <button type="submit" className="botao" disabled={!a || !b || ocupado}>Comparar</button>
      </form>
      {par && (
        <Detalhe par={par} leitura={leitura} repetir={repetir} aoSemSessao={aoSemSessao} aoComparar={aoComparar}
                 fechar={() => setComparado(null)} />
      )}
    </div>
  );
}
