import { LoaderCircle, RefreshCw } from "lucide-react";
import type { Dia } from "./dados";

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

/** Seletor de dia, como as pílulas do "Limpezas por dia" antigo. */
export function Dias({ dias, escolhido, aoEscolher }: { dias: Dia[]; escolhido: string; aoEscolher: (d: string) => void }) {
  return (
    <div className="pilulas" role="listbox" aria-label="Dia">
      {dias.map((d) => (
        <button key={d.data} type="button" role="option" aria-selected={d.data === escolhido}
                className={d.data === escolhido ? "pilula atual" : "pilula"} onClick={() => aoEscolher(d.data)}>
          {d.data} · {d.quantidade}
        </button>
      ))}
    </div>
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
