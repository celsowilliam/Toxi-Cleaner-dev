import { Check } from "lucide-react";

// Card final do report (10/12): o que foi feito, curto e explícito. Fica na memória enquanto o app está aberto.
export type CartaoDoReport = {
  reportante: string;                              // "Reportante notificado" / "Reportante não notificado" (+ motivo curto)
  reportados: { nome: string; texto: string }[];
  pontos: { ok: boolean; texto: string } | null;
};
export const cartoes = new Map<string, CartaoDoReport>();

export function CartaoFinal({ c, aoProximo }: { c: CartaoDoReport; aoProximo?: () => void }) {
  return (
    <section className="bloco cartao-final" aria-label="Resumo do report">
      <p><Check size={15} className="cheia-ok" aria-hidden="true" /> <b>{c.reportante}</b></p>
      <ul>
        {c.reportados.map((r, n) => <li key={n}><b>{r.nome}</b>: {r.texto}</li>)}
      </ul>
      {c.pontos && <p className={c.pontos.ok ? "texto-2" : "faixa-erro"} role={c.pontos.ok ? "status" : "alert"}>{c.pontos.texto}</p>}
      {aoProximo && <button type="button" className="botao primario" onClick={aoProximo}>Próximo report</button>}
    </section>
  );
}
