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

/** As ações do robô: sempre desligadas aqui (nenhum clique faz nada). */
export function BotoesLimpeza() {
  return (
    <div className="caso-decidir">
      <button type="button" className="botao primario" disabled>Limpar</button>
      <button type="button" className="botao" disabled>Analisar</button>
      <span className="texto-2">Rodar a limpeza está desligado no app novo: use o Clássico.</span>
    </div>
  );
}
