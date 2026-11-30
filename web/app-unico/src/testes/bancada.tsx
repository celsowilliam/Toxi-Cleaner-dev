import { useState } from "react";
import { useCliente } from "../contexto";
import Resolver, { type Pedido } from "../reports/Resolver";

// Só para os testes: uma lista mínima em volta do Resolver, para abrir, trocar e atualizar casos como as telas fazem
// (key por caso e por "Atualizar").
export default function Bancada({ casos }: { casos: Pedido[] }) {
  const cliente = useCliente()!;
  const [aberto, setAberto] = useState("");
  const [vez, setVez] = useState(0);
  return (
    <>
      <button type="button" onClick={() => { setAberto(""); setVez((v) => v + 1); }}>Atualizar</button>
      <div role="listbox" aria-label="Casos">
        {casos.map((c) => (
          <button type="button" key={c.caso} role="option" aria-selected={c.caso === aberto} onClick={() => setAberto(c.caso)}>{c.numero}</button>
        ))}
      </div>
      {casos.filter((c) => c.caso === aberto).map((c) => (
        <Resolver key={`${c.caso}|${vez}`} cliente={cliente} pedido={{ caso: c.caso, numero: c.numero }} />
      ))}
    </>
  );
}
