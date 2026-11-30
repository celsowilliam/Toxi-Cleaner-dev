import { LoaderCircle, RefreshCw } from "lucide-react";

export function Lendo() {
  return <p className="lendo"><LoaderCircle size={15} className="girando" aria-hidden="true" />Lendo...</p>;
}

export function Erro({ texto }: { texto: string }) {
  return <p className="faixa-erro" role="alert">{texto}</p>;
}

export function Atualizar({ aoClicar }: { aoClicar: () => void }) {
  return (
    <button type="button" className="botao" onClick={aoClicar}><RefreshCw size={14} aria-hidden="true" />Atualizar</button>
  );
}

/** A limpeza em lote: sempre desligada aqui (nenhum clique faz nada). Analisar é por report, no card. */
export function BotoesLimpeza() {
  return (
    <div className="caso-decidir">
      <button type="button" className="botao primario" disabled>Limpar</button>
      <span className="texto-2">Limpar o dia inteiro está desligado no app novo: use o Clássico.</span>
    </div>
  );
}
