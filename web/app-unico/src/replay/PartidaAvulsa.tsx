import { useMemo, useState } from "react";
import { Download } from "lucide-react";
import type { ClienteApi } from "../api";
import { replay, useFila, usePedido } from "./dados";
import ArquivosPc from "./ArquivosPc";
import Fila, { Aviso } from "./Fila";

// Partida avulsa (E2), como o "Gerar replay" do Replay GC: pelo ID da partida o Replay baixa a demo e gera o replay.
// Sem report e sem planilha. O app não abre janela sozinho: "Assistir" na fila.

/** "9172776, 9172777" -> IDs; qualquer outra coisa no campo = null (nada é adivinhado). */
export function idsDePartida(texto: string): string[] | null {
  const partes = texto.split(/[\s,;]+/).filter(Boolean);
  return partes.length && partes.length <= 100 && partes.every((p) => /^\d{5,12}$/.test(p)) ? [...new Set(partes)] : null;
}

export default function PartidaAvulsa({ cliente }: { cliente: ClienteApi }) {
  const api = useMemo(() => replay(cliente), [cliente]);
  const fila = useFila(api);
  const { ocupado, aviso, pedir } = usePedido(fila.reler);
  const [texto, setTexto] = useState("");
  const [alvo, setAlvo] = useState("");
  const [falas, setFalas] = useState(true);
  const ids = idsDePartida(texto);
  const alvoOk = alvo.trim() === "" || /^\d{1,12}$/.test(alvo.trim());
  const gerar = () => {
    if (!ids || !alvoOk) return;
    pedir(() => api.mandar("gerar", { partidas: ids, ...(alvo.trim() ? { alvo: alvo.trim() } : {}), transcrever: falas }),
          "Pedido enviado ao Replay GC. Acompanhe na fila.");
  };
  return (
    <>
      <section className="detalhe fila-replay" aria-label="Baixar uma partida">
        <h3 className="hist-titulo">Baixar uma partida</h3>
        <form className="barra-busca" onSubmit={(e) => { e.preventDefault(); gerar(); }}>
          <label>ID da partida
            <input className="campo mono" value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="9172776 (vários: com vírgula)" maxLength={1200} />
          </label>
          <label>Ouvir só o time de (ID GC)
            <input className="campo mono" inputMode="numeric" value={alvo} onChange={(e) => setAlvo(e.target.value)} placeholder="Em branco: os 10" maxLength={12} />
          </label>
          <label className="marcar"><input type="checkbox" checked={falas} onChange={(e) => setFalas(e.target.checked)} />Transcrever as falas</label>
          <button type="submit" className="botao primario" disabled={!ids || !alvoOk || ocupado}><Download size={15} aria-hidden="true" />Baixar e gerar</button>
        </form>
        <p className="texto-3 pequeno">
          {texto && !ids ? "Use só o número da partida (5 a 12 dígitos)." : !alvoOk ? "O ID do jogador tem só números."
            : "Fora de report, a demo só dura 7 dias. O replay gerado fica salvo neste PC."}
        </p>
        <Aviso aviso={aviso} />
      </section>
      <ArquivosPc cliente={cliente} aoEnviar={fila.reler} />
      <Fila api={api} fila={fila} />
    </>
  );
}
