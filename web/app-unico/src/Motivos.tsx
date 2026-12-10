import { useState } from "react";

// A lista de motivos do desenho aprovado (07/12): busca e etiquetas no lugar do select nativo. Os motivos são os reais.

export function Motivos({ rotulo, valor, opcoes, aoMudar, vazio = "Escolha o motivo", buscar = "Buscar motivo..." }: {
  rotulo: string; valor: string; opcoes: readonly (readonly [string, string])[]; aoMudar: (v: string) => void; vazio?: string; buscar?: string;
}) {
  const [aberto, setAberto] = useState(false);
  const [busca, setBusca] = useState("");
  const sem = (t: string) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const escolhido = opcoes.find(([v]) => v === valor)?.[1];
  return (
    <div className="motivo">
      <span>{rotulo}</span>
      <button type="button" role="combobox" className="motivo-campo" aria-label={rotulo} aria-expanded={aberto} value={valor}
              onClick={() => { setAberto((x) => !x); setBusca(""); }}>{escolhido ?? vazio}</button>
      {aberto && (
        <div className="motivo-menu">
          <input className="campo" aria-label={`Buscar em ${rotulo}`} placeholder={buscar} value={busca} autoComplete="off"
                 onChange={(e) => setBusca(e.target.value)} />
          <div className="motivo-chips">
            {opcoes.filter(([, t]) => sem(t).includes(sem(busca))).map(([v, t]) => (
              <button key={v} type="button" data-valor={v} aria-pressed={v === valor}
                      onClick={() => { aoMudar(v === valor ? "" : v); setAberto(false); }}>{t}</button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
