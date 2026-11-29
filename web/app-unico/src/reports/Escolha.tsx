import { useId } from "react";

// Escolha de decisão em botões (chips), com a cor da gravidade só no marcado, como no ToxiCleaner antigo
// (analise_painel._cores_acao): Nada cinza, Alerta amarelo, C1..C5 vermelho, Ban vermelho escuro; o resto neutro.
// São radios de verdade: Tab entra no grupo e as setas trocam. O valor é o mesmo que o servidor já recebia.

const tom = (v: string) => v === "nada" ? "tom-nada" : v === "alerta" ? "tom-alerta" : v === "ban" ? "tom-ban"
  : /^[1-5]$/.test(v) ? "tom-cartao" : "tom-neutro";

type Props = {
  rotulo: string; nome: string; valor: string; opcoes: readonly (readonly [string, string])[]; aoMudar?: (v: string) => void;
  desligado?: boolean;          // só mostra: nada marca, nada é enviado
};

export default function Escolha({ rotulo, nome, valor, opcoes, aoMudar, desligado }: Props) {
  const grupo = useId();
  return (
    <div className="escolha" role="radiogroup" aria-label={nome}>
      <span className="escolha-rotulo" aria-hidden="true">{rotulo}</span>
      {opcoes.map(([v, t]) => (
        <label key={v} className={`chip ${tom(v)}`}>
          <input type="radio" name={grupo} value={v} checked={valor === v} disabled={desligado} onChange={() => aoMudar?.(v)} />
          <span>{t}</span>
        </label>
      ))}
    </div>
  );
}
