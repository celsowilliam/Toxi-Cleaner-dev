import { useEffect, useState } from "react";
import { ARMAR } from "./punir/ConfirmarPunir";

// Um clique grava (sem janela nem caixa "Entendo"). O botão diz o que faz e, recém-aparecido, ainda não aceita clique:
// o segundo clique de quem acabou de apertar "Preparar" não pode gravar. Use `key` com o token para rearmar.
export default function BotaoGravar({ texto, aoClicar, desligado = false }: { texto: string; aoClicar: () => void; desligado?: boolean }) {
  const [armado, setArmado] = useState(ARMAR.ms <= 0);
  useEffect(() => {
    if (armado) return;
    const t = window.setTimeout(() => setArmado(true), ARMAR.ms);
    return () => window.clearTimeout(t);
  }, [armado]);
  return <button type="button" className="botao perigo-cheio" disabled={!armado || desligado} onClick={aoClicar}>{texto}</button>;
}
