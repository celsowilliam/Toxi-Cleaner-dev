import { Check } from "lucide-react";

// Card final do report (10/12): o que foi feito, curto e explícito. Fica na memória enquanto o app está aberto.
export type CartaoDoReport = {
  reportante: string;                              // "Reportante notificado" / "Reportante não notificado" (+ motivo curto)
  reportados: { nome: string; texto: string }[];
  pontos: { ok: boolean; texto: string } | null;
};
// guardado no PC (só nomes e ações, nada sensível) para o card continuar visível depois de reabrir o app
const CHAVE = "toxi.cartoes";
const lido = (): Record<string, CartaoDoReport> => { try { return JSON.parse(localStorage.getItem(CHAVE) || "{}"); } catch { return {}; } };
export const cartoes = {
  get: (caso: string): CartaoDoReport | undefined => lido()[caso],
  set: (caso: string, c: CartaoDoReport) => {
    const todos = lido(); todos[caso] = c;
    const chaves = Object.keys(todos); for (const k of chaves.slice(0, Math.max(0, chaves.length - 300))) delete todos[k];
    try { localStorage.setItem(CHAVE, JSON.stringify(todos)); } catch { /* sem espaço: o card some, o report já está gravado */ }
  },
};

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
