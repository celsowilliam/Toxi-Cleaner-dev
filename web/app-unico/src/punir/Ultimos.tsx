import { useEffect, useState } from "react";
import type { ClienteApi } from "../api";

export const PUNIU = "app-unico-puniu";          // ConfirmarPunir avisa quando um envio termina
type Item = { id: string; nick: string; punicao: string; motivo: string; quando: string };

/** Últimos punidos e banidos deste PC. Falha de leitura some em silêncio: é só consulta. */
export default function Ultimos({ cliente }: { cliente: ClienteApi }) {
  const [itens, setItens] = useState<Item[]>([]);
  useEffect(() => {
    let vivo = true;
    const ler = () => cliente.ler<{ ultimos?: Item[] }>("/api/punir/ultimos", {})
      .then((r) => { if (vivo && Array.isArray(r?.ultimos)) setItens(r.ultimos); }, () => {});
    ler();
    window.addEventListener(PUNIU, ler);
    return () => { vivo = false; window.removeEventListener(PUNIU, ler); };
  }, [cliente]);
  if (!itens.length) return null;
  return (
    <section className="punir-ultimos" aria-label="Últimos punidos e banidos">
      <h3 className="hist-titulo">Últimos punidos e banidos</h3>
      <table className="tabela">
        <thead><tr><th>Nick</th><th>ID GC</th><th>Punição</th><th>Motivo</th><th>Quando</th></tr></thead>
        <tbody>
          {itens.map((x, i) => (
            <tr key={`${i}-${x.id}`}><td>{x.nick || "—"}</td><td className="mono">{x.id}</td>
              <td className={x.punicao === "Ban" ? "ban" : undefined}>{x.punicao}</td><td>{x.motivo || "—"}</td><td>{x.quando}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
