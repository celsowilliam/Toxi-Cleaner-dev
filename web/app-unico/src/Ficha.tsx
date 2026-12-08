import type { ReactNode } from "react";
import "./ficha.css";

// Com 2+ jogadores só uma ficha fica aberta; as outras mostram quem é e se falta algo. O corpo continua montado
// (nada digitado se perde) e quem valida é a tela, pelo estado dela, nunca pelo que está à vista.
export function Ficha({ so, aberta, nome, id, completa, aoAbrir, acao, children }: {
  so: boolean; aberta: boolean; nome: string; id?: string; completa: boolean; aoAbrir: () => void; acao?: ReactNode; children: ReactNode;
}) {
  const vista = so || aberta;
  return (
    <>
      {!so && (
        <div className="ficha-topo">
          <button type="button" className="ficha-abrir" aria-expanded={aberta} onClick={aoAbrir}>
            <b>{nome}</b>{id && <span className="mono">{id}</span>}
            <em className={completa ? "ok" : "pendente"}>{completa ? "Completa" : "Falta preencher"}</em>
          </button>
          {acao}
        </div>
      )}
      <div className={vista ? "ficha-corpo aberta" : "ficha-corpo"}><div>{children}</div></div>
    </>
  );
}
