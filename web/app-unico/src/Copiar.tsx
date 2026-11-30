import { useState } from "react";
import { Copy } from "lucide-react";

/** Copia um texto da tela. Se o navegador recusar, mostra o texto para selecionar (nunca diz que copiou sem copiar). */
export default function Copiar({ texto, rotulo, nome }: { texto: string; rotulo: string; nome?: string }) {
  const [estado, setEstado] = useState<"" | "ok" | "falhou">("");
  const copiar = async () => {
    try { await navigator.clipboard.writeText(texto); setEstado("ok"); } catch { setEstado("falhou"); }
  };
  return (
    <>
      <button type="button" className="botao" aria-label={nome} onClick={copiar}><Copy size={14} aria-hidden="true" />{estado === "ok" ? "Copiado" : rotulo}</button>
      {estado === "falhou" && (
        <label className="semana-copia">Não consegui copiar. Selecione e copie daqui:
          <textarea readOnly rows={2} value={texto} onFocus={(e) => e.target.select()} />
        </label>
      )}
    </>
  );
}
