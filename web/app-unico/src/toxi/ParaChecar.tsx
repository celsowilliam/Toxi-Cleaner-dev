import { useEffect, useState } from "react";
import type { ClienteApi } from "../api";

// Racismo sem link (10/12): a limpeza deixa passar como válido, sem marcar e sem notificar. Aqui o staff vê esses reports,
// baixa a partida e marca como checado. Só número do report e da partida; qualquer resposta fora do formato some sem barulho.
type Item = { numero: string; partida: string; checado: boolean; baixada: boolean };

function valida(r: unknown): Item[] | null {
  if (!r || typeof r !== "object" || !Array.isArray((r as { itens?: unknown }).itens)) return null;
  const itens = (r as { itens: unknown[] }).itens;
  const bom = itens.every((x) => !!x && typeof x === "object"
    && typeof (x as Item).numero === "string" && /^\d{1,12}$/.test((x as Item).numero)
    && typeof (x as Item).partida === "string" && /^(\d{5,12})?$/.test((x as Item).partida)
    && typeof (x as Item).checado === "boolean" && typeof (x as Item).baixada === "boolean");
  return bom ? (itens as Item[]) : null;
}

export default function ParaChecar({ cliente }: { cliente: ClienteApi }) {
  const [itens, setItens] = useState<Item[]>([]);
  const [aviso, setAviso] = useState("");
  const reler = () => cliente.ler("/api/replay/racismo_lista", {}).then((r) => setItens(valida(r) ?? []), () => setItens([]));
  useEffect(() => { reler(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const pendentes = itens.filter((i) => !i.checado);
  if (!pendentes.length) return null;

  const baixar = (i: Item) => cliente.ler("/api/replay/racismo_baixar", { numero: i.numero })
    .then(() => setAviso(`Baixando a partida do report ${i.numero}.`), () => setAviso(`Não consegui pedir a partida do report ${i.numero}.`)).finally(reler);
  const checar = (i: Item) => cliente.ler("/api/replay/racismo_marcar", { numero: i.numero, checado: true })
    .catch(() => setAviso(`Não consegui marcar o report ${i.numero}.`)).finally(reler);

  return (
    <section className="incertas" role="region" aria-label="Racismo sem link para checar">
      <header><b>Racismo sem link para checar ({pendentes.length})</b>
        <span>Passaram como válidos, sem marcar nada e sem notificar. Baixe a partida e confira à mão.</span></header>
      {pendentes.map((i) => (
        <article key={i.numero} className="incerta-item">
          <div className="incerta-info"><b>Report {i.numero}</b><span>{i.partida ? `partida ${i.partida}` : "sem partida"}</span>{i.baixada && <span>partida pedida</span>}</div>
          <div className="incerta-botoes">
            <button type="button" className="botao" disabled={!i.partida} onClick={() => baixar(i)}>{i.baixada ? "Baixar de novo" : "Baixar partida"}</button>
            <button type="button" className="botao suave" onClick={() => checar(i)}>Já chequei</button>
          </div>
        </article>
      ))}
      {aviso && <p className="texto-2" role="status">{aviso}</p>}
    </section>
  );
}
